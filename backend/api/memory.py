"""Memory management API endpoints.

PRD endpoints:
- POST /store_memory: Save encrypted memory with TTL and policy tag
- GET /get_memories/{user_id}: Retrieve decrypted memories
- DELETE /sanitize_user/{user_id}: "Forget Me" with cryptographic proof
"""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.audit_chain import append_audit_log
from backend.auth.security import get_current_admin_user, get_current_user
from backend.database import get_db
from backend.memory.store import memory_store
from backend.models import Memory, User
from backend.policy.engine import policy_engine, require_known_policy
from backend.tee.enclave import enclave_context

router = APIRouter(tags=["memory"])


def resolve_ttl(policy_tag: str, requested: int | None) -> int:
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
    ttl_hours: int | None = Field(default=None, ge=1)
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve decrypted memories for a user.

    The server decrypts them with the database key, in its ordinary process:
    the TEE is simulated. Memories past their TTL are deleted, never returned.
    """
    if current_user.role != "admin" and current_user.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access these memories")

    memories = memory_store.get_memories(db, user_id)

    return {
        "user_id": user_id,
        "total_memories": len(memories),
        "active_memories": len(memories),
        "memories": memories
    }


@router.delete("/sanitize_user/{user_id}", response_model=SanitizeResponse)
async def sanitize_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    "Forget me": delete all of a user's memories. The account and its audit
    entries stay.

    Returns a SHA-256 receipt of which memories were deleted and when, also
    kept in the audit log. It is a record, not a proof: the TEE is simulated,
    so nothing shows where the deletion ran, and the response shortens the
    attestation token, so a client cannot recompute the hash.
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
    Delete expired memories now (TTL enforcement). Admin only.
    The server also does this at startup and on a schedule.
    """
    deleted_count = memory_store.cleanup_expired(db)
    return {
        "status": "completed",
        "deleted_count": deleted_count
    }
