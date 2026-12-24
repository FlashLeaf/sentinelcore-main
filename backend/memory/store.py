"""Encrypted memory storage with TTL and policy binding."""
import threading

from sqlalchemy.orm import Session

from backend.config import settings
from backend.env_file import read_env_values
from backend.memory.crypto import MemoryCrypto
from backend.memory.key_check import KEY_NAME, PENDING_KEY_NAME, KeyMismatchError, key_opens_database
from backend.models import Memory


class MemoryStore:
    """Encrypted memory storage with TTL and policy binding."""

    def __init__(self):
        self.crypto = MemoryCrypto(settings.database_encryption_key)
        # Held by key rotation for its whole run, and by every read and write, so
        # no memory is written with the old key while the data moves to the new one.
        self.key_lock = threading.RLock()

    def use_key(self, key: str) -> None:
        """Encrypt and decrypt with `key` from now on (after a key rotation)."""
        settings.database_encryption_key = key
        self.crypto = MemoryCrypto(key)

    def ensure_current_key(self, db: Session) -> None:
        """Another process may have rotated the key since this one started. If our
        key no longer opens the database, switch to the one in .env that does,
        instead of writing data that nobody could read later."""
        if key_opens_database(db, self.crypto):
            return
        values = read_env_values(settings.env_file_path)
        for name in (KEY_NAME, PENDING_KEY_NAME):
            key = values.get(name)
            if key and key_opens_database(db, MemoryCrypto(key)):
                self.use_key(key)
                return
        raise KeyMismatchError(
            "The encryption key no longer opens the database, and no key in .env does."
        )

    def store_memory(
        self,
        db: Session,
        user_id: str,
        content: str,
        ttl_hours: int,
        policy_tag: str = "default",
        data_type: str = "conversation"
    ) -> Memory:
        """
        Store encrypted memory entry.

        Args:
            db: Database session
            user_id: User identifier
            content: Content to store
            ttl_hours: Time-to-live in hours
            policy_tag: Policy identifier
            data_type: Type of data (conversation, document, context)

        Returns:
            Created Memory object
        """
        with self.key_lock:
            self.ensure_current_key(db)
            encrypted_content, _ = self.crypto.encrypt(content)
            memory = Memory(
                user_id=user_id,
                data_type=data_type,
                content_encrypted=encrypted_content,
                ttl_hours=ttl_hours,
                policy_tag=policy_tag
            )
            db.add(memory)
            db.commit()
        db.refresh(memory)
        return memory

    def get_memories(self, db: Session, user_id: str) -> list[dict]:
        """
        Retrieve and decrypt a user's memories that are still within their TTL.

        Expired memories are never returned, to anyone: they are deleted here,
        so data past its retention period cannot be read even before the
        scheduled cleanup runs.
        """
        with self.key_lock:
            self.ensure_current_key(db)
            return self._get_memories(db, user_id)

    def _get_memories(self, db: Session, user_id: str) -> list[dict]:
        memories = db.query(Memory).filter(Memory.user_id == user_id).all()

        expired = [m for m in memories if m.is_expired()]
        if expired:
            for memory in expired:
                db.delete(memory)
            db.commit()

        decrypted_memories = []
        for memory in memories:
            if memory in expired:
                continue
            try:
                decrypted_content = self.crypto.decrypt(memory.content_encrypted)
                decrypted_memories.append({
                    "id": memory.id,
                    "content": decrypted_content,
                    "data_type": memory.data_type,
                    "created_at": memory.created_at,
                    "ttl_hours": memory.ttl_hours,
                    "policy_tag": memory.policy_tag,
                    "is_expired": False
                })
            except Exception as e:
                # Log decryption error but continue
                print(f"Error decrypting memory {memory.id}: {e}")
                continue

        return decrypted_memories

    def forget_user(self, db: Session, user_id: str) -> int:
        """
        Delete all memories for a user (implements "forget me").

        Args:
            db: Database session
            user_id: User identifier

        Returns:
            Number of memories deleted
        """
        count = db.query(Memory).filter(Memory.user_id == user_id).delete()
        db.commit()
        return count

    def cleanup_expired(self, db: Session) -> int:
        """
        Remove expired memories (TTL enforcement).

        Args:
            db: Database session

        Returns:
            Number of memories deleted
        """
        memories = db.query(Memory).all()
        deleted_count = 0

        for memory in memories:
            if memory.is_expired():
                db.delete(memory)
                deleted_count += 1

        db.commit()
        return deleted_count


# Global instance
memory_store = MemoryStore()
