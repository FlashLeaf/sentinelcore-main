# SentinelCore

A FastAPI gateway in front of an LLM that keeps a user's stored context encrypted,
applies per-policy retention and PII rules, and writes every decision to a
tamper-evident audit log.

It is the starting point for a **data-flow firewall for AI agents**: see
[docs/ROADMAP.md](docs/ROADMAP.md) for the plan and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
for how the code fits together. What it defends against, and what it does not yet,
is in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md), and how it compares with
CaMeL, FIDES, AgentDojo and MCPTox in [docs/RELATED_WORK.md](docs/RELATED_WORK.md).

## What it does today

- **Encrypted memory.** Stored context is encrypted with AES-256-GCM. The key is
  required at startup and checked against the database, so a wrong key stops the
  server instead of hiding data. Key rotation re-encrypts everything.
- **Policies.** Named policies (`default`, `strict`, `open`) set how long memories are
  kept, which PII types are redacted, and which keywords are blocked. Admins edit them
  through the API; every change is validated and audited. Unknown policy names are refused.
- **PII redaction.** Regex detection of emails, phones, SSNs, card numbers and IP
  addresses (person names too if spaCy is installed), applied to model output and to
  what is stored in the audit log.
- **Retention.** Memories past their policy's TTL are never returned and are deleted
  at startup and every 10 minutes.
- **Hash-chained audit log.** Each entry's hash covers the previous one, so editing or
  removing an entry is detected by `GET /audit/verify_chain`. Safe under concurrent writes.
- **Accounts.** JWT login with bcrypt, login rate limit and account lockout, roles
  (`user`, `admin`); admins are only created on the server.

## Limitations, stated plainly

- **The TEE is simulated.** There is no hardware isolation. `GET /attestation` returns
  `is_tee: false` and no verified claims in simulated mode; the Azure mode is a stub.
- **Prompts reach the model unredacted.** Input PII is detected and logged, but only
  the output is redacted. Fixing this is Phase 2 (#3).
- **Keyword blocking is easy to bypass** (synonyms, encodings). Phase 2 replaces it with
  data-flow labels and egress policy.
- **"Forget me" deletes memories but not the user's audit entries.** Phase 3 (#15).
- **The lockout counter is in memory**, so it is per process.

New to this? [docs/learn/](docs/learn/README.md) is a step-by-step guide to every
idea the project uses, from HTTP to attacks on AI agents, with exercises to build
your own version.

## Getting started

Python 3.11 to 3.13.

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/FlashLeaf/sentinelcore-main.git
   cd sentinelcore-main
   ```

2. **Install dependencies** (Python 3.11 to 3.13):
   ```bash
   pip install -r requirements.txt              # server
   pip install -r requirements-dashboard.txt    # optional: Streamlit dashboard
   pip install -r requirements-dev.txt          # optional: tests and linters
   ```
   Person-name detection needs spaCy and its English model, which are optional:
   `pip install spacy && python -m spacy download en_core_web_lg`. Without them,
   PII detection covers emails, phone numbers, SSNs, card numbers and IP addresses only.

   The `.txt` files are generated locks. To change a dependency, edit the matching
   `.in` file and regenerate:
   `uv pip compile requirements.in --universal --python-version 3.11 -o requirements.txt`

3. **Configure Environment:**
   Create `.env` and its two keys (on Windows, `start.bat` does both):
   ```bash
   cp .env.example .env
   python generate_key.py   # saves DATABASE_ENCRYPTION_KEY and SECRET_KEY to .env
   ```
   The server refuses to start without a valid encryption key, with a key that does not
   match the database, or without a `SECRET_KEY` of at least 32 random characters (it
   signs login tokens; there is no built-in default). **Back up `.env`**: data encrypted
   with its key cannot be read with any other. `generate_key.py` never replaces an
   existing encryption key (use key rotation to change it), and on Linux and macOS it
   makes `.env` readable only by you.

   With Docker, the image contains no `.env`. Pass the keys at run time, together with a
   database password of your own (keep it out of `.env`: the server rejects keys it
   does not know):

   ```bash
   POSTGRES_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')" \
     docker compose --env-file .env up
   ```

   Compose refuses to start if `POSTGRES_PASSWORD`, `DATABASE_ENCRYPTION_KEY` or
   `SECRET_KEY` is missing. Only the API (port 8000) is published to other machines;
   PostgreSQL listens on `127.0.0.1:5432` for local tools such as `psql` or pgAdmin.
   Keep the same `POSTGRES_PASSWORD` for later runs: the database volume keeps the
   password it was created with.

4. **Database schema:** the server applies any pending migrations (Alembic, in
   `backend/migrations/`) at startup, so there is nothing to run by hand. A database made
   before migrations existed is upgraded in place. To change the schema, edit
   `backend/models.py`, run `alembic revision --autogenerate -m "what changed"`, and
   review and commit the new file; `tests/test_migrations.py` fails if they drift apart.

### Running the System

Start the FastAPI backend:
```bash
python -m uvicorn backend.main:app --reload
```

Start the Streamlit Dashboard (in a new terminal):
```bash
streamlit run dashboard/streamlit_app.py
```

Dashboard will be available at: `http://localhost:8501`

Run the masking demo (no OpenAI key needed). It sends a fake Aadhaar through the
OpenAI-compatible gateway and shows the masked reply and the audit entry:
```bash
python demo_gateway.py    # set DEMO_ADMIN_USER and DEMO_ADMIN_PASSWORD to see the audit entry
```

### Creating an Admin

Sign-up through the API or dashboard always creates a regular user. Create admins on the server:
```bash
python create_admin.py <user_id>
```

## Endpoints

| Method and path | Who | What |
|---|---|---|
| `POST /auth/register`, `POST /auth/token`, `GET /auth/me` | anyone / user | Sign up, log in, current user |
| `POST /infer` | user | Policy check, model call, output redaction, audit |
| `POST /v1/chat/completions` | user (token as the API key) | OpenAI-compatible gateway for agents: PII masked before forwarding, tool calls and results audited |
| `POST /store_memory`, `GET /get_memories/{user_id}` | owner or admin | Store and read encrypted memories |
| `DELETE /sanitize_user/{user_id}` | owner or admin | Delete a user's memories; returns a SHA-256 deletion receipt |
| `GET /policies` | anyone | Policy summary |
| `GET /policies/rules`, `PUT /policies` | admin | Read and replace the rules (validated, audited) |
| `GET /audit_logs`, `/audit/stats`, `/audit/verify_chain`, `/audit/export` | admin | Audit log |
| `POST /crypto/rotate_key`, `POST /memory/cleanup` | admin | Key rotation, expire memories now |
| `GET /health`, `GET /attestation` | anyone | Health, simulated attestation report |

Interactive docs: `http://localhost:8000/docs`.

## Tests

```bash
python -m pytest
ruff check .
```

163 tests, run by CI on Python 3.11 and 3.13 together with `ruff` and `pip-audit`.
Most go through the HTTP API; key handling and restarts are tested in real
subprocesses. A deprecation warning raised from `backend/` fails the run.
