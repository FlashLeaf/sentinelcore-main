"""Without real hardware the TEE is simulated, and the API must say so: it must
not report a verified trusted execution environment that does not exist."""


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
