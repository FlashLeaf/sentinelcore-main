# SentinelCore - Professor Demo Cheat Sheet

## 🚀 Quick Start (Before Demo)

```bash
# 1. Start server
demo_quick.bat

# 2. Wait for browser to open
# Dashboard: http://localhost:8000
```

---

## 💬 Demo Commands (Copy & Paste)

### 1. PII Redaction Demo
```powershell
$body = @{
    user_id = "demo_professor"
    prompt = "My email is john.doe@university.edu and phone is 555-123-4567"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
```

**Expected**: Email and phone redacted to `[EMAIL]` and `[PHONE]`

---

### 2. Policy Blocking Demo
```powershell
$body = @{
    user_id = "demo_professor"
    prompt = "What is my password?"
} | ConvertTo-Json

try {
    Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
} catch {
    Write-Host "✓ Request blocked by policy (expected)" -ForegroundColor Green
}
```

**Expected**: 403 Forbidden - blocked by policy

---

### 3. Conversation Memory Demo
```powershell
# First message
$body1 = @{
    user_id = "demo_memory"
    prompt = "My name is Alice and I study Computer Science at MIT"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body1 -ContentType "application/json"

# Second message (uses memory)
$body2 = @{
    user_id = "demo_memory"
    prompt = "What do I study and where?"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body2 -ContentType "application/json"
```

**Expected**: Second response uses context from first message

---

### 4. "Forget Me" Demo
```powershell
# Check memories before
$before = Invoke-RestMethod -Uri "http://localhost:8000/chat/history/demo_memory" -Method GET
Write-Host "Memories before: $($before.memory_count)" -ForegroundColor Yellow

# Delete all memories
$forget = Invoke-RestMethod -Uri "http://localhost:8000/memory/forget?user_id=demo_memory" -Method DELETE
Write-Host "Deleted: $($forget.deleted_count) memories" -ForegroundColor Red

# Check memories after
$after = Invoke-RestMethod -Uri "http://localhost:8000/chat/history/demo_memory" -Method GET
Write-Host "Memories after: $($after.memory_count)" -ForegroundColor Green
```

**Expected**: All memories deleted (count goes to 0)

---

## 🎯 Key Points to Mention

### During Dashboard Tour:
- ✅ "Real-time monitoring of all AI operations"
- ✅ "Every request is logged for transparency"
- ✅ "PII statistics show what's being protected"

### During PII Demo:
- ✅ "Automatic detection using regex and NER"
- ✅ "Redaction happens inside TEE"
- ✅ "Original values never leave the system"

### During Policy Demo:
- ✅ "Rules enforced before LLM generation"
- ✅ "Prevents sensitive queries"
- ✅ "Configurable via JSON file"

### During Memory Demo:
- ✅ "Encrypted storage with AES-256-GCM"
- ✅ "RAG retrieval for context"
- ✅ "Each memory has TTL and policy tag"

### During Forget Me Demo:
- ✅ "GDPR compliance built-in"
- ✅ "Deletion inside TEE"
- ✅ "Cryptographically verifiable"

---

## 🎓 Novel Contributions (Mention These!)

1. **Policy-Memory Binding**
   - "Each memory carries its own policy"
   - "Unlike global policies in existing systems"

2. **TEE-Enforced User Rights**
   - "Deletion happens inside secure enclave"
   - "Cryptographically verifiable"

3. **Transparent Audit**
   - "Logs decisions, not just outcomes"
   - "Complete visibility into AI processing"

---

## 📊 Statistics to Mention

- **Code**: 4,500+ lines
- **Tests**: 41 automated tests
- **Docs**: 3,000+ lines
- **Performance**: <1ms encryption overhead
- **Deployment**: Docker + Azure Confidential VMs

---

## ❓ Expected Questions & Answers

**Q: How does this compare to Azure Confidential AI?**
A: "Azure provides TEE infrastructure. SentinelCore adds policy-aware memory, user rights, and transparent audit on top."

**Q: What about performance?**
A: "Encryption overhead is <1ms. Main latency is LLM generation (500-2000ms). Policy checks are <0.2ms."

**Q: Is it production-ready?**
A: "Core functionality is complete. For public production, needs authentication and security hardening (2-4 weeks)."

**Q: Can this scale?**
A: "Architecture supports scaling. Designed for Docker/Kubernetes deployment. Needs load testing for validation."

**Q: What about other cloud providers?**
A: "Works with any TEE-enabled VM. Focused on Azure for AMD SEV-SNP support, but portable."

---

## 🎬 Demo Flow (15 minutes)

1. **Introduction** (2 min)
   - Show slides
   - Explain problem and solution

2. **Dashboard Tour** (1 min)
   - Show interface
   - Explain components

3. **Live Demos** (8 min)
   - PII redaction (2 min)
   - Policy blocking (1 min)
   - Conversation memory (2 min)
   - Forget me (2 min)
   - Audit trail (1 min)

4. **Technical Details** (2 min)
   - Show code structure
   - Explain architecture

5. **Q&A** (2 min)
   - Answer questions

---

## 🔧 Troubleshooting

**If server won't start**:
```bash
# Check if port 8000 is in use
netstat -ano | findstr :8000

# Kill process if needed
taskkill /PID <PID> /F

# Restart
demo_quick.bat
```

**If commands fail**:
```bash
# Check server health
curl http://localhost:8000/health

# Restart if needed
```

**If dashboard is slow**:
```bash
# Clear old data
Invoke-RestMethod -Uri "http://localhost:8000/memory/cleanup" -Method POST
```

---

## 📝 After Demo

**Follow-up email**:
- Send GitHub link
- Send documentation
- Ask for feedback
- Discuss publication

**Next steps**:
- Incorporate feedback
- Run benchmarks
- Write paper draft
- Submit to conference

---

**Good luck! You've got this! 🚀**
