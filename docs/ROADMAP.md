# SentinelCore roadmap: a data-flow firewall for AI agents

Goal: an AI-agent firewall that stops data from leaking through agent tool calls
without breaking the agent's task, deployed on AWS, with detections in a SIEM, and
measured on public benchmarks (AgentDojo, MCPTox).

Each Phase 0 fix is agreed before it is built, is built test-first, and lands as its
own pull request. Item numbers (#n) refer to the December 2026 repository audit.

## Phase 0: fixes before Phase 1 (about 2 weeks)

- [x] Encryption key required and checked at startup; wrong key detected (PR #3)
- [x] #4 Dependencies locked for Python 3.11 to 3.13, `python-jose` replaced by `PyJWT`, CI (tests, ruff, pip-audit)
- [x] #1 `SECRET_KEY` required, no public default; Dockerfile stops copying `.env.example`
- [x] #2 Policy editing: admins only, through the API, audited
- [x] #5, #11, #10 Login rate limit; password and user-name rules; escape user names in `dashboard/app.js`
- [x] #6, #7 Memory TTL comes from the policy; unknown policy names are rejected
- [x] #9 Expired memories hidden and cleaned up automatically
- [x] #12 Audit log appends are safe under concurrent requests
- [x] #8 (small part) Fix the `credit_card` keyword; real fix in Phase 2
- [x] #23 Alembic migrations
- [x] #29 Deprecated APIs replaced; full `ruff` rule set enabled
- [x] #32, #33 Docs cut down to what the code does; TEE labelled as simulated
- [ ] Repository renamed to `sentinelcore` (owner, in GitHub settings), CV link updated

Moved to later phases: #3 and #18-21 (Phase 2), #15 and #16 (Phase 3), #13 (Phase 4).
Out of scope: #14 (real TEE), #17 (HTML dashboard, to be removed). #35 (RAG) is now a Phase 5 stretch.

## Phase 1: foundation and baseline (weeks 1-3)

- [x] Threat model (assets, entry points, exfiltration channels; MITRE ATLAS and STRIDE): [THREAT_MODEL.md](THREAT_MODEL.md)
- [x] Related work note: CaMeL, FIDES, AgentDojo, MCPTox: [RELATED_WORK.md](RELATED_WORK.md)
- [x] Pass-through OpenAI-compatible gateway (`OPENAI_BASE_URL`), all tool calls and results in the audit log ([chapter 9](learn/09-llms-and-agents.md#in-the-code))
- [ ] Streaming (`stream: true`) through the gateway; it is refused with 400 for now
- [x] AgentDojo runner for any OpenAI-compatible API (such as OpenRouter's free models), baseline and through SentinelCore: `bench/agentdojo_run.py` ([chapter 14](learn/14-measuring-security.md#in-the-code))
- [ ] AgentDojo baseline with no defence: attack success rate and task completion rate
- [x] Learning guide for newcomers: [learn/](learn/README.md). Each phase updates the chapters it changes.

Found while writing the learning guide:

- [x] Key rotation loses every memory if writing `.env` fails after the database commit; save the new key before the data depends on it ([chapter 6](learn/06-encryption-and-keys.md#what-went-wrong-and-the-fix))
- [x] The `alembic` command fails with `No module named 'backend'`; add `prepend_sys_path` to `alembic.ini` ([chapter 4](learn/04-databases-and-migrations.md#what-went-wrong-and-the-fix))
- [x] The `/infer` docstring and `demo.py` step titles still say processing happens inside a TEE; say what happens instead, there and everywhere else the code made the claim ([chapter 9](learn/09-llms-and-agents.md#what-went-wrong-and-the-fix))

Found while fixing key rotation:

- [x] Rewriting `.env` (key rotation, `generate_key.py`) resets its permissions to the default, usually readable by every user on the host; keep the file's mode ([chapter 6](learn/06-encryption-and-keys.md#what-went-wrong-and-the-fix))

Requested by the owner:

- [x] Find and mask Indian identity and bank numbers: Aadhaar (with its Verhoeff check digit), PAN, passport, bank account, IFSC ([chapter 7](learn/07-policies-and-pii.md#in-the-code))
- [x] Mask PII in the prompt and in replayed memories before the model call, so it never reaches the provider ([chapter 7](learn/07-policies-and-pii.md#in-the-code))

Found in the code review of 23 December 2026:

- [x] `docker-compose.yml` published PostgreSQL (password `password`) and pgAdmin (`admin`/`admin`) to every network; the password now comes from `POSTGRES_PASSWORD`, compose refuses to start without it, and only the API is published
- [x] Key rotation can strand a memory stored while it runs, encrypted with the old key; rotation now holds a lock every memory read and write waits for, and a process with a stale key loads the current one ([chapter 6](learn/06-encryption-and-keys.md#what-went-wrong-and-the-fix))
- [x] `/audit/verify_chain` checks only the oldest 100 entries by default; it now checks the whole log ([chapter 8](learn/08-audit-logs.md#what-went-wrong-and-the-fix))
- [x] Policy rules load from a path relative to the start-up folder, and a missing file silently falls back to one built-in policy; the path is now read from the repository and a missing file stops start-up ([chapter 7](learn/07-policies-and-pii.md#what-went-wrong-and-the-fix))
- [ ] The SQLite default `sqlite:///./sentinelcore.db` is also relative to the start-up folder: started elsewhere, the server finds its keys but creates a new, empty database

## Phase 2: data-flow labels and egress policy (weeks 4-6)

- [x] Label content by source (user, trusted tool, untrusted tool result) and sensitivity: `backend/flow/labels.py`, recorded in the gateway's audit entries ([chapter 11](learn/11-the-data-flow-firewall.md#in-the-code))
- [x] YAML egress policy over tool-call sinks, enforced in the gateway: allow, block, ask, with the model asked to carry on after a refusal ([chapter 11](learn/11-the-data-flow-firewall.md#in-the-code))
- [x] The answer sink: strip query strings from URLs in answers that read untrusted content ([chapter 11](learn/11-the-data-flow-firewall.md#in-the-code))
- [x] Redact input before it reaches the model (#3): done by prompt masking in Phase 1
- [ ] Compare no defence, block-everything and data-flow control on AgentDojo
- [x] A cost gate in CI: every paid benchmark run is declared, priced from a dated source and inside an approved budget per phase ([cost.md](cost.md))
- [x] An agent-team skill: a lead, workers in their own worktrees, and an independent reviewer, checker (with Playwright MCP) and monitor sharing one board ([agent-team.md](agent-team.md))
- [x] A blameless [lessons-learned page](LESSONS.md) and a [runbook for the paid benchmark](runbooks/benchmark.md), built and cross-checked by the first agent-team run
- [x] A `debate` skill that decides the next small step each day against [GOAL.md](GOAL.md): researcher, advocate, critic, moderator and judge, with a [decision record](decisions/README.md) per run
- [x] An `explain` skill that writes each merged change up for interviews in [explained/](explained/README.md), checked against the code; the three skills form the [daily cycle](daily-cycle.md)

Found by comparing with a 2027 AI security engineering learning path:

- [x] Map threats T1-T10 to the OWASP GenAI LLM Top 10 2026 (first done against the 2025 list, which 2026 renumbered) in [THREAT_MODEL.md](THREAT_MODEL.md), next to ATLAS and STRIDE, with a coverage table of all ten entries
- [ ] Pin a hash of each tool definition and flag changed or new tools (threat T3, tool poisoning in MCP servers), as [chapter 10](learn/10-attacking-ai-agents.md#what-went-wrong-and-the-fix) promised for this phase
- [ ] Replay recorded attacks through the gateway in CI, so a policy change that reopens one fails the build without calling a model

## Phase 3: AWS deployment (weeks 7-8)

- [ ] Terraform: ECS Fargate, RDS in private subnets, TLS, CloudWatch, budget alarms, one-command teardown
- [ ] KMS envelope encryption with per-user data keys (crypto-shredding for "forget me", #15)
- [ ] Secrets Manager for `SECRET_KEY`; least-privilege IAM; tfsec or checkov in CI (#16)

## Phase 4: detection engineering (weeks 9-10)

- [ ] Structured security events to Splunk or Wazuh
- [ ] Sigma detections mapped to MITRE ATLAS, with replayed-attack tests
- [ ] Audit-chain head anchored in S3 Object Lock (#13)

## Phase 5: evaluation and publication (weeks 11-12)

- [ ] Full AgentDojo and MCPTox runs, latency and cost overhead, limitations
- [ ] Jailbreak and prompt-injection scanning of the gateway (garak or promptfoo), next to AgentDojo and MCPTox
- [ ] Stretch, if time: real retrieval (embeddings and a vector store instead of the 5 newest memories), with a poisoned-document test (OWASP LLM09:2026 Vector and Embedding Weaknesses)
- [ ] Write-up, README, 3-minute demo video, CV and LinkedIn update

## Decisions made

- **Language: Python.** The gateway grows out of the existing SentinelCore code, AgentDojo and MCPTox are Python, and one language keeps the 12 weeks realistic. Go is revisited only if Phase 5 shows the gateway's latency is a real problem.
- **Benchmark model: `openai/gpt-oss-120b` on OpenRouter, pinned to the Crusoe provider** (revised December 2026). An open-weight model can be rerun by anyone, on any host, after a hosted model is retired; pinning the provider (`--provider crusoe`, no fallbacks) keeps reruns on the same host. It costs about $0.05 per million input tokens and $0.25 per million output tokens, so a full suite through all four arms costs a few dollars, and Crusoe meets the account's zero-data-retention setting. Development runs use the same model on Groq's free plan. The original plan, a dated OpenAI "mini" model that AgentDojo supports, would have made our numbers directly comparable with AgentDojo's published ones; a small run on `gpt-4o-mini-2024-07-18` can still give that comparison later.
- **Spending cap:** set in [cost/budget.json](cost/budget.json) per phase and capped by `hard_max` ($10), checked in CI by the cost gate ([cost.md](cost.md)). The provider key's credit limit is set no higher than the current phase's approved amount, so the cap is enforced at the provider, not just tracked. Runs start on a fixed subset of AgentDojo tasks; the full suite runs only once the subset gives stable numbers.
