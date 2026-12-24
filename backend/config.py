import base64
import binascii
import sys

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.env_file import ENV_FILE

KEY_HELP = (
    "DATABASE_ENCRYPTION_KEY must be a base64-encoded 32-byte key. "
    "Create one with `python generate_key.py`, which writes it to .env. "
    "Keep it: data encrypted with a key cannot be read with any other."
)

PENDING_KEY_HELP = (
    "DATABASE_ENCRYPTION_KEY_PENDING is not a valid key. Key rotation writes it and "
    "nothing else should; restore .env from a backup."
)

SECRET_HELP = (
    "SECRET_KEY must be a random secret of at least 32 characters; it signs login tokens. "
    "Create one with `python generate_key.py`, which writes it to .env."
)
MIN_SECRET_LENGTH = 32
# Values that are public (this repo's old default and the .env.example placeholder):
# a token signed with one of them could be forged by anyone.
KNOWN_SECRETS = {"dev-secret-key-CHANGE-IN-PRODUCTION", "your-secret-key-for-jwt-signing"}


class Settings(BaseSettings):
    """Application configuration settings."""

    # Database
    database_url: str = "sqlite:///./sentinelcore.db"
    # Required. There is deliberately no default: a key generated at startup
    # would differ on every restart and make earlier data unreadable.
    database_encryption_key: str
    # Set only while a key rotation is under way: the new key, saved before the
    # data needs it (see backend/api/crypto.py).
    database_encryption_key_pending: str | None = None

    # Azure Configuration
    azure_tenant_id: str | None = None
    azure_client_id: str | None = None
    azure_client_secret: str | None = None

    # LLM Configuration
    openai_api_key: str | None = None
    # Where the /v1 gateway forwards chat completions (any OpenAI-compatible API,
    # such as OpenRouter), and its key; OPENAI_API_KEY is used if no key is set.
    upstream_base_url: str = "https://api.openai.com/v1"
    upstream_api_key: str | None = None
    vllm_endpoint: str = "http://localhost:8000/v1"

    # Policy Configuration
    default_ttl_hours: int = 24
    memory_cleanup_interval_minutes: int = 10
    enable_pii_redaction: bool = True
    policy_rules_path: str = "backend/policy/rules.json"
    # The gateway's egress policy (backend/flow/egress.py), and whether it blocks
    # ("enforce") or only records its decisions ("monitor"). The shipped policy
    # knows no tools, so enforcing it would refuse every action after any tool
    # result: list your tools first, then enforce.
    egress_policy_path: str = "backend/flow/egress.yaml"
    egress_mode: str = "monitor"

    # Security & Auth
    # Required, no default: a default in the code would let anyone sign tokens.
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 1 day
    allowed_origins: str = "http://localhost:3000,http://localhost:8080,http://localhost:8501"

    # File the encryption key is persisted to on rotation
    env_file_path: str = ENV_FILE

    # TEE Configuration
    tee_mode: str = "simulated"  # "simulated" or "azure"

    # Dashboard
    dashboard_port: int = 8501

    @field_validator("database_encryption_key", "database_encryption_key_pending")
    @classmethod
    def _valid_encryption_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            raw = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(KEY_HELP) from None
        if len(raw) != 32:
            raise ValueError(KEY_HELP)
        return value

    @field_validator("egress_mode")
    @classmethod
    def _known_egress_mode(cls, value: str) -> str:
        if value not in ("monitor", "enforce"):
            raise ValueError("egress_mode must be 'monitor' or 'enforce'")
        return value

    @field_validator("secret_key")
    @classmethod
    def _strong_secret_key(cls, value: str) -> str:
        if value in KNOWN_SECRETS or len(value) < MIN_SECRET_LENGTH:
            raise ValueError(SECRET_HELP)
        return value

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse allowed_origins string into list."""
        return [origin.strip() for origin in self.allowed_origins.split(",")]

    # Application
    app_name: str = "SentinelCore"
    debug: bool = False

    model_config = SettingsConfigDict(env_file=ENV_FILE, case_sensitive=False)


def _load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as e:
        bad = {err["loc"] for err in e.errors()}
        problems = [help_text for field, help_text in (
            ("database_encryption_key", KEY_HELP),
            ("database_encryption_key_pending", PENDING_KEY_HELP),
            ("secret_key", SECRET_HELP))
            if (field,) in bad]
        if problems:
            sys.exit("SentinelCore cannot start: " + " ".join(problems)
                     + f" (looked in {ENV_FILE})")
        raise


# Global settings instance
settings = _load_settings()
