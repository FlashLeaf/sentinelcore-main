# Architecture

What the code does today. The plan for where it goes next is in [ROADMAP.md](ROADMAP.md).

## Request path: `POST /infer`

```
client ──JWT──▶ auth ──▶ policy check ──▶ context from memory ──▶ LLM ──▶ output redaction
                          (keywords)       (decrypt, live only)            (per policy)
                                                                                │
                      audit log (hash-chained, PII redacted) ◀── store turn ◀───┘
                                                                 (encrypted, TTL from policy)
```

1. `auth/security.py`: the bearer token is checked (PyJWT, HS256, `SECRET_KEY`).
2. `policy/engine.py`: the named policy must exist (else 400) and the prompt must not
   contain a blocked keyword. A blocked prompt is audited and refused.
3. `llm/rag.py`: the user's live memories are decrypted and added as context.
4. `llm/service.py`: OpenAI-compatible client, or a mock model when no API key is set.
   **The prompt is sent as written**; input PII is detected but not yet removed.
5. `filter/pii_detector.py`: PII in the answer is replaced according to the policy.
6. `memory/store.py`: the exchange is stored encrypted, with the policy's TTL.
7. `audit_chain.py`: one audit entry, with PII masked, linked to the previous entry.

## Modules

| Path | Responsibility |
|---|---|
| `backend/main.py` | App, startup (migrations, key check, expired-memory cleanup), routers |
| `backend/config.py` | Settings from `.env`; refuses to start without valid keys |
| `backend/api/` | HTTP endpoints: auth, infer, memory, policy, audit, crypto |
| `backend/auth/` | Password hashing, tokens, sign-up rules, lockout, admin creation |
| `backend/policy/` | Policy rules (`rules.json`), validation, enforcement |
| `backend/filter/` | PII detection and redaction |
| `backend/memory/` | AES-256-GCM encryption, key check, encrypted store, TTL cleanup |
| `backend/audit_chain.py` | The only place audit entries are written and verified |
| `backend/migrations/` | Alembic migrations, applied at startup |
| `backend/tee/` | **Simulated** attestation; no hardware isolation |
| `dashboard/streamlit_app.py` | Admin dashboard over the API |

## Security properties and their limits

| Property | How | Limit |
|---|---|---|
| Stored context is confidential | AES-256-GCM, key outside the database, checked at startup | The key sits in `.env` on the same host (KMS in Phase 3) |
| Retention is enforced | TTL set by the policy; expired rows deleted on read and every 10 min | Backups are out of scope |
| Audit log is tamper-evident | SHA-256 chain, unique `prev_hash`, `verify_chain` | Deleting the newest entries is not detected (Phase 4: external anchor) |
| Only admins change policy | `PUT /policies` admin-only, validated, audited | — |
| Login resists guessing | 20/min per client, lock after 5 failures, constant-time unknown users | Lockout is per process |
| Code runs in a TEE | Not provided: simulated mode reports `is_tee: false` | Out of scope (#14) |
