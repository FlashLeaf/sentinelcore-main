"""Encrypted memory storage with TTL and policy binding."""
from sqlalchemy.orm import Session
from backend.models import Memory
from backend.memory.crypto import MemoryCrypto
from backend.config import settings
from datetime import datetime
from typing import List, Optional


class MemoryStore:
    """Encrypted memory storage with TTL and policy binding."""
    
    def __init__(self):
        self.crypto = MemoryCrypto(settings.database_encryption_key)
    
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
        # Encrypt content
        encrypted_content, _ = self.crypto.encrypt(content)
        
        # Create memory entry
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
    
    def get_memories(
        self,
        db: Session,
        user_id: str,
        include_expired: bool = False
    ) -> List[dict]:
        """
        Retrieve and decrypt user memories.
        
        Args:
            db: Database session
            user_id: User identifier
            include_expired: Whether to include expired memories
            
        Returns:
            List of decrypted memory dictionaries
        """
        query = db.query(Memory).filter(Memory.user_id == user_id)
        memories = query.all()
        
        decrypted_memories = []
        for memory in memories:
            # Skip expired memories unless requested
            if not include_expired and memory.is_expired():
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
                    "is_expired": memory.is_expired()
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
