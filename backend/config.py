import base64
import binascii
import os
import sys
from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings
from typing import Optional

from backend.env_file import ENV_FILE

KEY_HELP = (
    "DATABASE_ENCRYPTION_KEY must be a base64-encoded 32-byte key. "
    "Create one with `python generate_key.py`, which writes it to .env. "
    "Keep it: data encrypted with a key cannot be read with any other."
)


class Settings(BaseSettings):
    """Application configuration settings."""
    
    # Database
    database_url: str = "sqlite:///./sentinelcore.db"
    # Required. There is deliberately no default: a key generated at startup
    # would differ on every restart and make earlier data unreadable.
    database_encryption_key: str
    
    # Azure Configuration
    azure_tenant_id: Optional[str] = None
    azure_client_id: Optional[str] = None
    azure_client_secret: Optional[str] = None
    
    # LLM Configuration
    openai_api_key: Optional[str] = None
    vllm_endpoint: str = "http://localhost:8000/v1"
    
    # Policy Configuration
    default_ttl_hours: int = 24
    enable_pii_redaction: bool = True
    policy_rules_path: str = "backend/policy/rules.json"
    
    # Security & Auth
    secret_key: str = "dev-secret-key-CHANGE-IN-PRODUCTION"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 1 day
    allowed_origins: str = "http://localhost:3000,http://localhost:8080,http://localhost:8501"
    
    # File the encryption key is persisted to on rotation
    env_file_path: str = ENV_FILE
    
    # TEE Configuration
    tee_mode: str = "simulated"  # "simulated" or "azure"
    
    # Dashboard
    dashboard_port: int = 8501
    
    @field_validator("database_encryption_key")
    @classmethod
    def _valid_encryption_key(cls, value: str) -> str:
        try:
            raw = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(KEY_HELP)
        if len(raw) != 32:
            raise ValueError(KEY_HELP)
        return value

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse allowed_origins string into list."""
        return [origin.strip() for origin in self.allowed_origins.split(",")]
    
    # Application
    app_name: str = "SentinelCore"
    debug: bool = False
    
    class Config:
        env_file = ENV_FILE
        case_sensitive = False


def _load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as e:
        if any(err["loc"] == ("database_encryption_key",) for err in e.errors()):
            sys.exit(f"SentinelCore cannot start: {KEY_HELP} (looked in {ENV_FILE})")
        raise


# Global settings instance
settings = _load_settings()
