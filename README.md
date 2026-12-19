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

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure Environment:**
   Create `.env` and the encryption key (on Windows, `start.bat` does both):
   ```bash
   cp .env.example .env
   python generate_key.py   # saves DATABASE_ENCRYPTION_KEY to .env
   ```
   The server refuses to start without a valid key, or with a key that does not match
   the database. **Back up `.env`**: data encrypted with its key cannot be read with any
   other. `generate_key.py` never replaces an existing key; use key rotation to change it.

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

SentinelCore includes a test suite (75 tests covering Core, API, PII, Policy, TEE, Crypto, and security regressions).

```bash
# Run all tests
python -m pytest tests/ -v
```

## 🏗️ Architecture

```
Client → Policy Engine → TEE Enclave (RAG + LLM + Filter) → Hash-Chained Audit
```
All data at rest is encrypted with AES-256-GCM. Decryption only occurs inside the simulated TEE boundary after attestation is verified.
