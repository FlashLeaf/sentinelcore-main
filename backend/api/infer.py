"""Inference API endpoint (POST /infer).

Core endpoint that processes prompts through the SentinelCore pipeline:
1. Input PII scan
2. Policy enforcement
3. RAG context retrieval from encrypted memory
4. LLM inference
5. Output PII redaction
6. Memory storage
7. Audit logging
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import json

from backend.database import get_db
from backend.models import AuditLog, User
from backend.memory.store import memory_store
from backend.policy.engine import policy_engine
from backend.filter.pii_detector import pii_detector
from backend.auth.security import get_current_user
from backend.limiter import limiter


router = APIRouter(tags=["inference"])


class InferRequest(BaseModel):
    prompt: str
    policy_tag: str = "default"


class InferResponse(BaseModel):
    response: str
    redactions: List[dict]
    policy_applied: str
    memory_count: int
    input_pii_detected: List[dict]


@router.post("/infer", response_model=InferResponse)
@limiter.limit("10/minute")
async def infer(
    request: Request,
    payload: InferRequest, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Process inference request with policy enforcement and PII redaction.
    
    This is the main endpoint that implements the SentinelCore pipeline:
    all processing happens inside the TEE boundary.
    """
    # Step 1: Scan input for PII
    input_pii = pii_detector.scan_input(payload.prompt)
    
    # Step 2: Policy check
    is_allowed, violation_reason = policy_engine.is_allowed(
        payload.prompt, payload.policy_tag
    )
    if not is_allowed:
        # Log policy violation
        _log_audit(
            db,
            user_id=current_user.user_id,
            request_type="infer",
            prompt=payload.prompt,
            policy_applied=payload.policy_tag,
            policy_violations=json.dumps({"reason": violation_reason}),
            success=False,
            details=json.dumps({
                "input_pii": input_pii,
                "blocked": True,
                "reason": violation_reason
            })
        )
        raise HTTPException(
            status_code=403, 
            detail=f"Policy violation: {violation_reason}"
        )
    
    # Step 3: Load memories and build RAG context
    from backend.llm.rag import rag_retriever
    memories, context = rag_retriever.retrieve_relevant(
        db, current_user.user_id, query=payload.prompt
    )
    
    # Step 4: Generate response using LLM
    from backend.llm.service import llm_service
    raw_response = llm_service.generate(
        prompt=payload.prompt,
        context=context,
        max_tokens=500
    )
    
    # Step 5: Redact PII from output
    redaction_rules = policy_engine.get_redaction_rules(payload.policy_tag)
    redaction_result = pii_detector.redact_pii(raw_response, redaction_rules)
    
    # Step 6: Store new memory (encrypted)
    ttl = policy_engine.get_ttl(payload.policy_tag)
    conversation_entry = f"User: {payload.prompt}\nAssistant: {redaction_result.redacted_text}"
    memory_store.store_memory(
        db=db,
        user_id=current_user.user_id,
        content=conversation_entry,
        ttl_hours=ttl,
        policy_tag=payload.policy_tag,
        data_type="conversation"
    )
    
    # Step 7: Log audit
    _log_audit(
        db,
        user_id=current_user.user_id,
        request_type="infer",
        prompt=payload.prompt,
        response=redaction_result.redacted_text,
        policy_applied=payload.policy_tag,
        redactions_made=json.dumps(redaction_result.redactions),
        success=True,
        details=json.dumps({
            "input_pii": input_pii,
            "memory_count": len(memories) + 1,
            "context_length": len(context),
            "redaction_count": len(redaction_result.redactions),
            "policy_summary": policy_engine.get_policy_summary(payload.policy_tag)
        })
    )
    
    return InferResponse(
        response=redaction_result.redacted_text,
        redactions=redaction_result.redactions,
        policy_applied=payload.policy_tag,
        memory_count=len(memories) + 1,
        input_pii_detected=input_pii
    )


@router.get("/chat/history/{user_id}")
@limiter.limit("30/minute")
async def get_history(request: Request, user_id: str, db: Session = Depends(get_db)):
    """Get chat history for a user (backward compat)."""
    memories = memory_store.get_memories(db, user_id)
    return {
        "user_id": user_id,
        "memory_count": len(memories),
        "memories": memories
    }


def _log_audit(db: Session, **kwargs):
    """Create an audit log entry with hash chaining."""
    # Get previous hash for chain
    last_log = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = last_log.log_hash if last_log and last_log.log_hash else "genesis"
    
    timestamp = kwargs.get("timestamp", None)
    if timestamp is None:
        from datetime import datetime
        timestamp = datetime.utcnow().isoformat() + "Z"
    
    log_hash = AuditLog.compute_hash(
        user_id=kwargs.get("user_id", ""),
        request_type=kwargs.get("request_type", ""),
        timestamp=str(timestamp),
        details=kwargs.get("details", ""),
        prev_hash=prev_hash
    )
    
    audit_log = AuditLog(
        user_id=kwargs.get("user_id", ""),
        request_type=kwargs.get("request_type", ""),
        prompt=kwargs.get("prompt"),
        response=kwargs.get("response"),
        policy_applied=kwargs.get("policy_applied", "default"),
        redactions_made=kwargs.get("redactions_made"),
        policy_violations=kwargs.get("policy_violations"),
        details=kwargs.get("details"),
        success=kwargs.get("success", True),
        log_hash=log_hash,
        prev_hash=prev_hash
    )
    db.add(audit_log)
    db.commit()
