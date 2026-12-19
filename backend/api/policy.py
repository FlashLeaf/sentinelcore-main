"""Policy endpoints. Reading the summary is public; reading or changing the full
rules is admin-only, and every change is written to the audit log."""
import hashlib
import json

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.audit_chain import append_audit_log
from backend.auth.security import get_current_admin_user
from backend.database import get_db
from backend.models import User
from backend.policy.engine import policy_engine
from backend.policy.schema import InvalidRulesError

router = APIRouter(tags=["policies"])


def _fingerprint(rules: dict) -> str:
    return hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()


@router.get("/policies")
async def get_policies():
    """Available policy names and a summary of each."""
    policies = policy_engine.get_available_policies()
    return {
        "available_policies": policies,
        "details": {tag: policy_engine.get_policy_summary(tag) for tag in policies},
    }


@router.get("/policies/rules")
async def get_policy_rules(current_admin: User = Depends(get_current_admin_user)):
    """The full rules document, for editing."""
    return policy_engine.rules


@router.put("/policies")
async def update_policy_rules(
    rules: dict = Body(...),
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    """Replace the rules. Takes effect immediately; invalid rules change nothing."""
    previous = _fingerprint(policy_engine.rules)
    try:
        policy_engine.save_rules(rules)
    except InvalidRulesError as e:
        raise HTTPException(status_code=400, detail=f"Invalid policy rules: {e}") from e

    append_audit_log(
        db,
        user_id=current_admin.user_id,
        request_type="policy_update",
        policy_applied="-",
        details=json.dumps({
            "previous_rules_sha256": previous,
            "new_rules_sha256": _fingerprint(rules),
            "new_rules": rules,
        }),
    )
    return {"status": "updated", "available_policies": policy_engine.get_available_policies()}
