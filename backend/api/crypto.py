"""Key rotation endpoints."""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth.security import get_current_admin_user
from backend.config import settings
from backend.database import get_db
from backend.env_file import update_env_file
from backend.memory.crypto import MemoryCrypto
from backend.memory.key_check import KEY_NAME, PENDING_KEY_NAME, set_key_check, settle_pending_key
from backend.memory.store import memory_store
from backend.models import Memory, User

router = APIRouter(prefix="/crypto", tags=["crypto"])

@router.post("/rotate_key")
async def rotate_key(
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Rotate the master AES-256-GCM encryption key.

    1. Decrypt every memory with the old key. If any record fails, stop:
       nothing has changed yet.
    2. Save the new key in .env as DATABASE_ENCRYPTION_KEY_PENDING, next to the
       old key, before any data needs it.
    3. Re-encrypt every memory with the new key and commit, then switch the
       running process over to it.
    4. Make the new key DATABASE_ENCRYPTION_KEY in .env.

    Each .env write replaces the file in one step and is flushed to disk before
    the next step starts. If the process stops between steps 2 and 4, the next
    start keeps whichever key the data uses (settle_pending_key). The new key is
    never returned to the caller.
    """
    env_path = settings.env_file_path
    if not os.path.exists(env_path):
        raise HTTPException(
            status_code=409,
            detail="Key rotation needs a .env file to persist the new key; none found."
        )

    if os.environ.get("DATABASE_ENCRYPTION_KEY"):
        raise HTTPException(
            status_code=409,
            detail="DATABASE_ENCRYPTION_KEY is set in the process environment, which outranks "
                   ".env on restart; the rotated key would be lost. Move the key into .env first."
        )

    # Reads and writes of memories wait while this runs, so none is written with
    # the old key after the memories have been listed.
    with memory_store.key_lock:
        memory_store.ensure_current_key(db)   # another process may have rotated first
        old_key = settings.database_encryption_key
        old_crypto = MemoryCrypto(old_key)
        memories = db.query(Memory).all()

        plaintexts = {}
        for mem in memories:
            try:
                plaintexts[mem.id] = old_crypto.decrypt(mem.content_encrypted)
            except Exception as e:
                raise HTTPException(
                    status_code=500,
                    detail=f"Key rotation aborted: memory {mem.id} cannot be decrypted. Nothing was changed."
                ) from e

        new_key = MemoryCrypto.generate_key()
        new_crypto = MemoryCrypto(new_key)
        try:
            # Writing the old key too keeps .env right even if an earlier rotation
            # never finished updating it.
            update_env_file(env_path, {KEY_NAME: old_key, PENDING_KEY_NAME: new_key})
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Key rotation failed, nothing was changed: cannot save the new key to .env: {e}"
            ) from e

        try:
            for mem in memories:
                mem.content_encrypted, _ = new_crypto.encrypt(plaintexts[mem.id])
            set_key_check(db, new_crypto)
            db.commit()
        except Exception as e:
            db.rollback()
            # A commit that reports an error has usually not reached the database
            # (with a network database it may have), so ask the data which key it uses.
            try:
                key_in_use = settle_pending_key(db, env_path, old_key, new_key)
            except Exception:
                raise HTTPException(
                    status_code=500,
                    detail="Key rotation failed, and which key the database now uses could not be "
                           "checked. Restart SentinelCore before using it: at startup it keeps "
                           "whichever key the data uses."
                ) from e
            if key_in_use == old_key:
                raise HTTPException(
                    status_code=500, detail=f"Key rotation failed, nothing was changed: {e}"
                ) from e

        memory_store.use_key(new_key)

        result = {
            "status": "success",
            "message": "Key rotated successfully",
            "memories_reencrypted": len(memories)
        }
        try:
            update_env_file(env_path, {KEY_NAME: new_key, PENDING_KEY_NAME: None})
        except Exception as e:
            result["warning"] = (
                f"The data now uses the new key, which is saved in .env as {PENDING_KEY_NAME}, "
                f"but making it {KEY_NAME} failed: {e}. The next start finishes this. "
                "Until then, do not edit those lines in .env."
            )
        return result
