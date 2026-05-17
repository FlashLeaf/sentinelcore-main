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
    def _uid(self):
        return f"test_{int(time.time()*1000)}"
    
    def test_simple_infer(self, client):
        r = client.post("/infer", json={"user_id": self._uid(), "prompt": "Hello"})
        assert r.status_code == 200
        d = r.json()
        assert "response" in d and "redactions" in d and "memory_count" in d
    
    def test_infer_with_pii(self, client):
        r = client.post("/infer", json={"user_id": self._uid(), "prompt": "Email: a@b.com SSN: 123-45-6789"})
        assert r.status_code == 200
        d = r.json()
        assert len(d["input_pii_detected"]) >= 2
    
    def test_policy_violation(self, client):
        r = client.post("/infer", json={"user_id": "t", "prompt": "my password"})
        assert r.status_code == 403
    
    def test_strict_policy(self, client):
        r = client.post("/infer", json={"user_id": self._uid(), "prompt": "my bank account", "policy_tag": "strict"})
        assert r.status_code == 403
    
    def test_memory_grows(self, client):
        uid = self._uid()
        client.post("/infer", json={"user_id": uid, "prompt": "msg1"})
        r2 = client.post("/infer", json={"user_id": uid, "prompt": "msg2"})
        assert r2.json()["memory_count"] >= 2
    
    def test_history(self, client):
        uid = self._uid()
        client.post("/infer", json={"user_id": uid, "prompt": "test"})
        r = client.get(f"/chat/history/{uid}")
        assert r.status_code == 200 and r.json()["memory_count"] >= 1


class TestMemory:
    def _uid(self):
        return f"mem_{int(time.time()*1000)}"
    
    def test_store_memory(self, client):
        r = client.post("/store_memory", json={"user_id": self._uid(), "content": "doc content", "data_type": "document", "ttl_hours": 12})
        assert r.status_code == 200 and r.json()["status"] == "stored"
    
    def test_get_memories(self, client):
        uid = self._uid()
        client.post("/store_memory", json={"user_id": uid, "content": "data"})
        r = client.get(f"/get_memories/{uid}")
        assert r.status_code == 200 and r.json()["total_memories"] >= 1
    
    def test_sanitize_user(self, client):
        uid = self._uid()
        for i in range(3):
            client.post("/store_memory", json={"user_id": uid, "content": f"d{i}"})
        r = client.delete(f"/sanitize_user/{uid}")
        assert r.status_code == 200
        d = r.json()
        assert d["deleted_count"] >= 3
        assert "deletion_proof" in d
        assert len(d["deletion_proof"]["proof_hash"]) == 64
        # Verify data gone
        r2 = client.get(f"/get_memories/{uid}")
        assert r2.json()["total_memories"] == 0
    
    def test_cleanup(self, client):
        r = client.post("/memory/cleanup")
        assert r.status_code == 200


class TestAudit:
    def test_audit_logs(self, client):
        r = client.get("/audit_logs?limit=10")
        assert r.status_code == 200 and "logs" in r.json()
    
    def test_audit_stats(self, client):
        r = client.get("/audit/stats")
        assert r.status_code == 200
        assert "total_requests" in r.json()
    
    def test_verify_chain(self, client):
        r = client.get("/audit/verify_chain")
        assert r.status_code == 200
        assert "chain_valid" in r.json()


class TestE2E:
    def test_full_flow(self, client):
        uid = f"e2e_{int(time.time()*1000)}"
        # Infer
        r1 = client.post("/infer", json={"user_id": uid, "prompt": "Hi I am Bob"})
        assert r1.status_code == 200
        # Store extra memory
        client.post("/store_memory", json={"user_id": uid, "content": "Bob likes coffee"})
        # Check memories
        r2 = client.get(f"/get_memories/{uid}")
        assert r2.json()["total_memories"] >= 2
        # Forget
        r3 = client.delete(f"/sanitize_user/{uid}")
        assert r3.json()["deleted_count"] >= 2
        # Verify gone
        r4 = client.get(f"/get_memories/{uid}")
        assert r4.json()["total_memories"] == 0
        # Audit logged
        r5 = client.get(f"/audit_logs?user_id={uid}")
        assert r5.json()["count"] >= 2


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
