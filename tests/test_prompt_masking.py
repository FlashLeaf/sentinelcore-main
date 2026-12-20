"""PII is masked before it reaches the model: in the prompt, and in the stored
memories replayed as context. Every value here is made up."""
import json
import time

import pytest

AADHAAR = "2345 6789 0124"  # made up, with a valid Verhoeff check digit
PAN = "ABCPE1234F"
EMAIL = "priya@example.com"


@pytest.fixture
def model(monkeypatch):
    """Stands in for the model and records what it was sent."""
    from backend.llm.service import llm_service

    sent = []

    def generate(prompt, context="", max_tokens=500):
        sent.append({"prompt": prompt, "context": context})
        return "ok"

    monkeypatch.setattr(llm_service, "generate", generate)
    return sent


@pytest.fixture
def headers(test_client):
    user_id = f"masking_{time.time_ns()}"
    test_client.post("/auth/register", json={"user_id": user_id, "password": "password123"})
    token = test_client.post("/auth/token", data={"username": user_id, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def infer(test_client, headers, prompt, policy="default"):
    r = test_client.post("/infer", json={"prompt": prompt, "policy_tag": policy}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_model_never_sees_pii_in_the_prompt(test_client, headers, model):
    infer(test_client, headers, f"My Aadhaar is {AADHAAR}, PAN {PAN}, mail {EMAIL}. File my taxes.")

    prompt = model[-1]["prompt"]
    for value in (AADHAAR, PAN, EMAIL):
        assert value not in prompt
    assert "[AADHAAR]" in prompt and "[PAN]" in prompt and "[EMAIL]" in prompt
    assert prompt.endswith("File my taxes.")


def test_stored_memories_are_masked_before_they_are_replayed(test_client, headers, model):
    r = test_client.post("/store_memory", json={"content": f"Aadhaar on file: {AADHAAR}"}, headers=headers)
    assert r.status_code == 200, r.text

    infer(test_client, headers, "What do you know about me?")

    context = model[-1]["context"]
    assert AADHAAR not in context
    assert "[AADHAAR]" in context


def test_an_earlier_prompt_is_not_replayed_unmasked(test_client, headers, model):
    infer(test_client, headers, f"PAN {PAN}")
    infer(test_client, headers, "And again?")
    assert PAN not in model[-1]["context"]


def test_masking_follows_the_policy(test_client, headers, model):
    # The 'open' policy leaves email alone but still masks identity numbers.
    infer(test_client, headers, f"Aadhaar {AADHAAR}, mail {EMAIL}", policy="open")
    prompt = model[-1]["prompt"]
    assert AADHAAR not in prompt
    assert EMAIL in prompt


def test_the_response_and_audit_log_say_what_was_masked(test_client, headers, model):
    data = infer(test_client, headers, f"Aadhaar {AADHAAR} and PAN {PAN}")
    assert sorted(r["type"] for r in data["prompt_redactions"]) == ["aadhaar", "pan"]

    from backend.database import SessionLocal
    from backend.models import AuditLog
    db = SessionLocal()
    try:
        entry = db.query(AuditLog).filter(AuditLog.request_type == "infer").order_by(AuditLog.id.desc()).first()
        details = json.loads(entry.details)
    finally:
        db.close()
    assert sorted(details["prompt_masked"]) == ["aadhaar", "pan"]
    assert AADHAAR not in entry.details and PAN not in entry.details


def test_pii_the_model_writes_itself_is_still_masked_in_the_answer(test_client, headers, monkeypatch):
    from backend.llm.service import llm_service
    monkeypatch.setattr(llm_service, "generate", lambda prompt, context="", max_tokens=500: f"Your Aadhaar is {AADHAAR}")

    data = infer(test_client, headers, "What is my Aadhaar?")
    assert AADHAAR not in data["response"]
    assert [r["type"] for r in data["redactions"]] == ["aadhaar"]
