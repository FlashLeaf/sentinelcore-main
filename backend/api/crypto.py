"""Key rotation endpoints."""
import os
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.limiter import limiter

from backend.database import get_db
from backend.models import User, Memory
from backend.auth.security import get_current_admin_user
from backend.memory.crypto import MemoryCrypto
from backend.config import settings

router = APIRouter(prefix="/crypto", tags=["crypto"])

@router.post("/rotate_key")
@limiter.limit("2/minute")
async def rotate_key(
    request: Request,
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Rotate the master AES-256-GCM encryption key.
    
    1. Generate a new key.
    2. Load all encrypted memory items inside the TEE boundary.
    3. Decrypt with the old key.
    4. Re-encrypt with the new key.
    5. Update .env with the new key so it persists across reboots.
    """
    try:
        # Generate new key
        new_key = MemoryCrypto.generate_key()
        
        # Instantiate old and new crypto contexts
        old_crypto = MemoryCrypto(settings.database_encryption_key)
        new_crypto = MemoryCrypto(new_key)
        
        # Fetch all memories
        memories = db.query(Memory).all()
        rotated_count = 0
        
        # Perform re-encryption inside the TEE boundary conceptually
        for mem in memories:
            try:
                # Decrypt old
                decrypted_content = old_crypto.decrypt(mem.encrypted_content)
                
                # Re-encrypt new
                new_encrypted, new_nonce = new_crypto.encrypt(decrypted_content)
                
                # Update record
                mem.encrypted_content = new_encrypted
                mem.nonce = new_nonce
                rotated_count += 1
            except Exception as e:
                # Log error but don't fail the whole batch if one is corrupted
                print(f"Failed to rotate key for memory {mem.id}: {e}")
                
        # Commit all re-encrypted records
        db.commit()
        
        # Update .env file safely
        env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
        if os.path.exists(env_path):
            with open(env_path, "r") as f:
                lines = f.readlines()
            
            with open(env_path, "w") as f:
                key_updated = False
                for line in lines:
                    if line.startswith("DATABASE_ENCRYPTION_KEY="):
                        f.write(f"DATABASE_ENCRYPTION_KEY={new_key}\n")
                        key_updated = True
                    else:
                        f.write(line)
                if not key_updated:
                    f.write(f"\nDATABASE_ENCRYPTION_KEY={new_key}\n")
        
        # Update the active settings
        settings.database_encryption_key = new_key
        
        # Update global memory_store crypto instance
        from backend.memory.store import memory_store
        memory_store.crypto = new_crypto
        
        return {
            "status": "success",
            "message": "Key rotated successfully",
            "memories_reencrypted": rotated_count,
            "new_key": new_key
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Key rotation failed: {str(e)}")
