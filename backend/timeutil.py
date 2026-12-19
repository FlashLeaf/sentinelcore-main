"""UTC time helpers, replacing the deprecated datetime.utcnow()."""
from datetime import UTC, datetime


def utc_now_naive() -> datetime:
    """Current UTC time without tzinfo: the form stored in, and compared with,
    the database's DateTime columns."""
    return datetime.now(UTC).replace(tzinfo=None)


def utc_iso() -> str:
    """Current UTC time as ISO 8601 with a Z suffix, e.g. 2026-12-16T10:00:00.123456Z."""
    return utc_now_naive().isoformat() + "Z"
