"""Memory management API endpoints.

PRD endpoints:
- POST /store_memory: Save encrypted memory with TTL and policy tag
- GET /get_memories/{user_id}: Retrieve decrypted memories
- DELETE /sanitize_user/{user_id}: "Forget Me" with cryptographic proof
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional
import json

from backend.database import get_db
from backend.audit_chain import append_audit_log
from backend.models import Memory, User
from backend.memory.store import memory_store
from backend.tee.enclave import enclave_context
from backend.auth.security import get_current_user, get_current_admin_user
from backend.policy.engine import policy_engine, require_known_policy


router = APIRouter(tags=["memory"])


def resolve_ttl(policy_tag: str, requested: Optional[int]) -> int:
    """The policy's TTL, or a shorter one the client asked for."""
    require_known_policy(policy_tag)
    policy_ttl = policy_engine.get_ttl(policy_tag)
    if requested is None:
        return policy_ttl
    if requested > policy_ttl:
        raise HTTPException(
            status_code=400,
            detail=f"ttl_hours {requested} exceeds policy '{policy_tag}' maximum of {policy_ttl} hours",
        )
    return requested


class StoreMemoryRequest(BaseModel):
    content: str
    data_type: str = "document"  # conversation, document, context
    # Optional: the policy sets the TTL. A client may ask for a shorter one only.
    ttl_hours: Optional[int] = Field(default=None, ge=1)
    policy_tag: str = "default"


class StoreMemoryResponse(BaseModel):
    status: str
    memory_id: int
    user_id: str
    data_type: str
    ttl_hours: int
    policy_tag: str


class SanitizeResponse(BaseModel):
    status: str
    deleted_count: int
    user_id: str
    deletion_proof: dict


@router.post("/store_memory", response_model=StoreMemoryResponse)
async def store_memory(
    request: StoreMemoryRequest, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Store encrypted memory entry with TTL and policy binding.
    
    Content is encrypted with AES-256-GCM before storage.
    Each memory carries its own policy tag for fine-grained governance.
    """
    ttl_hours = resolve_ttl(request.policy_tag, request.ttl_hours)
    memory = memory_store.store_memory(
        db=db,
        user_id=current_user.user_id,
        content=request.content,
        ttl_hours=ttl_hours,
        policy_tag=request.policy_tag,
        data_type=request.data_type
    )
    
    # Audit log
    append_audit_log(db, 
        user_id=current_user.user_id,
        request_type="store_memory",
        policy_applied=request.policy_tag,
        success=True,
        details=json.dumps({
            "memory_id": memory.id,
            "data_type": request.data_type,
            "ttl_hours": ttl_hours,
            "content_length": len(request.content)
        })
    )
    
    return StoreMemoryResponse(
        status="stored",
        memory_id=memory.id,
        user_id=current_user.user_id,
        data_type=request.data_type,
        ttl_hours=ttl_hours,
        policy_tag=request.policy_tag
    )


@router.get("/get_memories/{user_id}")
async def get_memories(
    user_id: str,
    include_expired: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve decrypted memories for a user.
    
    Decryption happens inside the TEE boundary.
    Expired memories are excluded by default (TTL enforcement).
    """
    if current_user.role != "admin" and current_user.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access these memories")
        
    memories = memory_store.get_memories(db, user_id, include_expired=include_expired)
    
    active_count = sum(1 for m in memories if not m["is_expired"])
    expired_count = sum(1 for m in memories if m["is_expired"])
    
    return {
        "user_id": user_id,
        "total_memories": len(memories),
        "active_memories": active_count,
        "expired_memories": expired_count,
        "memories": memories
    }


@router.delete("/sanitize_user/{user_id}", response_model=SanitizeResponse)
async def sanitize_user(
    user_id: str, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Implement "Forget Me" — delete all user data with cryptographic proof.
    
    This is the core user rights feature. The deletion is executed inside
    the TEE and produces a SHA-256 proof hash that can be independently
    verified. The proof includes the attestation token to prove the
    deletion happened inside the secure enclave.
    """
    if current_user.role != "admin" and current_user.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to delete these memories")
        
    # Get memory IDs before deletion (for proof)
    memories = db.query(Memory).filter(Memory.user_id == user_id).all()
    memory_ids = [m.id for m in memories]
    
    # Delete all memories
    deleted_count = memory_store.forget_user(db, user_id)
    
    # Create cryptographic deletion proof
    proof = enclave_context.create_deletion_proof(user_id, memory_ids)
    
    # Audit log (with hash chain)
    append_audit_log(db,
        user_id=user_id,
        request_type="forget_me",
        policy_applied="user_rights",
        success=True,
        details=json.dumps({
            "deleted_count": deleted_count,
            "deleted_memory_ids": memory_ids,
            "deletion_proof_hash": proof.proof_hash
        })
    )
    
    return SanitizeResponse(
        status="deleted",
        deleted_count=deleted_count,
        user_id=user_id,
        deletion_proof=proof.to_dict()
    )


@router.post("/memory/cleanup")
async def cleanup_expired(
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Cleanup expired memories (TTL enforcement). Admin only.
    This would typically run as a background task.
    """
    deleted_count = memory_store.cleanup_expired(db)
    return {
        "status": "completed",
        "deleted_count": deleted_count
    }
