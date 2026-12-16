"""API tests for SentinelCore using FastAPI TestClient (no server needed)."""
import pytest
import time
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_sentinelcore.db")
os.environ.setdefault("TEE_MODE", "simulated")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.database import init_db
    init_db()
    return TestClient(app)

@pytest.fixture(scope="module")
def admin_headers(client):
    # The API never grants admin; provision one the way an operator would.
    from backend.auth.bootstrap import create_admin
    from backend.database import SessionLocal
    uid = f"admin_{int(time.time()*1000)}"
    db = SessionLocal()
    create_admin(db, uid, "password123")
    db.close()
    r = client.post("/auth/token", data={"username": uid, "password": "password123"})
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture(scope="module")
def user_headers(client):
    uid = f"user_{int(time.time()*1000)}"
    client.post("/auth/register", json={"user_id": uid, "password": "password123"})
    r = client.post("/auth/token", data={"username": uid, "password": "password123"})
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}", "user_id": uid}


class TestHealth:
    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"
    
    def test_root_redirect(self, client):
        r = client.get("/", follow_redirects=False)
        assert r.status_code in [307, 302]


class TestAttestation:
    def test_attestation_endpoint(self, client):
        r = client.get("/attestation")
        assert r.status_code == 200
        data = r.json()
        assert data["is_tee"] is True
        assert data["mode"] == "simulated"
    
    def test_policies_endpoint(self, client):
        r = client.get("/policies")
        assert r.status_code == 200
        assert "default" in r.json()["available_policies"]


class TestInfer:
    def test_simple_infer(self, client, user_headers):
        r = client.post("/infer", json={"prompt": "Hello"}, headers=user_headers)
        assert r.status_code == 200
        d = r.json()
        assert "response" in d and "redactions" in d and "memory_count" in d
    
    def test_infer_with_pii(self, client, user_headers):
        r = client.post("/infer", json={"prompt": "Email: a@b.com SSN: 123-45-6789"}, headers=user_headers)
        assert r.status_code == 200
        d = r.json()
        assert len(d["input_pii_detected"]) >= 2
    
    def test_policy_violation(self, client, user_headers):
        r = client.post("/infer", json={"prompt": "my password"}, headers=user_headers)
        assert r.status_code == 403
    
    def test_strict_policy(self, client, user_headers):
        r = client.post("/infer", json={"prompt": "my bank account", "policy_tag": "strict"}, headers=user_headers)
        assert r.status_code == 403
    
    def test_memory_grows(self, client, user_headers):
        client.post("/infer", json={"prompt": "msg1"}, headers=user_headers)
        r2 = client.post("/infer", json={"prompt": "msg2"}, headers=user_headers)
        assert r2.json()["memory_count"] >= 2
    
    def test_history(self, client, user_headers):
        uid = user_headers["user_id"]
        client.post("/infer", json={"prompt": "test"}, headers=user_headers)
        r = client.get(f"/chat/history/{uid}", headers=user_headers)
        assert r.status_code == 200 and r.json()["memory_count"] >= 1


class TestMemory:
    def test_store_memory(self, client, user_headers):
        r = client.post("/store_memory", json={"content": "doc content", "data_type": "document", "ttl_hours": 12}, headers=user_headers)
        assert r.status_code == 200 and r.json()["status"] == "stored"
    
    def test_get_memories(self, client, user_headers):
        uid = user_headers["user_id"]
        client.post("/store_memory", json={"content": "data"}, headers=user_headers)
        r = client.get(f"/get_memories/{uid}", headers=user_headers)
        assert r.status_code == 200 and r.json()["total_memories"] >= 1
    
    def test_sanitize_user(self, client, user_headers):
        uid = user_headers["user_id"]
        for i in range(3):
            client.post("/store_memory", json={"content": f"d{i}"}, headers=user_headers)
        r = client.delete(f"/sanitize_user/{uid}", headers=user_headers)
        assert r.status_code == 200
        d = r.json()
        assert d["deleted_count"] >= 3
        assert "deletion_proof" in d
        assert len(d["deletion_proof"]["proof_hash"]) == 64
        # Verify data gone
        r2 = client.get(f"/get_memories/{uid}", headers=user_headers)
        assert r2.json()["total_memories"] == 0
    
    def test_cleanup(self, client, admin_headers):
        r = client.post("/memory/cleanup", headers=admin_headers)
        assert r.status_code == 200


class TestAudit:
    def test_audit_logs(self, client, admin_headers):
        r = client.get("/audit_logs?limit=10", headers=admin_headers)
        assert r.status_code == 200 and "logs" in r.json()
    
    def test_audit_stats(self, client, admin_headers):
        r = client.get("/audit/stats", headers=admin_headers)
        assert r.status_code == 200
        assert "total_requests" in r.json()
    
    def test_verify_chain(self, client, admin_headers):
        r = client.get("/audit/verify_chain", headers=admin_headers)
        assert r.status_code == 200
        assert "chain_valid" in r.json()


class TestE2E:
    def test_full_flow(self, client, admin_headers):
        uid = f"e2e_{int(time.time()*1000)}"
        client.post("/auth/register", json={"user_id": uid, "password": "pass-1234"})
        r_auth = client.post("/auth/token", data={"username": uid, "password": "pass-1234"})
        u_headers = {"Authorization": f"Bearer {r_auth.json()['access_token']}"}
        
        # Infer
        r1 = client.post("/infer", json={"prompt": "Hi I am Bob"}, headers=u_headers)
        assert r1.status_code == 200
        # Store extra memory
        client.post("/store_memory", json={"content": "Bob likes coffee"}, headers=u_headers)
        # Check memories
        r2 = client.get(f"/get_memories/{uid}", headers=u_headers)
        assert r2.json()["total_memories"] >= 2
        # Forget
        r3 = client.delete(f"/sanitize_user/{uid}", headers=u_headers)
        assert r3.json()["deleted_count"] >= 2
        # Verify gone
        r4 = client.get(f"/get_memories/{uid}", headers=u_headers)
        assert r4.json()["total_memories"] == 0
        # Audit logged (admin)
        r5 = client.get(f"/audit_logs?user_id={uid}", headers=admin_headers)
        assert r5.json()["count"] >= 2


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
