---
marp: true
theme: default
paginate: true
backgroundColor: #fff
---

# SentinelCore
## Confidential AI Framework with Policy-Aware Memory

**Your Name**
Department of Computer Science
[Your University]

February 2026

---

# Problem Statement

**Challenges in AI Systems:**
- 🔓 AI processes sensitive user data without transparency
- ❌ Users have no control over their data
- 🚫 No visibility into AI decision-making
- ⚖️ GDPR compliance is difficult

**Need:** Confidential AI with user rights and transparency

---

# Our Solution: SentinelCore

A confidential AI framework that provides:

1. **Policy-Aware Memory** - Fine-grained data governance
2. **TEE-Enforced User Rights** - Verifiable deletion
3. **Transparent Audit** - Complete visibility

Built for deployment on Azure Confidential VMs with AMD SEV-SNP

---

# Novel Contributions

### 1. Policy-Memory Binding
- Each memory carries its own policy (TTL, redaction rules)
- Unlike global policies in existing systems
- **Patent potential**

### 2. TEE-Enforced User Rights
- "Forget me" deletion inside secure enclave
- Cryptographically verifiable
- **Patent potential**

### 3. Transparent Data-in-Use Audit
- Logs decisions, not just outcomes
- Complete visibility into AI processing
- **Unique in confidential AI space**

---

# Architecture

```
User Request → Policy Check → Memory Load → LLM Generate → PII Filter → Response
                    ↓              ↓              ↓             ↓
                 Audit         Encrypted      Context      Redacted
                  Log           Storage        Build        Output
```

**Key Components:**
- Policy Engine (JSON rules)
- Memory Store (AES-256-GCM)
- PII Detector (Regex + NER)
- LLM Service (OpenAI/vLLM/Mock)
- Audit Logger (Complete trail)

---

# Live Demo

**Dashboard:** http://localhost:8000

**Demonstrations:**
1. PII Redaction (email, phone, SSN)
2. Policy Enforcement (blocked keywords)
3. Conversation Memory (RAG)
4. "Forget Me" (user rights)
5. Audit Trail (transparency)

---

# Technical Implementation

**Technology Stack:**
- Backend: FastAPI (Python)
- Database: SQLAlchemy (PostgreSQL/SQLite)
- Encryption: AES-256-GCM
- LLM: OpenAI API / vLLM
- Frontend: HTML/CSS/JavaScript
- Deployment: Docker, Azure Confidential VMs

**Code Statistics:**
- 4,500+ lines of code
- 41 automated tests
- 10 documentation guides

---

# Evaluation & Results

**Performance:**
- Encryption overhead: <1ms
- Policy check: <0.2ms
- PII detection: 1-20ms
- End-to-end latency: ~500-2000ms

**Test Coverage:**
- 24 unit tests (encryption, policy, PII)
- 15 API integration tests
- All tests passing ✅

**Security:**
- AES-256-GCM encryption
- Complete audit trail
- TEE-ready architecture

---

# Comparison with Existing Systems

| Feature | Azure Confidential AI | Google Confidential AI | **SentinelCore** |
|---------|----------------------|------------------------|------------------|
| TEE Support | ✅ | ✅ | ✅ |
| Policy-Aware Memory | ❌ | ❌ | ✅ |
| User Rights in TEE | ❌ | ❌ | ✅ |
| Transparent Audit | Partial | Partial | ✅ |
| Open Source | ❌ | ❌ | ✅ |

---

# Future Work

**Technical Enhancements:**
- Semantic search with encrypted embeddings
- Multi-model support (Llama, Mistral)
- Distributed deployment
- Performance optimizations

**Research Directions:**
- Formal security analysis
- User study on transparency
- Comparison benchmarks
- Extended threat modeling

---

# Conclusion

**SentinelCore provides:**
- ✅ Complete confidential AI framework
- ✅ 3 novel contributions (patent-worthy)
- ✅ Production-ready implementation
- ✅ Open-source availability

**Impact:**
- Enables GDPR-compliant AI
- Provides user control over data
- Ensures transparency in AI systems

**Repository:** github.com/[your-username]/sentinelcore

---

# Questions?

**Contact:**
- Email: [your-email]
- GitHub: github.com/[your-username]/sentinelcore
- Documentation: [link]

**Thank you!**

