# Tests

```bash
python -m pytest          # everything (about a minute)
python -m pytest tests/test_security.py -k Cleanup   # a subset
```

`conftest.py` gives every run a fresh SQLite database, its own `.env` with new keys,
and a copy of `rules.json`, so tests never touch your real data or policy file.
Most tests go through the HTTP API with FastAPI's `TestClient`; startup and restart
behaviour (missing or wrong keys) runs the app in real subprocesses.

| File | Covers |
|---|---|
| `test_core.py` | Encryption, policy engine, PII detector, attestation units |
| `test_api.py` | Endpoints end to end |
| `test_security.py` | Regression tests for the first security review |
| `test_encryption_key.py`, `test_secret_key.py` | Keys required, checked, kept across restarts |
| `test_policy_admin.py`, `test_policy_ttl.py`, `test_keyword_match.py` | Policy editing, TTL, unknown policies, keywords |
| `test_auth_hardening.py` | Password and user ID rules, lockout, rate limit |
| `test_expired_memories.py` | Expired data unreadable and cleaned up |
| `test_audit_concurrency.py` | Audit chain stays linear under concurrent writes |
| `test_migrations.py` | Alembic migrations and model drift |
| `test_tee_labelling.py` | Simulated TEE reported as simulated |
| `test_llm_service.py` | OpenAI client against a fake server |
