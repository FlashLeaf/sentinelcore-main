"""Regression tests for security bugs found in review, exercised through the HTTP API."""
import errno
import os
import stat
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
        assert "PENDING" not in text

    @pytest.mark.skipif(os.name == "nt", reason="Windows has no Unix permission bits")
    @pytest.mark.parametrize("mode", [0o600, 0o640], ids=oct)
    def test_env_file_keeps_its_permissions(self, client, admin_headers, env_file, permissive_umask, mode):
        env_file.chmod(mode)
        assert client.post("/crypto/rotate_key", headers=admin_headers).status_code == 200
        assert stat.S_IMODE(env_file.stat().st_mode) == mode

    def test_a_leftover_temporary_file_does_not_block_rotation(self, client, admin_headers, env_file):
        (env_file.parent / ".env.tmp").write_text("left behind by a crash\n")
        assert client.post("/crypto/rotate_key", headers=admin_headers).status_code == 200
        assert os.listdir(env_file.parent) == [".env"]

    def test_a_failed_env_write_changes_nothing(self, client, admin_headers, env_file, monkeypatch):
        from backend.config import settings
        uid, h = _user_with_memory(client, "kept on a full disk")
        key_before = settings.database_encryption_key

        with monkeypatch.context() as m:
            m.setattr(os, "replace", _disk_full)
            r = _client_reporting_errors().post("/crypto/rotate_key", headers=admin_headers)

        assert r.status_code == 500
        assert _database_opens_with(key_before)
        assert settings.database_encryption_key == key_before
        assert env_file.read_text() == "SECRET_KEY=keep-me\n"
        assert os.listdir(env_file.parent) == [".env"]   # no temporary copy of the keys left
        assert "nothing was changed" in r.json()["detail"]
        assert _memories(client, uid, h) == ["kept on a full disk"]

    def test_a_failed_env_write_after_the_commit_keeps_the_data_readable(
            self, client, admin_headers, env_file, monkeypatch):
        from sqlalchemy.orm import Session

        from backend.config import settings
        uid, h = _user_with_memory(client, "kept after the commit")

        # The disk fills up the moment the database commit is done.
        committed = []
        real_commit, real_replace = Session.commit, os.replace

        def commit(session):
            real_commit(session)
            committed.append(True)

        def replace(src, dst):
            if committed:
                _disk_full()
            real_replace(src, dst)

        with monkeypatch.context() as m:
            m.setattr(Session, "commit", commit)
            m.setattr(os, "replace", replace)
            r = _client_reporting_errors().post("/crypto/rotate_key", headers=admin_headers)

        assert r.status_code == 200
        assert "warning" in r.json()
        # The running server reads the data, and the key it needs is saved in .env.
        assert _memories(client, uid, h) == ["kept after the commit"]
        assert _database_opens_with(settings.database_encryption_key)
        assert settings.database_encryption_key in env_file.read_text()

    def test_a_failed_commit_changes_nothing(self, client, admin_headers, env_file, monkeypatch):
        from sqlalchemy.orm import Session

        from backend.config import settings
        uid, h = _user_with_memory(client, "kept when the commit fails")
        key_before = settings.database_encryption_key

        def commit(session):
            raise RuntimeError("database is locked")

        with monkeypatch.context() as m:
            m.setattr(Session, "commit", commit)
            r = _client_reporting_errors().post("/crypto/rotate_key", headers=admin_headers)

        assert r.status_code == 500
        assert "nothing was changed" in r.json()["detail"]
        assert _database_opens_with(key_before)
        assert settings.database_encryption_key == key_before
        assert "PENDING" not in env_file.read_text()
        assert _memories(client, uid, h) == ["kept when the commit fails"]

    def test_a_commit_that_saves_but_reports_an_error_keeps_the_data_readable(
            self, client, admin_headers, env_file, monkeypatch):
        # A network database can commit and then lose the connection before it
        # confirms, so the commit raises although the data was saved.
        from sqlalchemy.orm import Session

        from backend.config import settings
        uid, h = _user_with_memory(client, "kept when the commit is unconfirmed")
        key_before = settings.database_encryption_key
        real_commit = Session.commit

        def commit(session):
            real_commit(session)
            raise RuntimeError("connection lost")

        with monkeypatch.context() as m:
            m.setattr(Session, "commit", commit)
            r = _client_reporting_errors().post("/crypto/rotate_key", headers=admin_headers)

        assert r.status_code == 200
        assert settings.database_encryption_key != key_before
        assert _database_opens_with(settings.database_encryption_key)
        text = env_file.read_text()
        assert f"DATABASE_ENCRYPTION_KEY={settings.database_encryption_key}" in text
        assert "PENDING" not in text
        assert _memories(client, uid, h) == ["kept when the commit is unconfirmed"]


def _user_with_memory(client, content):
    uid, _ = _register(client)
    h = _login(client, uid)
    client.post("/store_memory", json={"content": content}, headers=h)
    return uid, h


def _memories(client, uid, headers):
    return [m["content"] for m in client.get(f"/get_memories/{uid}", headers=headers).json()["memories"]]


def _disk_full(*args, **kwargs):
    raise OSError(errno.ENOSPC, "No space left on device")


def _client_reporting_errors():
    """A client that turns an unhandled server error into a 500 response."""
    from fastapi.testclient import TestClient

    from backend.main import app
    return TestClient(app, raise_server_exceptions=False)


def _database_opens_with(key):
    from backend.database import SessionLocal
    from backend.memory.crypto import MemoryCrypto
    from backend.memory.key_check import KeyMismatchError, verify_key_matches_database
    db = SessionLocal()
    try:
        verify_key_matches_database(db, MemoryCrypto(key))
        return True
    except KeyMismatchError:
        return False
    finally:
        db.close()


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

    def test_a_limit_below_one_is_refused(self, client, admin_headers):
        for path in ("/audit/verify_chain", "/audit_logs"):
            assert client.get(path, params={"limit": -1}, headers=admin_headers).status_code == 422

    def test_tampering_after_the_first_100_entries_is_caught(self, client, admin_headers):
        """The endpoint must check the whole chain by default, not the oldest 100."""
        from backend.audit_chain import append_audit_log
        from backend.database import SessionLocal
        from backend.models import AuditLog
        db = SessionLocal()
        try:
            for i in range(105):
                append_audit_log(db, user_id="filler", request_type="filler", details=str(i))
            assert db.query(AuditLog).count() > 100
            newest = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
            original = newest.details
            newest.details = "forged"
            db.commit()
            try:
                r = client.get("/audit/verify_chain", headers=admin_headers).json()
                assert r["chain_valid"] is False
                assert r["broken_at_log_id"] == newest.id
            finally:
                newest.details = original
                db.commit()
        finally:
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
        # The prompt is masked before the model sees it, so the mock echoes placeholders.
        assert {d["type"] for d in body["prompt_redactions"]} >= {"email", "phone"}
        assert {d["type"] for d in body["input_pii_detected"]} >= {"email", "phone"}
        for field in ("redactions", "prompt_redactions", "input_pii_detected", "response"):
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
