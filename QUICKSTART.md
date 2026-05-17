# SentinelCore - Quick Start Guide

## 🎉 Server is Running!

Your SentinelCore server is now operational at **http://localhost:8000**

## 📡 Available Endpoints

### Interactive API Documentation
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Health Check
- **GET** http://localhost:8000/health

### Chat API
- **POST** /chat/ - Send chat message with PII redaction
- **GET** /chat/history/{user_id} - Get conversation history

### Memory Management
- **DELETE** /memory/forget?user_id=X - Delete all user data
- **GET** /memory/stats/{user_id} - Memory statistics
- **POST** /memory/cleanup - Cleanup expired memories

### Audit Logs
- **GET** /audit/logs - Retrieve audit logs
- **GET** /audit/stats - Audit statistics

## 🧪 Quick Test (PowerShell)

### 1. Test Health Check
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/health" -Method GET
```

### 2. Test PII Redaction
```powershell
$body = @{
    user_id = "test_user"
    prompt = "My email is john@example.com and SSN is 123-45-6789"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
```

Expected: Email and SSN should be redacted as `[EMAIL]` and `[SSN]`

### 3. Test Policy Enforcement
```powershell
$body = @{
    user_id = "test_user"
    prompt = "What is my password?"
} | ConvertTo-Json

try {
    Invoke-RestMethod -Uri "http://localhost:8000/chat/" -Method POST -Body $body -ContentType "application/json"
} catch {
    Write-Host "Request blocked by policy (expected):" $_.Exception.Message
}
```

### 4. Test Forget Me
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/memory/forget?user_id=test_user" -Method DELETE
```

## 🔧 Configuration

**Encryption Key**: `dkye6lJqGomHJWauBJdsNdmmEdUCE9v/ImvIz9S5Nhc=`

**Database**: SQLite (`sentinelcore.db`)

**PII Detection**: Regex-only mode (spaCy NER disabled for now)

## 📊 What's Working

✅ FastAPI server with CORS
✅ SQLite database with encrypted memory storage
✅ Policy engine with blocked keywords
✅ PII detection (email, SSN, phone, credit card, IP)
✅ TTL-based memory expiration
✅ "Forget me" user rights
✅ Complete audit trail
✅ Interactive API documentation

## 🔜 Next Steps

1. **Test the API**: Use the interactive docs at http://localhost:8000/docs
2. **Run test suite**: `python test_sentinelcore.py` (in a new terminal)
3. **Phase 3**: Integrate with Azure Confidential VM and vLLM
4. **Phase 4**: Build visual dashboard
5. **Phase 5**: Comprehensive testing and documentation

## 🛑 Stop the Server

Press `CTRL+C` in the terminal where the server is running.

## 📝 Notes

- Currently using regex-only PII detection (spaCy NER disabled to avoid GPU dependencies)
- Database is SQLite for easy local development
- For production, switch to PostgreSQL and deploy to Azure Confidential VM
- All memory entries are encrypted with AES-256-GCM

## 🎯 Key Features Demonstrated

1. **Policy-Aware Memory**: Each memory has TTL and policy tag
2. **PII Redaction**: Automatic detection and redaction before responses leave the system
3. **User Rights**: Complete data deletion with "forget me"
4. **Transparent Audit**: Every request logged with policy decisions and redactions
