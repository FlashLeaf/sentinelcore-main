"""Database models for SentinelCore."""
from datetime import datetime, timedelta

from sqlalchemy import Boolean, Column, DateTime, Integer, LargeBinary, String, Text
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func

from backend.timeutil import utc_now_naive

Base = declarative_base()


class Memory(Base):
    """Encrypted memory storage with policy binding."""
    __tablename__ = "memories"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), index=True, nullable=False)
    data_type = Column(String(50), nullable=False, default="conversation")  # conversation, document, context
    content_encrypted = Column(LargeBinary, nullable=False)  # AES-256-GCM encrypted
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ttl_hours = Column(Integer, nullable=False)
    policy_tag = Column(String(100), nullable=False, default="default")

    def is_expired(self) -> bool:
        """Check if memory has expired based on TTL."""
        if self.created_at is None:
            return False
        expiry_time = self.created_at.replace(tzinfo=None) + timedelta(hours=self.ttl_hours)
        return utc_now_naive() > expiry_time

    def expires_at(self) -> datetime:
        """Compute expiration datetime."""
        if self.created_at is None:
            return utc_now_naive()
        return self.created_at.replace(tzinfo=None) + timedelta(hours=self.ttl_hours)


class AuditLog(Base):
    """Audit trail for all requests and policy decisions.

    Uses hash chaining for tamper evidence:
    each log entry's hash includes the previous entry's hash.
    """
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), index=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    request_type = Column(String(50), nullable=False)  # infer, store_memory, forget_me, etc.
    prompt = Column(Text, nullable=True)
    response = Column(Text, nullable=True)
    policy_applied = Column(String(100), nullable=False)
    redactions_made = Column(Text, nullable=True)  # JSON string of redaction details
    policy_violations = Column(Text, nullable=True)  # JSON string of violations
    details = Column(Text, nullable=True)  # JSON string with full request/response details
    success = Column(Boolean, default=True)
    log_hash = Column(String(64), nullable=True)  # SHA-256 hash of this entry
    # Hash of previous entry (chain). Unique: two entries pointing at the same
    # predecessor would fork the chain, so the database refuses the second.
    prev_hash = Column(String(64), nullable=True, unique=True, index=True)


class User(Base):
    """User management for access control and authentication."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(50), default="user", nullable=False)  # user, admin
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_active = Column(DateTime(timezone=True), onupdate=func.now())
    is_active = Column(Boolean, default=True)


class EncryptionKeyCheck(Base):
    """One value encrypted with the current key, checked at startup so a wrong
    key is reported instead of silently hiding data. See memory/key_check.py."""
    __tablename__ = "encryption_key_check"

    id = Column(Integer, primary_key=True)
    ciphertext = Column(LargeBinary, nullable=False)
