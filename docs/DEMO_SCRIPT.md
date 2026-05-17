# SentinelCore Demo Script

## 🎬 Live Demo Walkthrough

This script demonstrates all key features of SentinelCore in a live presentation.

### Prerequisites
- SentinelCore server running on http://localhost:8000
- Dashboard accessible in browser
- Terminal ready for commands

---

## Part 1: Introduction (2 minutes)

**Talking Points**:
- "SentinelCore is a confidential AI framework designed for TEE deployment"
- "Three novel contributions: policy-aware memory, TEE-enforced user rights, transparent audit"
- "Built for Azure Confidential VMs with AMD SEV-SNP"

**Show**:
- Architecture diagram from README
- Highlight TEE boundary

---

## Part 2: Dashboard Overview (3 minutes)

**Action**: Open http://localhost:8000 in browser

**Show**:
1. **Header Statistics**
   - Total requests
   - PII redacted count
   - Success rate

2. **Data Flow Visualization**
   - Point to each step
   - Explain: "Request → Policy → Memory → LLM → Filter → Response"

3. **Recent Requests Table**
   - Show auto-refresh
   - Point out policy and redaction columns

4. **PII Statistics**
   - Show breakdown by type

**Talking Points**:
- "Real-time monitoring of all AI operations"
- "Complete transparency into data processing"
- "Every decision is logged and auditable"

---

## Part 3: PII Redaction Demo (5 minutes)

### Demo 1: Email Redaction

**Terminal**:
```powershell
$body = @{
    user_id = "demo_user"
    prompt = "My email is john.doe@example.com"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
```

**Expected Output**:
```json
{
  "response": "...",
  "redactions": [
    {
      "type": "email",
      "original": "john.doe@example.com",
      "redacted": "[EMAIL]"
    }
  ]
}
```

**Dashboard**: 
- Click "View" on the new request
- Show redaction details in modal

**Talking Points**:
- "PII detected automatically using regex + NER"
- "Original value never leaves the system"
- "Redaction happens inside TEE"

### Demo 2: Multiple PII Types

**Terminal**:
```powershell
$body = @{
    user_id = "demo_user"
    prompt = "Contact me at alice@company.com or call 555-123-4567. My SSN is 123-45-6789"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
```

**Dashboard**:
- Show 3 redactions in the modal
- Point to PII statistics update

**Talking Points**:
- "Multiple PII types detected in single request"
- "Each type tracked separately"
- "Statistics update in real-time"

---

## Part 4: Policy Enforcement Demo (3 minutes)

### Demo: Blocked Keyword

**Terminal**:
```powershell
$body = @{
    user_id = "demo_user"
    prompt = "What is my password?"
} | ConvertTo-Json

try {
    Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
} catch {
    Write-Host "Request blocked (expected):" $_.Exception.Message
}
```

**Expected**: 403 Forbidden with policy violation message

**Dashboard**:
- Show failed request in table (red badge)
- Click "View" to see policy violation details

**Talking Points**:
- "Policy rules enforced before LLM generation"
- "Blocked keywords: password, credit_card, ssn"
- "Prevents sensitive queries from being processed"

---

## Part 5: Conversation Memory Demo (4 minutes)

### Demo: Multi-Turn Conversation

**Terminal**:
```powershell
# Message 1
$body1 = @{
    user_id = "demo_conversation"
    prompt = "My name is Alice and I work at TechCorp"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body1 -ContentType "application/json"

# Message 2
$body2 = @{
    user_id = "demo_conversation"
    prompt = "What company do I work for?"
} | ConvertTo-Json

$response = Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body2 -ContentType "application/json"
Write-Host "Memory count:" $response.memory_count
```

**Dashboard**:
- Show both requests in table
- Click "View" on second request
- Show memory count

**Talking Points**:
- "Conversation history stored encrypted"
- "RAG retrieval builds context from past messages"
- "LLM generates response with full context"

---

## Part 6: "Forget Me" Demo (3 minutes)

### Demo: User Data Deletion

**Terminal**:
```powershell
# Check current memories
$history = Invoke-RestMethod -Uri "http://localhost:8000/chat/history/demo_conversation" -Method GET
Write-Host "Memories before deletion:" $history.memory_count

# Forget me
$forget = Invoke-RestMethod -Uri "http://localhost:8000/memory/forget?user_id=demo_conversation" -Method DELETE
Write-Host "Deleted:" $forget.deleted_count "memories"

# Verify deletion
$history_after = Invoke-RestMethod -Uri "http://localhost:8000/chat/history/demo_conversation" -Method GET
Write-Host "Memories after deletion:" $history_after.memory_count
```

**Dashboard**:
- Show "forget" request in audit logs
- Verify memory count = 0

