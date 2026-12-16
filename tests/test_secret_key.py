"""The JWT signing secret must be set by the operator: with a built-in default,
anyone who reads the code can sign an admin token.

Startup cases run the app in a fresh Python process, as in test_encryption_key.py.
"""
import base64
import json
import os
import subprocess
import sys
import textwrap
from datetime import UTC, datetime, timedelta

import jwt
import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_DEFAULT = "dev-secret-key-CHANGE-IN-PRODUCTION"
PLACEHOLDER = "your-secret-key-for-jwt-signing"

CHILD = textwrap.dedent("""
    import json, os
    from fastapi.testclient import TestClient
    from backend.main import app
    out = {}
    with TestClient(app) as c:
        if os.environ["STEP"] == "login":
            c.post("/auth/register", json={"user_id": "alice", "password": "pw-123456"})
            r = c.post("/auth/token", data={"username": "alice", "password": "pw-123456"})
            out["token"] = r.json()["access_token"]
        else:
            r = c.get("/get_memories/alice",
                      headers={"Authorization": "Bearer " + os.environ["TOKEN"]})
            out["status"] = r.status_code
    print("RESULT " + json.dumps(out))
""")


def strong_secret():
    return base64.urlsafe_b64encode(os.urandom(48)).decode()


def db_key():
    return base64.b64encode(os.urandom(32)).decode()


def start(tmp_path, env_text, step="login", token=""):
    env_file = tmp_path / ".env"
    env_file.write_text(env_text)
    env = {k: v for k, v in os.environ.items()
           if k not in ("DATABASE_ENCRYPTION_KEY", "SECRET_KEY")}
    env.update({
        "SENTINELCORE_ENV_FILE": str(env_file),
        "DATABASE_URL": f"sqlite:///{tmp_path / 'app.db'}",
        "STEP": step, "TOKEN": token, "PYTHONPATH": REPO_ROOT,
    })
    proc = subprocess.run([sys.executable, "-c", CHILD], cwd=REPO_ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    results = [line for line in proc.stdout.splitlines() if line.startswith("RESULT ")]
    return proc, (json.loads(results[-1][7:]) if results else None)


def test_startup_fails_without_a_secret_key(tmp_path):
    proc, out = start(tmp_path, f"DATABASE_ENCRYPTION_KEY={db_key()}\n")
    assert proc.returncode != 0
    assert out is None
    assert "SECRET_KEY" in proc.stderr
    assert "generate_key.py" in proc.stderr


@pytest.mark.parametrize("weak", [
    OLD_DEFAULT,                 # the old built-in default, public in git history
    PLACEHOLDER,                 # the .env.example placeholder
    "short-but-not-empty-123",   # under 32 characters
])
def test_startup_fails_with_a_weak_secret_key(tmp_path, weak):
    proc, out = start(tmp_path, f"DATABASE_ENCRYPTION_KEY={db_key()}\nSECRET_KEY={weak}\n")
    assert proc.returncode != 0
    assert out is None
    assert "SECRET_KEY" in proc.stderr


def test_login_token_still_works_after_a_restart(tmp_path):
    env_text = f"DATABASE_ENCRYPTION_KEY={db_key()}\nSECRET_KEY={strong_secret()}\n"
    proc, out = start(tmp_path, env_text, "login")
    assert proc.returncode == 0, proc.stderr

    proc, out = start(tmp_path, env_text, "use", token=out["token"])
    assert proc.returncode == 0, proc.stderr
    assert out["status"] == 200


def test_token_signed_with_the_old_default_is_rejected(test_client):
    test_client.post("/auth/register", json={"user_id": "forge_victim", "password": "pw-123456"})
    forged = jwt.encode(
        {"sub": "forge_victim", "exp": datetime.now(UTC) + timedelta(hours=1)},
        OLD_DEFAULT, algorithm="HS256")
    r = test_client.get("/get_memories/forge_victim",
                        headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def run_generate_key(env_file):
    env = {k: v for k, v in os.environ.items()
           if k not in ("DATABASE_ENCRYPTION_KEY", "SECRET_KEY")}
    env.update({"SENTINELCORE_ENV_FILE": str(env_file), "PYTHONPATH": REPO_ROOT})
    return subprocess.run([sys.executable, os.path.join(REPO_ROOT, "generate_key.py")],
                          cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=60)


def secret_in(env_file):
    values = [line.split("=", 1)[1] for line in env_file.read_text().splitlines()
              if line.startswith("SECRET_KEY=")]
    assert len(values) == 1
    return values[0]


class TestGenerateKeyWritesSecret:
    def test_replaces_the_placeholder_with_a_strong_secret(self, tmp_path):
        env_file = tmp_path / ".env"
        env_file.write_text(f"SECRET_KEY={PLACEHOLDER}\n")
        assert run_generate_key(env_file).returncode == 0
        secret = secret_in(env_file)
        assert secret != PLACEHOLDER and len(secret) >= 32

        proc, _ = start(tmp_path, env_file.read_text())
        assert proc.returncode == 0, proc.stderr

    def test_keeps_an_existing_strong_secret(self, tmp_path):
        env_file = tmp_path / ".env"
        existing = strong_secret()
        env_file.write_text(f"SECRET_KEY={existing}\n")
        assert run_generate_key(env_file).returncode == 0   # still adds the DB key
        assert secret_in(env_file) == existing

    def test_does_nothing_when_both_keys_exist(self, tmp_path):
        env_file = tmp_path / ".env"
        text = f"DATABASE_ENCRYPTION_KEY={db_key()}\nSECRET_KEY={strong_secret()}\n"
        env_file.write_text(text)
        assert run_generate_key(env_file).returncode != 0
        assert env_file.read_text() == text
