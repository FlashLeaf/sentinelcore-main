"""Hash-chained audit log: the one place entries are written and verified.

Each entry's hash covers every recorded field plus the previous entry's hash,
so editing, deleting or reordering an entry is detected by verify_chain().
"""
import hashlib
import json
import random
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.models import AuditLog

GENESIS = "genesis"
MAX_ATTEMPTS = 50

# Serialises appends within one process. Across processes (several workers or
# servers), the unique prev_hash constraint rejects a fork and the append retries.
_append_lock = threading.Lock()
HASHED_FIELDS = (
    "user_id", "request_type", "prompt", "response", "policy_applied",
    "redactions_made", "policy_violations", "details", "success",
)


def entry_hash(entry: AuditLog) -> str:
    """SHA-256 over the entry's recorded fields, timestamp and prev_hash."""
    payload = {field: getattr(entry, field) for field in HASHED_FIELDS}
    payload["timestamp"] = entry.timestamp.replace(tzinfo=None).isoformat()
    payload["prev_hash"] = entry.prev_hash
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def append_audit_log(db: Session, **fields) -> AuditLog:
    """Append an entry linked to the latest one and commit it.

    Safe under concurrency: if another writer appended first, the commit fails
    on the unique prev_hash and this entry is relinked to the new latest entry.
    """
    for attempt in range(MAX_ATTEMPTS):
        with _append_lock:
            last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
            entry = AuditLog(
                user_id=fields.get("user_id", ""),
                request_type=fields.get("request_type", ""),
                prompt=fields.get("prompt"),
                response=fields.get("response"),
                policy_applied=fields.get("policy_applied", "default"),
                redactions_made=fields.get("redactions_made"),
                policy_violations=fields.get("policy_violations"),
                details=fields.get("details"),
                success=fields.get("success", True),
                timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
                prev_hash=last.log_hash if last else GENESIS,
            )
            entry.log_hash = entry_hash(entry)
            db.add(entry)
            try:
                db.commit()
                return entry
            except (IntegrityError, OperationalError):
                # Another writer took this link (or held the write lock): retry.
                db.rollback()
        time.sleep(random.uniform(0, 0.005 * (attempt + 1)))
    raise RuntimeError("Could not append to the audit log: too much contention")


def verify_chain(db: Session, limit: Optional[int] = None) -> dict:
    """Recompute every hash from the start of the log and check each link."""
    query = db.query(AuditLog).order_by(AuditLog.id.asc())
    entries = query.limit(limit).all() if limit else query.all()

    expected_prev = GENESIS
    for entry in entries:
        if entry.prev_hash != expected_prev or entry.log_hash != entry_hash(entry):
            return {
                "chain_valid": False,
                "checked": len(entries),
                "broken_at_log_id": entry.id,
                "message": f"Chain broken at log ID {entry.id}: possible tampering",
            }
        expected_prev = entry.log_hash

    return {
        "chain_valid": True,
        "checked": len(entries),
        "message": "Audit chain integrity verified" if entries else "No logs to verify",
    }
