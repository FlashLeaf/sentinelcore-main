"""Test configuration and fixtures."""
import os
import sys

import pytest

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set test environment variables BEFORE importing anything from backend.
# Each run gets a fresh database: rows left by an earlier run were encrypted
# with that run's key and cannot be decrypted by this one.
import base64
import tempfile

_test_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_test_dir, "test_sentinelcore.db")
# The app refuses to start without a key; each run gets its own .env with one.
_env_file = os.path.join(_test_dir, ".env")
with open(_env_file, "w") as f:
    f.write("DATABASE_ENCRYPTION_KEY=" + base64.b64encode(os.urandom(32)).decode() + "\n")
    f.write("SECRET_KEY=" + base64.urlsafe_b64encode(os.urandom(48)).decode() + "\n")
os.environ["SENTINELCORE_ENV_FILE"] = _env_file
os.environ.pop("DATABASE_ENCRYPTION_KEY", None)
os.environ.pop("SECRET_KEY", None)
os.environ.setdefault("TEE_MODE", "simulated")
# Policy edits in tests go to a copy, never to the repository's rules.json.
import shutil

_rules_copy = os.path.join(_test_dir, "rules.json")
shutil.copy(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "backend", "policy", "rules.json"), _rules_copy)
os.environ["POLICY_RULES_PATH"] = _rules_copy


@pytest.fixture(scope="session")
def api_base_url():
    """Base URL for API tests."""
    return os.getenv("API_BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def test_encryption_key():
    """Test encryption key."""
    from backend.memory.crypto import MemoryCrypto
    return MemoryCrypto.generate_key()


@pytest.fixture
def clean_test_user():
    """Generate a clean test user ID."""
    import time
    return f"test_{int(time.time() * 1000)}"


@pytest.fixture(scope="session")
def test_client():
    """FastAPI TestClient — runs API tests without a separate server."""
    from fastapi.testclient import TestClient

    from backend.database import init_db
    from backend.main import app

    # Initialize test database
    init_db()

    client = TestClient(app)
    yield client


@pytest.fixture
def db_session():
    """Provide a database session for tests."""
    from backend.database import SessionLocal, init_db
    init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def permissive_umask():
    """New files default to readable by everyone (umask 022, the usual setting), so
    tests about file permissions give the same result on every machine."""
    old = os.umask(0o022)
    yield
    os.umask(old)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Each test starts with a fresh rate-limit budget (all tests share one client IP)."""
    from backend.auth import lockout
    from backend.limiter import limiter
    limiter.reset()
    lockout.reset()
    yield
