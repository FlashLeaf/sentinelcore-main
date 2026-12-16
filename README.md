# 🛡️ SentinelCore

**Confidential AI Framework with Policy-Aware Memory**  
*Built for Trusted Execution Environments (e.g., Azure Confidential VMs, AMD SEV-SNP)*

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 📖 Overview

SentinelCore is a framework designed to solve the privacy-utility paradox in GenAI. It enables organizations to run LLM workloads on sensitive data while maintaining:

- **Confidentiality:** Data processing and inference happen inside a Trusted Execution Environment (TEE).
- **Control:** Fine-grained policies (TTL, redaction rules) bound to individual memory objects.
- **Transparency:** Complete, immutable, hash-chained audit trail of all AI decisions.
- **Compliance:** Cryptographically verifiable "Right to be Forgotten".

## ✨ Key Features

- **🔒 TEE Simulation:** Simulated AMD SEV-SNP attestation reports (ready for Azure CVM integration).
- **🛡️ Policy-Aware Memory:** Multiple named policies (`default`, `strict`, `open`) with dynamic TTLs and PII redaction rules.
- **👁️ Enhanced PII Redaction:** Both input and output scanning using regex + spaCy NER fallback.
- **🔗 Immutable Audit Logs:** Cryptographic hash-chaining for all request logs.
- **📊 Interactive Dashboard:** Streamlit-based monitoring of data flow, attestation, and policies.

## 🚀 Getting Started

### Prerequisites
- Python 3.11+
- `pip`

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/yourusername/sentinelcore.git
   cd sentinelcore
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
   existing encryption key; use key rotation to change it.

   With Docker, the image contains no `.env`. Pass the keys at run time, for example
   `docker compose --env-file .env up`, which fills `DATABASE_ENCRYPTION_KEY` and
   `SECRET_KEY` in `docker-compose.yml`.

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

### Creating an Admin

Sign-up through the API or dashboard always creates a regular user. Create admins on the server:
```bash
python create_admin.py <user_id>
```

### Running the Demo

To test the full lifecycle (attestation, inference, memory, and forget-me):
```bash
python demo.py
```

## 🔌 Core Endpoints

- `GET /attestation` - Get TEE verification report
- `POST /infer` - Run confidential inference with input/output scanning
- `POST /store_memory` - Save encrypted context with a policy tag
- `GET /get_memories/{user_id}` - Retrieve decrypted memory stats
- `DELETE /sanitize_user/{user_id}` - GDPR "Forget Me" returning a cryptographic deletion proof
- `GET /audit_logs` - Retrieve hash-chained audit trail
- `GET /audit/verify_chain` - Verify audit log integrity

## 🧪 Testing

SentinelCore's test suite (100 tests) covers core logic, the API, PII, policy, crypto, encryption-key handling, and security regressions. CI runs it on Python 3.11 and 3.13 with `ruff` and `pip-audit`.

```bash
# Run all tests
python -m pytest -v
```

## 🏗️ Architecture

```
Client → Policy Engine → TEE Enclave (RAG + LLM + Filter) → Hash-Chained Audit
```
All data at rest is encrypted with AES-256-GCM. Decryption only occurs inside the simulated TEE boundary after attestation is verified.
