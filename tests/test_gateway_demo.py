"""demo_gateway.py runs end to end against the app with the mock model, and no
fake identity number reaches the reply or the audit entry."""
import json
import time

import pytest


@pytest.fixture
def mock_model(monkeypatch):
    from backend.config import settings
    monkeypatch.setattr(settings, "openai_api_key", None)


@pytest.fixture
def admin(db_session):
    from backend.auth.bootstrap import create_admin
    user_id, password = f"demo_admin_{time.time_ns()}", "admin-password-123"
    create_admin(db_session, user_id, password)
    return user_id, password


def test_the_demo_masks_the_fake_aadhaar_and_shows_the_audit_entry(test_client, mock_model, admin):
    import demo_gateway

    lines = []
    result = demo_gateway.run(test_client, "http://testserver", admin=admin, out=lines.append)
    output = "\n".join(lines)

    assert result["model"] == "sentinelcore-mock"
    assert "[AADHAAR]" in result["answer"] and "[PAN]" in result["answer"]
    assert result["blocked"] is True
    assert result["leaks"] == []
    assert result["chain_valid"] is True

    details = json.loads(result["audit_entry"]["details"])
    assert {"aadhaar", "pan", "email"} <= set(details["prompt_masked"])
    # The fake values appear once in the output: the "You typed" line.
    for value in demo_gateway.FAKE_VALUES:
        assert output.count(value) == 1


def test_without_an_admin_the_demo_still_runs(test_client, mock_model):
    import demo_gateway

    lines = []
    result = demo_gateway.run(test_client, "http://testserver", admin=None, out=lines.append)
    assert result["leaks"] == [] and result["audit_entry"] is None
    assert any("create_admin.py" in line for line in lines)
