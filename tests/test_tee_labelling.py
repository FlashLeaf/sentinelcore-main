"""Without real hardware the TEE is simulated, and the API must say so: it must
not report a verified trusted execution environment that does not exist."""
import re
import time
from types import SimpleNamespace


def test_attestation_says_it_is_simulated(test_client):
    data = test_client.get("/attestation").json()
    assert data["mode"] == "simulated"
    assert data["is_tee"] is False
    assert "simulated" in data["platform"].lower()
    assert not any(c["verified"] for c in data["claims"])


def test_health_reports_the_tee_as_simulated(test_client):
    assert test_client.get("/health").json()["tee_mode"] == "simulated"


def test_enclave_metadata_does_not_claim_tee_execution():
    from backend.tee.enclave import execute_in_enclave

    @execute_in_enclave
    def op():
        return {}

    meta = op()["_enclave_metadata"]
    assert meta["executed_in_tee"] is False
    assert meta["simulated"] is True


def _claims_tee_processing(text):
    """True if the text says data is processed inside the TEE, or calls that
    processing confidential computing ("Confidential AI", "Confidential Inference")."""
    claim = r"\binside (the )?tee\b|\bconfidential (ai|inference|computing)\b"
    return re.search(claim, " ".join(text.split()), re.IGNORECASE) is not None


def test_api_docs_do_not_claim_tee_processing(test_client):
    """FastAPI shows the app description and each endpoint's docstring at /docs.
    With the TEE simulated, none may claim TEE processing."""
    spec = test_client.get("/openapi.json").json()
    texts = {"app description": spec["info"].get("description", "")}
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            texts[f"{method.upper()} {path}"] = operation.get("description", "")
    assert [where for where, text in texts.items() if _claims_tee_processing(text)] == []


def test_demo_says_the_tee_is_simulated(test_client, monkeypatch, capsys):
    """demo.py narrates the API for a viewer, so it must not title a step as
    confidential or inside the TEE, and must say that the TEE is simulated."""
    import demo

    titles = []
    monkeypatch.setattr(demo, "requests", test_client)
    monkeypatch.setattr(demo, "print_step", lambda title, data=None: titles.append(title))
    monkeypatch.setattr(demo, "time", SimpleNamespace(time=time.time, sleep=lambda seconds: None))
    monkeypatch.delenv("DEMO_ADMIN_USER", raising=False)

    demo.main()

    out = capsys.readouterr().out
    assert "Demonstration Complete" in out
    assert [title for title in titles if _claims_tee_processing(title)] == []
    assert "simulated" in out
