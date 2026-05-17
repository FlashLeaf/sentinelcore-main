"""RAG (Retrieval-Augmented Generation) implementation."""
from typing import List, Dict
from sqlalchemy.orm import Session


class RAGRetriever:
    """Simple RAG retrieval from encrypted memory."""
    
    def __init__(self, max_context_memories: int = 5):
        """
        Initialize RAG retriever.
        
        Args:
            max_context_memories: Maximum number of memories to include in context
        """
        self.max_context_memories = max_context_memories
    
    def build_context(self, memories: List[Dict]) -> str:
        """
        Build context string from memories.
        
        Args:
            memories: List of decrypted memory dictionaries
            
        Returns:
            Formatted context string
        """
        if not memories:
            return ""
        
        # Take the most recent memories (already sorted by created_at in store.py)
        recent_memories = memories[-self.max_context_memories:]
        
        context_parts = []
        for i, memory in enumerate(recent_memories, 1):
            content = memory["content"]
            timestamp = memory["created_at"].strftime("%Y-%m-%d %H:%M")
            context_parts.append(f"[{timestamp}] {content}")
        
        return "\n".join(context_parts)
    
    def retrieve_relevant(
        self,
        db: Session,
        user_id: str,
        query: str = None
    ) -> tuple[List[Dict], str]:
        """
        Retrieve relevant memories and build context.
        
        Args:
            db: Database session
            user_id: User identifier
            query: Optional query for semantic search (future enhancement)
            
        Returns:
            Tuple of (memories list, context string)
        """
        from backend.memory.store import memory_store
        
        # Get user memories
        memories = memory_store.get_memories(db, user_id)
        
        # For v1, just use most recent memories
        # In future, could add semantic search with embeddings
        context = self.build_context(memories)
        
        return memories, context


# Global instance
rag_retriever = RAGRetriever(max_context_memories=5)
