# Tests

```bash
python -m pytest          # everything (about two minutes)
python -m pytest tests/test_security.py -k Cleanup   # a subset
```

`conftest.py` gives every run a fresh SQLite database, its own `.env` with new keys,
and a copy of `rules.json`, so tests never touch your real data or policy file.
Most tests go through the HTTP API with FastAPI's `TestClient`; startup and restart
behaviour (missing or wrong keys) runs the app in real subprocesses.

Every one of the 34 test files is listed here. Values that look like personal
data (names, Aadhaar numbers, card numbers) are made up.

**Core and API**

| File | Covers |
|---|---|
| `test_core.py` | Encryption, policy engine, PII detector, attestation units |
| `test_api.py` | Endpoints end to end |
| `test_llm_service.py` | OpenAI client against a fake server |
| `test_migrations.py` | Alembic migrations and model drift |
| `test_compose.py` | `docker-compose.yml` publishes only the API beyond this machine and holds no password |

**Security regressions, keys and accounts**

| File | Covers |
|---|---|
| `test_security.py` | Regression tests for the first security review |
| `test_encryption_key.py`, `test_secret_key.py` | Keys required, checked, kept across restarts |
| `test_rotation_writers.py` | Memories written during a key rotation, or by a process still on the old key, stay readable |
| `test_auth_hardening.py` | Password and user ID rules, lockout, rate limit |
| `test_tee_labelling.py` | Simulated TEE reported as simulated |

**Policies, retention and audit**

| File | Covers |
|---|---|
| `test_policy_admin.py`, `test_policy_ttl.py`, `test_keyword_match.py` | Policy editing, TTL, unknown policies, keywords |
| `test_policy_path.py` | The rules file is found from the repository wherever the server starts; a missing file stops start-up |
| `test_expired_memories.py` | Expired data unreadable and cleaned up |
| `test_audit_concurrency.py` | Audit chain stays linear under concurrent writes |

**PII masking**

| File | Covers |
|---|---|
| `test_prompt_masking.py` | PII masked in the prompt and in replayed memories before the model sees them, per policy |
| `test_indian_ids.py` | Aadhaar (Verhoeff check digit), PAN, passport, bank account and IFSC found and masked; look-alikes left alone |

**Gateway and data-flow control (Phase 1 and 2)**

| File | Covers |
|---|---|
| `test_gateway.py` | `/v1/chat/completions`: token, forwarding, masking, policy header, tool-call audit, monitor and enforce modes, re-asking after a refusal |
| `test_gateway_demo.py` | `demo_gateway.py` runs end to end and no fake Aadhaar reaches the reply or the audit entry |
| `test_flow_labels.py` | Each message labelled by source and sensitivity; labels joined as data flows |
| `test_flow_provenance.py` | Each tool-call argument traced to the user's text, a tool result, or nowhere |
| `test_explain_skill.py` | The explain skill: both roles read-only, every explanation has the same sections in order, the checker checks claims against the code |
| `test_flow_enforce.py` | Allow, block or ask for each proposed tool call, including the pilot's attacks |
| `test_debate_skill.py` | The debate skill: every role defined, no debater can change the project, only the researcher reads the web, the judge decides against `docs/GOAL.md` |
| `test_egress_policy.py` | The egress policy file: strict validation, every AgentDojo tool classified once, key arguments are real parameters |
| `test_flow_answers.py` | URL query strings and fragments removed from answers; only hosts reported |

**Benchmark and docs**

| File | Covers |
|---|---|
| `test_bench_rules.py` | The benchmark's "no masking" rules are valid and mask nothing; the shipped policies all protect |
| `test_cost_gate.py` | The cost gate: runs priced, budgets approved and capped, unpriced models and Terraform refused, budget changes checked against the base branch |
| `test_agent_team.py` | The agent-team skill: every role defined, only workers can edit code, the board and browser output kept out of git, Playwright MCP pinned |
| `test_lessons.py` | The lessons page: every entry has its labels in order, and every file and test it cites exists |
| `test_runbooks.py` | The benchmark runbook: sections in order, key limit within the approved budget, provider pin required, packages installed before the key is set, figures match the cost gate |
| `test_threat_model.py` | Every threat maps to the OWASP GenAI LLM Top 10 2026, the tables agree, and all ten entries are accounted for |