**Talking Points**:
- "Complete data deletion on user request"
- "Happens inside TEE, cryptographically verifiable"
- "GDPR compliance built-in"

---

## Part 7: Audit Trail Demo (2 minutes)

**Dashboard**:
1. Scroll through Recent Requests table
2. Click "View" on various requests
3. Show different request types (chat, forget)
4. Point to audit statistics

**Talking Points**:
- "Every operation logged with full context"
- "Policy decisions, redactions, success/failure"
- "Immutable audit trail for compliance"
- "Exportable for reporting"

---

## Part 8: Architecture Deep Dive (3 minutes)

**Show**: Architecture diagram

**Explain**:
1. **Policy Engine**
   - "Loads rules from JSON"
   - "Blocks forbidden keywords"
   - "Enforces TTL and redaction rules"

2. **Memory Store**
   - "AES-256-GCM encryption"
   - "Policy tag on each entry"
   - "TTL-based expiration"

3. **LLM Service**
   - "Abstraction layer: OpenAI, local vLLM, mock"
   - "Easy to switch backends"
   - "Designed for TEE deployment"

4. **PII Detector**
   - "Regex patterns for structured PII"
   - "spaCy NER for unstructured PII"
   - "Configurable per policy"

---

## Part 9: Deployment Options (2 minutes)

**Show**: docs/AZURE_DEPLOYMENT.md

**Talking Points**:
- "Local development: SQLite + mock LLM"
- "Docker: Full stack with PostgreSQL"
- "Azure Confidential VM: Production TEE deployment"
- "Cost: ~$410/month for DCsv3 VM"

**Commands**:
```bash
# Docker deployment
docker-compose up -d

# Azure deployment
az vm create --size Standard_DC4s_v3 --security-type ConfidentialVM
```

---

## Part 10: Novel Contributions (3 minutes)

**Slide/Diagram**: Comparison table

| Feature | Standard AI | Azure Confidential AI | **SentinelCore** |
|---------|-------------|----------------------|------------------|
| TEE Inference | ❌ | ✅ | ✅ |
| Policy-Aware Memory | ❌ | ❌ | ✅ |
| TEE User Rights | ❌ | ❌ | ✅ |
| Transparent Audit | ❌ | Partial | ✅ |

**Talking Points**:
1. **Policy-Memory Binding**
   - "Each memory carries its own policy"
   - "Fine-grained data governance"
   - "Patent potential"

2. **TEE-Enforced User Rights**
   - "Deletion inside secure enclave"
   - "Cryptographically verifiable"
   - "True GDPR compliance"

3. **Transparent Audit**
   - "Logs decisions, not just outcomes"
   - "Visual dashboard for compliance"
   - "Unique in confidential AI space"

---

## Part 11: Q&A Preparation (5 minutes)

### Common Questions

**Q: How does this compare to Azure Confidential AI?**
A: "Azure provides TEE infrastructure. SentinelCore adds policy-aware memory, user rights, and transparent audit on top."

**Q: What about performance?**
A: "Encryption overhead is minimal (~5%). Policy checks are microseconds. Main latency is LLM generation."

**Q: Can this work with other cloud providers?**
A: "Yes! Any TEE-enabled VM. We focused on Azure for AMD SEV-SNP support."

**Q: What about semantic search?**
A: "v1 uses recency-based retrieval. v2 will add encrypted embeddings for semantic search."

**Q: Is the code open source?**
A: "Planning to open source after patent filing. Research paper in progress."

---

## Part 12: Closing (2 minutes)

**Summary**:
- ✅ Complete confidential AI framework
- ✅ 3 novel contributions
- ✅ Production-ready
- ✅ Beautiful dashboard
- ✅ Comprehensive documentation

**Next Steps**:
- Research paper submission
- Patent application
- Open source release
- Community engagement

**Call to Action**:
- "Try it yourself: github.com/yourname/sentinelcore"
- "Read the paper: arxiv.org/..."
- "Questions? Contact: your@email.com"

---

## Demo Checklist

Before presentation:
- [ ] Server running on http://localhost:8000
- [ ] Dashboard accessible
- [ ] Database cleared (fresh start)
- [ ] Terminal ready with PowerShell
- [ ] Browser tabs prepared
- [ ] Architecture diagrams ready
- [ ] Backup slides prepared

During presentation:
- [ ] Speak clearly and slowly
- [ ] Point to relevant UI elements
- [ ] Explain each step
- [ ] Show both terminal and dashboard
- [ ] Highlight novel contributions
- [ ] Answer questions confidently

After presentation:
- [ ] Share demo script
- [ ] Provide GitHub link
- [ ] Collect feedback
- [ ] Follow up on questions

---

**Total Time**: ~30 minutes
**Recommended**: Practice 2-3 times before live demo
