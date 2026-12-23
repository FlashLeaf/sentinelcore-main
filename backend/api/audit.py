"""Audit log API endpoints."""
import csv
import io
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.audit_chain import verify_chain
from backend.auth.security import get_current_admin_user
from backend.database import get_db
from backend.models import AuditLog, User
from backend.timeutil import utc_now_naive

router = APIRouter(tags=["audit"])


@router.get("/audit_logs")
async def get_audit_logs(
    user_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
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
async def get_audit_stats(
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """Get audit statistics for the last 24 hours."""
    since = utc_now_naive() - timedelta(hours=24)

    total_requests = db.query(AuditLog).filter(AuditLog.timestamp >= since).count()
    successful_requests = db.query(AuditLog).filter(
        AuditLog.timestamp >= since,
        AuditLog.success.is_(True)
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
async def verify_audit_chain(
    limit: int | None = Query(default=None, ge=1),
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Verify the audit log hash chain: recompute every entry's hash from its
    stored fields and check each link to the previous entry.

    Checks the whole log unless `limit` is given; then only the oldest `limit`
    entries are checked, and `checked` in the answer says how many.
    """
    return verify_chain(db, limit=limit)


@router.get("/audit/export")
async def export_audit_logs(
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
