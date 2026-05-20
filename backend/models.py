"""Database models for SentinelCore."""
import hashlib
import json
from sqlalchemy import Column, Integer, String, LargeBinary, DateTime, Boolean, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
from datetime import datetime, timedelta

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
        return datetime.utcnow() > expiry_time
    
    def expires_at(self) -> datetime:
        """Compute expiration datetime."""
        if self.created_at is None:
            return datetime.utcnow()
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
    prev_hash = Column(String(64), nullable=True)  # Hash of previous entry (chain)
    
    @staticmethod
    def compute_hash(user_id: str, request_type: str, timestamp: str, 
                     details: str = "", prev_hash: str = "") -> str:
        """Compute SHA-256 hash for this log entry (tamper evidence)."""
        payload = json.dumps({
            "user_id": user_id,
            "request_type": request_type,
            "timestamp": timestamp,
            "details": details,
            "prev_hash": prev_hash
        }, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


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
    mfa_secret = Column(String(100), nullable=True)
    mfa_enabled = Column(Boolean, default=False)


class RefreshToken(Base):
    """Refresh tokens for maintaining long-lived sessions securely."""
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), index=True, nullable=False)
    token = Column(String(255), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
