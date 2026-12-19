"""How long a memory is kept is set by its policy, not by the client, and a
policy name that does not exist is refused instead of quietly using 'default'."""
import uuid

import pytest


@pytest.fixture(scope="module")
def client(test_client):
    return test_client


@pytest.fixture
def headers(client):
    uid = f"ttl_{uuid.uuid4().hex[:10]}"
    client.post("/auth/register", json={"user_id": uid, "password": "pw-123456"})
    r = client.post("/auth/token", data={"username": uid, "password": "pw-123456"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _store(client, headers, **body):
    return client.post("/store_memory", json={"content": "note", **body}, headers=headers)


class TestTtlComesFromThePolicy:
    def test_default_ttl_is_the_policys(self, client, headers):
        r = _store(client, headers, policy_tag="strict")
        assert r.status_code == 200
        assert r.json()["ttl_hours"] == 1          # strict keeps data for 1 hour

    def test_client_cannot_keep_data_longer_than_the_policy_allows(self, client, headers):
        r = _store(client, headers, policy_tag="strict", ttl_hours=8760)
        assert r.status_code == 400
        assert "1" in r.json()["detail"]

    def test_client_may_ask_for_a_shorter_ttl(self, client, headers):
        r = _store(client, headers, policy_tag="default", ttl_hours=2)
        assert r.status_code == 200
        assert r.json()["ttl_hours"] == 2

    @pytest.mark.parametrize("ttl", [0, -5])
    def test_ttl_must_be_positive(self, client, headers, ttl):
        assert _store(client, headers, ttl_hours=ttl).status_code == 422

    def test_stored_ttl_matches_the_policy(self, client, headers):
        from backend.database import SessionLocal
        from backend.models import Memory
        memory_id = _store(client, headers, policy_tag="strict", ttl_hours=None).json()["memory_id"]
        db = SessionLocal()
        try:
            assert db.get(Memory, memory_id).ttl_hours == 1
        finally:
            db.close()


class TestUnknownPolicyIsRejected:
    def test_store_memory(self, client, headers):
        r = _store(client, headers, policy_tag="no-such-policy")
        assert r.status_code == 400
        assert "no-such-policy" in r.json()["detail"]

    def test_infer(self, client, headers):
        r = client.post("/infer", json={"prompt": "hello", "policy_tag": "Strict"}, headers=headers)
        assert r.status_code == 400
