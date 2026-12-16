"""Policy rules can be changed only by an admin, only through the API, and every
change is validated and written to the audit log."""
import copy
import json
import uuid

import pytest


def _uid(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _login(client, uid, password="pw-123456"):
    r = client.post("/auth/token", data={"username": uid, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def client(test_client):
    return test_client


@pytest.fixture(scope="module")
def admin(client):
    from backend.auth.bootstrap import create_admin
    from backend.database import SessionLocal
    uid = _uid("padmin")
    db = SessionLocal()
    create_admin(db, uid, "pw-123456")
    db.close()
    return uid, _login(client, uid)


@pytest.fixture(scope="module")
def user_headers(client):
    uid = _uid("puser")
    client.post("/auth/register", json={"user_id": uid, "password": "pw-123456"})
    return _login(client, uid)


@pytest.fixture
def rules(client, admin):
    """The current rules; restored after the test."""
    original = client.get("/policies/rules", headers=admin[1]).json()
    yield copy.deepcopy(original)
    client.put("/policies", json=original, headers=admin[1])


def _rules_file():
    from backend.config import settings
    with open(settings.policy_rules_path) as f:
        return json.load(f)


class TestOnlyAdminsCanChangePolicies:
    def test_anonymous_is_rejected(self, client, rules):
        assert client.put("/policies", json=rules).status_code == 401
        assert client.get("/policies/rules").status_code == 401

    def test_normal_user_is_forbidden(self, client, rules, user_headers):
        rules["policies"]["default"]["blocked_keywords"] = []
        assert client.put("/policies", json=rules, headers=user_headers).status_code == 403
        assert client.get("/policies/rules", headers=user_headers).status_code == 403
        assert _rules_file()["policies"]["default"]["blocked_keywords"] != []


class TestAdminChange:
    def test_takes_effect_without_a_restart(self, client, admin, rules):
        rules["policies"]["default"]["ttl_hours"] = 7
        r = client.put("/policies", json=rules, headers=admin[1])
        assert r.status_code == 200
        assert client.get("/policies").json()["details"]["default"]["ttl_hours"] == 7
        assert _rules_file()["policies"]["default"]["ttl_hours"] == 7

    def test_is_in_the_audit_log(self, client, admin, rules):
        rules["policies"]["default"]["blocked_keywords"].append("audit-me")
        client.put("/policies", json=rules, headers=admin[1])
        logs = client.get("/audit_logs", params={"user_id": admin[0]}, headers=admin[1]).json()
        updates = [line for line in logs["logs"] if line["request_type"] == "policy_update"]
        assert updates
        assert "audit-me" in updates[0]["details"]


@pytest.mark.parametrize("break_rules", [
    lambda r: r.pop("policies"),
    lambda r: r["policies"].pop("default"),
    lambda r: r["policies"]["default"].__setitem__("ttl_hours", 0),
    lambda r: r["policies"]["default"].__setitem__("ttl_hours", "24"),
    lambda r: r["policies"]["default"]["redaction_rules"].__setitem__("e_mail", True),
    lambda r: r["policies"]["default"]["redaction_rules"].__setitem__("email", "yes"),
    lambda r: r["policies"]["default"].__setitem__("blocked_keywords", "password"),
    lambda r: r["policies"]["default"].__setitem__("blocked_keywords", [""]),
    lambda r: r["policies"]["default"].__setitem__("ttl", 5),
], ids=["no-policies", "no-default", "zero-ttl", "string-ttl", "unknown-pii-type",
        "non-bool-rule", "keywords-not-list", "empty-keyword", "unknown-field"])
def test_invalid_rules_are_rejected_and_nothing_changes(client, admin, rules, break_rules):
    before = _rules_file()
    break_rules(rules)
    r = client.put("/policies", json=rules, headers=admin[1])
    assert r.status_code == 400
    assert _rules_file() == before
