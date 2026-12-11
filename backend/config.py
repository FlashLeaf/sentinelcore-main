import base64
import os
from pydantic_settings import BaseSettings
from typing import Optional


def _generate_default_key() -> str:
    """Generate a valid 32-byte base64-encoded key for first-time dev use."""
    return base64.b64encode(os.urandom(32)).decode('utf-8')


class Settings(BaseSettings):
    """Application configuration settings."""
    
    # Database
    database_url: str = "sqlite:///./sentinelcore.db"
    database_encryption_key: str = _generate_default_key()
    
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
    env_file_path: str = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"
    )
    
    # TEE Configuration
    tee_mode: str = "simulated"  # "simulated" or "azure"
    
    # Dashboard
    dashboard_port: int = 8501
    
    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse allowed_origins string into list."""
        return [origin.strip() for origin in self.allowed_origins.split(",")]
    
    # Application
    app_name: str = "SentinelCore"
    debug: bool = False
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
