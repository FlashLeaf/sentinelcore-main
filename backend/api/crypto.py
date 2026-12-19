"""Key rotation endpoints."""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth.security import get_current_admin_user
from backend.config import settings
from backend.database import get_db
from backend.memory.crypto import MemoryCrypto
from backend.memory.key_check import set_key_check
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
    2. Re-encrypt every memory with a new key and commit.
    3. Persist the new key to the .env file (atomic replace), then switch
       the running process over to it.

    The new key is never returned to the caller.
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

    old_crypto = MemoryCrypto(settings.database_encryption_key)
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
        for mem in memories:
            mem.content_encrypted, _ = new_crypto.encrypt(plaintexts[mem.id])
        set_key_check(db, new_crypto)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Key rotation failed, nothing was changed: {e}") from e

    _write_key_to_env(env_path, new_key)

    settings.database_encryption_key = new_key
    from backend.memory.store import memory_store
    memory_store.crypto = new_crypto

    return {
        "status": "success",
        "message": "Key rotated successfully",
        "memories_reencrypted": len(memories)
    }


def _write_key_to_env(env_path: str, new_key: str) -> None:
    """Replace DATABASE_ENCRYPTION_KEY in the .env file atomically."""
    with open(env_path) as f:
        lines = [line for line in f.readlines() if not line.startswith("DATABASE_ENCRYPTION_KEY=")]
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    lines.append(f"DATABASE_ENCRYPTION_KEY={new_key}\n")
    tmp_path = env_path + ".tmp"
    with open(tmp_path, "w") as f:
        f.writelines(lines)
    os.replace(tmp_path, env_path)
