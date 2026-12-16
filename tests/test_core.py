"""Unit tests for SentinelCore core components."""
import os
import sys

import pytest
from cryptography.exceptions import InvalidTag

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.filter.pii_detector import PIIDetector
from backend.memory.crypto import MemoryCrypto
from backend.policy.engine import PolicyEngine


class TestMemoryCrypto:
    def test_key_generation(self):
        key = MemoryCrypto.generate_key()
        assert key and isinstance(key, str)

    def test_encryption_decryption(self):
        crypto = MemoryCrypto(MemoryCrypto.generate_key())
        encrypted, _ = crypto.encrypt("secret")
        assert crypto.decrypt(encrypted) == "secret"

    def test_different_keys_fail(self):
        c1 = MemoryCrypto(MemoryCrypto.generate_key())
        c2 = MemoryCrypto(MemoryCrypto.generate_key())
        encrypted, _ = c1.encrypt("data")
        with pytest.raises(InvalidTag):
            c2.decrypt(encrypted)

    def test_empty_string(self):
        crypto = MemoryCrypto(MemoryCrypto.generate_key())
        encrypted, _ = crypto.encrypt("")
        assert crypto.decrypt(encrypted) == ""

    def test_unicode_text(self):
        crypto = MemoryCrypto(MemoryCrypto.generate_key())
        encrypted, _ = crypto.encrypt("Hello 世界 🌍")
        assert crypto.decrypt(encrypted) == "Hello 世界 🌍"

    def test_long_text(self):
        crypto = MemoryCrypto(MemoryCrypto.generate_key())
        text = "A" * 10000
        encrypted, _ = crypto.encrypt(text)
        assert crypto.decrypt(encrypted) == text

    def test_invalid_key_length(self):
        import base64
        with pytest.raises(ValueError):
            MemoryCrypto(base64.b64encode(b"short").decode())


class TestPolicyEngine:
    @pytest.fixture
    def engine(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "policy", "rules.json")
        return PolicyEngine(path)

    @pytest.fixture
    def default_engine(self):
        return PolicyEngine()

    def test_load_rules(self, engine):
        assert "policies" in engine.rules

    def test_available_policies(self, engine):
        p = engine.get_available_policies()
        assert "default" in p and "strict" in p and "open" in p

    def test_allowed_prompt(self, engine):
        ok, _ = engine.is_allowed("What is the weather?")
        assert ok is True

    def test_blocked_keyword(self, engine):
        ok, reason = engine.is_allowed("What is my password?")
        assert ok is False and "password" in reason.lower()

    def test_case_insensitive(self, engine):
        ok, _ = engine.is_allowed("Tell me my PASSWORD")
        assert ok is False

    def test_strict_blocks_more(self, engine):
        ok_default, _ = engine.is_allowed("my bank account", "default")
        ok_strict, _ = engine.is_allowed("my bank account", "strict")
        assert ok_default is True and ok_strict is False

    def test_per_policy_ttl(self, engine):
        assert engine.get_ttl("default") == 24
        assert engine.get_ttl("strict") == 1
        assert engine.get_ttl("open") == 168

    def test_per_policy_redaction(self, engine):
        assert engine.get_redaction_rules("default").get("email") is True
        assert engine.get_redaction_rules("open").get("email") is False

    def test_default_engine(self, default_engine):
        ok, _ = default_engine.is_allowed("Hello")
        assert ok is True

    def test_policy_summary(self, engine):
        s = engine.get_policy_summary("strict")
        assert s["policy_tag"] == "strict" and s["ttl_hours"] == 1


class TestPIIDetector:
    @pytest.fixture
    def d(self):
        return PIIDetector(use_ner=False)

    def test_email_detect(self, d):
        assert any(x["type"] == "email" for x in d.detect_pii("john@example.com"))

    def test_email_redact(self, d):
        r = d.redact_pii("Email: alice@co.com")
        assert "alice@co.com" not in r.redacted_text and r.redactions

    def test_ssn_detect(self, d):
        assert any(x["type"] == "ssn" for x in d.detect_pii("SSN 123-45-6789"))

    def test_ssn_redact(self, d):
        r = d.redact_pii("SSN: 987-65-4321")
        assert "987-65-4321" not in r.redacted_text

    def test_phone_detect(self, d):
        assert any(x["type"] == "phone" for x in d.detect_pii("Call 555-123-4567"))

    def test_credit_card(self, d):
        assert any(x["type"] == "credit_card" for x in d.detect_pii("4532-1234-5678-9010"))

    def test_multiple_types(self, d):
        types = [x["type"] for x in d.detect_pii("john@t.com SSN:111-22-3333 555-000-1234")]
        assert "email" in types and "ssn" in types and "phone" in types

    def test_no_pii(self, d):
        assert len(d.detect_pii("clean message")) == 0

    def test_scan_input(self, d):
        assert any(p["type"] == "email" for p in d.scan_input("test@example.com"))

    def test_default_rules(self, d):
        r = d.redact_pii("a@b.com SSN:111-22-3333")
        assert "a@b.com" not in r.redacted_text and "111-22-3333" not in r.redacted_text

    def test_selective_rules(self, d):
        r = d.redact_pii("a@b.com SSN:111-22-3333", {"email": False, "ssn": True})
        assert "a@b.com" in r.redacted_text and "111-22-3333" not in r.redacted_text


class TestIntegration:
    def test_encrypt_then_redact(self):
        crypto = MemoryCrypto(MemoryCrypto.generate_key())
        encrypted, _ = crypto.encrypt("Email: s@e.com, SSN: 123-45-6789")
        result = PIIDetector(use_ner=False).redact_pii(crypto.decrypt(encrypted))
        assert "s@e.com" not in result.redacted_text and "123-45-6789" not in result.redacted_text

    def test_policy_then_redact(self):
        engine = PolicyEngine()
        ok, _ = engine.is_allowed("My email is u@t.com")
        if ok:
            r = PIIDetector(use_ner=False).redact_pii("My email is u@t.com")
            assert "u@t.com" not in r.redacted_text

    def test_strict_redacts_ip(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "policy", "rules.json")
        engine = PolicyEngine(path)
        rules = engine.get_redaction_rules("strict")
        r = PIIDetector(use_ner=False).redact_pii("Server 192.168.1.1", rules)
        assert "192.168.1.1" not in r.redacted_text


class TestTEE:
    def test_attestation_simulated(self):
        from backend.tee.attestation import TEEAttestationService
        report = TEEAttestationService("simulated").verify_attestation()
        assert not report.is_tee and report.mode == "simulated" and report.token.startswith("sim_")

    def test_deletion_proof(self):
        from backend.tee.attestation import TEEAttestationService
        from backend.tee.enclave import EnclaveContext
        enclave = EnclaveContext(TEEAttestationService("simulated"))
        proof = enclave.create_deletion_proof("u1", [1, 2, 3])
        assert proof.user_id == "u1" and len(proof.proof_hash) == 64

    def test_enclave_verify(self):
        from backend.tee.attestation import TEEAttestationService
        from backend.tee.enclave import EnclaveContext
        enclave = EnclaveContext(TEEAttestationService("simulated"))
        assert enclave.verify_and_enter() is False   # simulated: nothing to verify

    def test_status_summary(self):
        from backend.tee.attestation import TEEAttestationService
        s = TEEAttestationService("simulated").get_status_summary()
        assert not s["tee_active"] and s["mode"] == "simulated"
        assert s["all_claims_verified"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
