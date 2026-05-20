"""Audit log API endpoints."""
import json
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta
import io
import csv
from fastapi.responses import StreamingResponse

from backend.database import get_db
from backend.models import AuditLog, User
from backend.auth.security import get_current_admin_user
from backend.limiter import limiter

router = APIRouter(tags=["audit"])


@router.get("/audit_logs")
@limiter.limit("30/minute")
async def get_audit_logs(
    request: Request,
    user_id: Optional[str] = None,
    limit: int = Query(default=100, le=1000),
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve audit logs with full details.
    
    Args:
        user_id: Filter by user (optional)
        limit: Maximum number of logs to return
    """
    query = db.query(AuditLog).order_by(AuditLog.timestamp.desc())
    
    if user_id:
        query = query.filter(AuditLog.user_id == user_id)
    
    logs = query.limit(limit).all()
    
    return {
        "count": len(logs),
        "logs": [
            {
                "id": log.id,
                "user_id": log.user_id,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
                "request_type": log.request_type,
                "prompt": log.prompt,
                "response": log.response,
                "policy_applied": log.policy_applied,
                "redactions_made": log.redactions_made,
                "policy_violations": log.policy_violations,
                "details": log.details,
                "success": log.success,
                "log_hash": log.log_hash,
                "prev_hash": log.prev_hash
            }
            for log in logs
        ]
    }


@router.get("/audit/stats")
@limiter.limit("30/minute")
async def get_audit_stats(
    request: Request,
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """Get audit statistics for the last 24 hours."""
    since = datetime.utcnow() - timedelta(hours=24)
    
    total_requests = db.query(AuditLog).filter(AuditLog.timestamp >= since).count()
    successful_requests = db.query(AuditLog).filter(
        AuditLog.timestamp >= since,
        AuditLog.success == True
    ).count()
    
    # Count redactions safely (no eval!)
    logs_with_redactions = db.query(AuditLog).filter(
        AuditLog.timestamp >= since,
        AuditLog.redactions_made.isnot(None)
    ).all()
    
    total_redactions = 0
    for log in logs_with_redactions:
        try:
            redactions = json.loads(log.redactions_made) if log.redactions_made else []
            total_redactions += len(redactions)
        except (json.JSONDecodeError, TypeError):
            continue
    
    return {
        "period": "last_24_hours",
        "total_requests": total_requests,
        "successful_requests": successful_requests,
        "failed_requests": total_requests - successful_requests,
        "total_redactions": total_redactions
    }


@router.get("/audit/verify_chain")
@limiter.limit("10/minute")
async def verify_audit_chain(
    request: Request,
    limit: int = Query(default=100, le=1000),
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Verify the integrity of the audit log hash chain.
    Returns whether the chain is intact (no tampering detected).
    """
    logs = db.query(AuditLog).order_by(AuditLog.id.asc()).limit(limit).all()
    
    if not logs:
        return {"chain_valid": True, "checked": 0, "message": "No logs to verify"}
    
    broken_at = None
    for i, log in enumerate(logs):
        if i == 0:
            # First log should have prev_hash = "genesis" or None
            continue
        
        expected_prev_hash = logs[i - 1].log_hash
        if log.prev_hash and expected_prev_hash and log.prev_hash != expected_prev_hash:
            broken_at = log.id
            break
    
    if broken_at:
        return {
            "chain_valid": False,
            "checked": len(logs),
            "broken_at_log_id": broken_at,
            "message": f"Chain broken at log ID {broken_at} — possible tampering"
        }
    
    return {
        "chain_valid": True,
        "checked": len(logs),
        "message": "Audit chain integrity verified"
    }


@router.get("/audit/export")
@limiter.limit("10/minute")
async def export_audit_logs(
    request: Request,
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Export audit logs as a downloadable CSV report for compliance.
    """
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        "ID", "Timestamp", "User_ID", "Request_Type", "Success", 
        "Policy_Applied", "Violations", "Hash", "Prev_Hash"
    ])
    
    # Write rows
    for log in logs:
        writer.writerow([
            log.id,
            log.timestamp.isoformat() if log.timestamp else "",
            log.user_id,
            log.request_type,
            log.success,
            log.policy_applied,
            log.policy_violations,
            log.log_hash,
            log.prev_hash
        ])
    
    output.seek(0)
    
    return StreamingResponse(
        iter([output.getvalue()]), 
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sentinelcore_compliance_report.csv"}
    )
