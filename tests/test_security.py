"""Regression tests for security bugs found in review, exercised through the HTTP API."""
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_sentinelcore.db")
os.environ.setdefault("TEE_MODE", "simulated")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from backend.database import init_db
    from backend.main import app
    init_db()
    return TestClient(app)


def _uid(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _login(client, uid, password="pw-123456"):
    r = client.post("/auth/token", data={"username": uid, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _register(client, prefix="user", **extra):
    uid = _uid(prefix)
    r = client.post("/auth/register", json={"user_id": uid, "password": "pw-123456", **extra})
    return uid, r


class TestRegistrationCannotGrantAdmin:
    def test_register_with_admin_role_creates_a_normal_user(self, client):
        uid, r = _register(client, role="admin")
        assert r.status_code == 200
        assert r.json()["role"] == "user"

    def test_self_registered_user_cannot_read_audit_logs(self, client):
        uid, _ = _register(client, role="admin")
        assert client.get("/audit_logs", headers=_login(client, uid)).status_code == 403


@pytest.fixture(scope="module")
def admin_headers(client):
    from backend.auth.bootstrap import create_admin
    from backend.database import SessionLocal
    uid = _uid("admin")
    db = SessionLocal()
    create_admin(db, uid, "pw-123456")
    db.close()
    return _login(client, uid)


class TestChatHistoryRequiresAuth:
    def test_anonymous_request_is_rejected(self, client):
        uid, _ = _register(client)
        client.post("/store_memory", json={"content": "secret note"}, headers=_login(client, uid))
        r = client.get(f"/chat/history/{uid}")
        assert r.status_code == 401
        assert "secret note" not in r.text

    def test_other_user_is_forbidden(self, client):
        owner, _ = _register(client)
        other, _ = _register(client)
        assert client.get(f"/chat/history/{owner}", headers=_login(client, other)).status_code == 403

    def test_owner_can_read_own_history(self, client):
        uid, _ = _register(client)
        h = _login(client, uid)
        client.post("/store_memory", json={"content": "my note"}, headers=h)
        r = client.get(f"/chat/history/{uid}", headers=h)
        assert r.status_code == 200
        assert r.json()["memories"][0]["content"] == "my note"


class TestMemoryCleanupIsAdminOnly:
    def test_anonymous_is_rejected(self, client):
        assert client.post("/memory/cleanup").status_code == 401

    def test_normal_user_is_forbidden(self, client):
        uid, _ = _register(client)
        assert client.post("/memory/cleanup", headers=_login(client, uid)).status_code == 403

    def test_admin_can_run_cleanup(self, client, admin_headers):
        r = client.post("/memory/cleanup", headers=admin_headers)
        assert r.status_code == 200
        assert r.json()["status"] == "completed"


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    from backend.config import settings
    path = tmp_path / ".env"
    path.write_text("SECRET_KEY=keep-me\n")
    monkeypatch.setattr(settings, "env_file_path", str(path))
    return path


@pytest.mark.usefixtures("env_file")
class TestKeyRotationKeepsDataReadable:
    def test_memories_survive_rotation(self, client, admin_headers):
        uid, _ = _register(client)
        h = _login(client, uid)
        client.post("/store_memory", json={"content": "survives rotation"}, headers=h)

        r = client.post("/crypto/rotate_key", headers=admin_headers)
        assert r.status_code == 200
        assert r.json()["memories_reencrypted"] >= 1

        memories = client.get(f"/get_memories/{uid}", headers=h).json()["memories"]
        assert [m["content"] for m in memories] == ["survives rotation"]

    def test_response_does_not_disclose_the_key(self, client, admin_headers):
        r = client.post("/crypto/rotate_key", headers=admin_headers)
        assert r.status_code == 200
        assert "new_key" not in r.json()

    def test_normal_user_cannot_rotate(self, client):
        uid, _ = _register(client)
        assert client.post("/crypto/rotate_key", headers=_login(client, uid)).status_code == 403

    def test_new_key_is_persisted_and_other_settings_kept(self, client, admin_headers, env_file):
        from backend.config import settings
        client.post("/crypto/rotate_key", headers=admin_headers)
        text = env_file.read_text()
        assert "SECRET_KEY=keep-me" in text
        assert f"DATABASE_ENCRYPTION_KEY={settings.database_encryption_key}" in text


def test_rotation_refuses_without_env_file(client, admin_headers, tmp_path, monkeypatch):
    from backend.config import settings
    monkeypatch.setattr(settings, "env_file_path", str(tmp_path / "missing.env"))
    assert client.post("/crypto/rotate_key", headers=admin_headers).status_code == 409


class TestAuditChainDetectsTampering:
    def _make_activity(self, client):
        uid, _ = _register(client)
        h = _login(client, uid)
        client.post("/store_memory", json={"content": "audited"}, headers=h)
        client.post("/infer", json={"prompt": "hello there"}, headers=h)

    def test_untouched_chain_is_valid(self, client, admin_headers):
        self._make_activity(client)
        r = client.get("/audit/verify_chain", headers=admin_headers).json()
        assert r["chain_valid"] is True
        assert r["checked"] >= 2

    @pytest.mark.parametrize("field,forged", [
        ("prompt", "nothing happened"),
        ("response", "forged answer"),
        ("details", "{}"),
        ("success", False),
    ])
    def test_edited_entry_breaks_the_chain(self, client, admin_headers, field, forged):
        from backend.database import SessionLocal
        from backend.models import AuditLog
        self._make_activity(client)
        db = SessionLocal()
        entry = db.query(AuditLog).filter(AuditLog.request_type == "infer").order_by(AuditLog.id.desc()).first()
        original = getattr(entry, field)
        setattr(entry, field, forged)
        db.commit()
        try:
            r = client.get("/audit/verify_chain", headers=admin_headers).json()
            assert r["chain_valid"] is False
            assert r["broken_at_log_id"] == entry.id
        finally:
            setattr(entry, field, original)
            db.commit()
            db.close()


EMAIL, PHONE = "alice.pii@corp.example", "555-123-4567"


class TestPIIIsNotStoredOrEchoed:
    @pytest.fixture
    def infer_with_pii(self, client):
        def run(policy_tag="default"):
            uid, _ = _register(client)
            r = client.post(
                "/infer",
                json={"prompt": f"reach me at {EMAIL} or {PHONE}", "policy_tag": policy_tag},
                headers=_login(client, uid),
            )
            assert r.status_code == 200
            return uid, r
        return run

    def test_response_metadata_does_not_echo_pii(self, client, infer_with_pii):
        _, r = infer_with_pii()
        body = r.json()
        assert body["redactions"], "the mock LLM echoes the prompt, so output redaction must fire"
        assert {d["type"] for d in body["input_pii_detected"]} >= {"email", "phone"}
        for field in ("redactions", "input_pii_detected", "response"):
            assert EMAIL not in str(body[field]) and PHONE not in str(body[field])

    @pytest.mark.parametrize("policy_tag", ["default", "open"])
    def test_audit_log_holds_no_raw_pii(self, client, admin_headers, infer_with_pii, policy_tag):
        uid, _ = infer_with_pii(policy_tag)
        logs = client.get("/audit_logs", params={"user_id": uid}, headers=admin_headers).json()["logs"]
        assert logs
        dumped = str(logs)
        assert EMAIL not in dumped
        assert PHONE not in dumped


def test_rotation_refuses_when_key_comes_from_process_environment(client, admin_headers, env_file, monkeypatch):
    # An environment variable outranks .env on restart, so the rotated key would be lost.
    monkeypatch.setenv("DATABASE_ENCRYPTION_KEY", "set-by-the-environment")
    r = client.post("/crypto/rotate_key", headers=admin_headers)
    assert r.status_code == 409
    assert "DATABASE_ENCRYPTION_KEY" not in env_file.read_text()


class TestLoginTokens:
    """Token checks that must hold whichever JWT library signs them."""

    def _token_for(self, client):
        uid, _ = _register(client)
        return _login(client, uid)["Authorization"].split(" ", 1)[1]

    def test_valid_token_is_accepted(self, client):
        token = self._token_for(client)
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    def test_tampered_signature_is_rejected(self, client):
        token = self._token_for(client)
        head, payload, sig = token.split(".")
        forged = f"{head}.{payload}.{'A' if sig[0] != 'A' else 'B'}{sig[1:]}"
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    def test_unsigned_token_is_rejected(self, client):
        import base64
        import json
        token = self._token_for(client)
        payload = token.split(".")[1]
        header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {header}.{payload}."}).status_code == 401

    def test_expired_token_is_rejected(self, client):
        from datetime import timedelta

        from backend.auth.security import create_access_token
        uid, _ = _register(client)
        token = create_access_token({"sub": uid}, expires_delta=timedelta(seconds=-5))
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    def test_garbage_token_is_rejected(self, client):
        assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
