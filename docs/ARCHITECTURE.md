# Architecture

What the code does today. The plan for where it goes next is in [ROADMAP.md](ROADMAP.md).

## Request path: `POST /infer`

```
client ──JWT──▶ auth ──▶ policy check ──▶ memory context ──▶ mask prompt ──▶ LLM ──▶ mask answer
                          (keywords)       (decrypt, live)    and context                 (per policy)
                                                                                              │
                   audit log (hash-chained, PII masked) ◀── store turn (encrypted, policy TTL) ◀─┘
```

1. `auth/security.py`: the bearer token is checked (PyJWT, HS256, `SECRET_KEY`).
2. `policy/engine.py`: the named policy must exist (else 400) and the prompt must not
   contain a blocked keyword. A blocked prompt is audited and refused.
3. `llm/rag.py`: the user's live memories are decrypted and added as context.
4. `filter/pii_detector.py`: PII in the prompt and in that context is replaced with
   placeholders such as `[AADHAAR]`, by the policy's rules, before the model sees it.
   Values the patterns miss still get through.
5. `llm/service.py`: OpenAI-compatible client, or a mock model when no API key is set.
6. `filter/pii_detector.py`: PII in the answer is replaced according to the policy.
7. `memory/store.py`: the exchange is stored encrypted, with the policy's TTL. The
   prompt is stored as typed and masked again each time it is replayed.
8. `audit_chain.py`: one audit entry, with PII masked, linked to the previous entry.

## Request path: `POST /v1/chat/completions` (the gateway)

1. The token is checked as above; the policy comes from the `X-SentinelCore-Policy`
   header (default `default`). A user message with a blocked keyword gets a 403.
2. `flow/labels.py` labels each message: system and user messages trusted, tool
   results untrusted unless the egress policy lists the tool as trusted.
3. PII in every message's text is masked; the rest of the request is forwarded
   unchanged to `UPSTREAM_BASE_URL`.
4. For each tool call in the model's reply, `flow/enforce.py` decides allow, block or
   ask, using `flow/provenance.py` to trace each key argument to its source and the
   egress policy (`EGRESS_POLICY_PATH`). `flow/answers.py` strips URL queries from an
   answer that read untrusted content.
5. With `EGRESS_MODE=enforce`, refused calls are removed and the model is asked, at
   most twice, to carry on without them. With the default `EGRESS_MODE=monitor`,
   nothing is changed. Either way the decisions go into the audit entry.

## Modules

| Path | Responsibility |
|---|---|
| `backend/main.py` | App, startup (migrations, key check, expired-memory cleanup), routers |
| `backend/config.py` | Settings from `.env`; refuses to start without valid keys |
| `backend/api/` | HTTP endpoints: auth, infer, memory, policy, audit, crypto, gateway (`/v1`) |
| `backend/auth/` | Password hashing, tokens, sign-up rules, lockout, admin creation |
| `backend/policy/` | Policy rules (`rules.json`), validation, enforcement |
| `backend/filter/` | PII detection and redaction |
| `backend/flow/` | Data-flow labels, argument provenance, the egress policy and its enforcement, the answer sink |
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
| Untrusted content cannot choose a guarded action | Gateway egress policy (labels, provenance, key arguments) | Only with `EGRESS_MODE=enforce` and a policy listing the agent's tools; `/infer` is not covered; a value that also appears in trusted text passes |
| Code runs in a TEE | Not provided: simulated mode reports `is_tee: false` | Out of scope (#14) |
