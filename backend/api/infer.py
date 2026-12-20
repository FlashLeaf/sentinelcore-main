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
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.audit_chain import append_audit_log
from backend.auth.security import get_current_user
from backend.database import get_db
from backend.filter.pii_detector import pii_detector
from backend.limiter import limiter
from backend.memory.store import memory_store
from backend.models import User
from backend.policy.engine import policy_engine, require_known_policy

router = APIRouter(tags=["inference"])


class InferRequest(BaseModel):
    prompt: str
    policy_tag: str = "default"


class InferResponse(BaseModel):
    response: str
    redactions: list[dict]
    policy_applied: str
    memory_count: int
    input_pii_detected: list[dict]
    prompt_redactions: list[dict]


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

    The SentinelCore pipeline: scan the prompt for PII, check it against the
    policy, add the user's memories as context, mask PII in the prompt and the
    context, call the model, redact its answer, store the exchange as an
    encrypted memory and write an audit entry.
    It all runs in the ordinary server process: the TEE is simulated.
    """
    require_known_policy(payload.policy_tag)

    # Step 1: Scan input for PII
    input_pii = pii_detector.scan_input(payload.prompt)

    # Step 2: Policy check
    is_allowed, violation_reason = policy_engine.is_allowed(
        payload.prompt, payload.policy_tag
    )
    if not is_allowed:
        # Log policy violation
        append_audit_log(
            db,
            user_id=current_user.user_id,
            request_type="infer",
            prompt=pii_detector.redact_for_storage(payload.prompt),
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

    # Step 4: Mask PII in what the model will see, per the policy. Memories keep
    # the original (encrypted), so they are masked again each time they are replayed.
    redaction_rules = policy_engine.get_redaction_rules(payload.policy_tag)
    masked_prompt = pii_detector.redact_pii(payload.prompt, redaction_rules, synthetic=False)
    masked_context = pii_detector.redact_pii(context, redaction_rules, synthetic=False).redacted_text

    # Step 5: Generate response using LLM
    from backend.llm.service import llm_service
    raw_response = llm_service.generate(
        prompt=masked_prompt.redacted_text,
        context=masked_context,
        max_tokens=500
    )

    # Step 6: Redact PII from output
    redaction_result = pii_detector.redact_pii(raw_response, redaction_rules)

    # Step 7: Store new memory (encrypted)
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

    # Step 8: Log audit
    append_audit_log(
        db,
        user_id=current_user.user_id,
        request_type="infer",
        prompt=pii_detector.redact_for_storage(payload.prompt),
        response=pii_detector.redact_for_storage(redaction_result.redacted_text),
        policy_applied=payload.policy_tag,
        redactions_made=json.dumps(redaction_result.redactions),
        success=True,
        details=json.dumps({
            "input_pii": input_pii,
            "prompt_masked": [r["type"] for r in masked_prompt.redactions],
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
        input_pii_detected=input_pii,
        prompt_redactions=masked_prompt.redactions
    )


@router.get("/chat/history/{user_id}")
async def get_history(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get chat history for a user (backward compat). Owner or admin only."""
    if current_user.role != "admin" and current_user.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this history")
    memories = memory_store.get_memories(db, user_id)
    return {
        "user_id": user_id,
        "memory_count": len(memories),
        "memories": memories
    }
