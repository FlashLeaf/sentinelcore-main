# SentinelCore Tests

## Overview

Comprehensive test suite for SentinelCore covering unit tests, integration tests, and end-to-end scenarios.

## Test Structure

```
tests/
├── __init__.py          # Package initialization
├── conftest.py          # Pytest configuration and fixtures
├── test_core.py         # Unit tests for core components
└── test_api.py          # End-to-end API tests
```

## Running Tests

### Prerequisites

```bash
# Install test dependencies
pip install pytest requests
```

### Run All Tests

```bash
# From project root
pytest tests/ -v

# With coverage
pytest tests/ -v --cov=backend --cov-report=html
```

### Run Specific Test Files

```bash
# Unit tests only
pytest tests/test_core.py -v

# API tests only (requires server running)
pytest tests/test_api.py -v
```

### Run Specific Test Classes

```bash
# Test encryption only
pytest tests/test_core.py::TestMemoryCrypto -v

# Test PII detection only
pytest tests/test_core.py::TestPIIDetector -v

# Test chat API only
pytest tests/test_api.py::TestChatAPI -v
```

## Test Coverage

### Unit Tests (`test_core.py`)

**TestMemoryCrypto** (6 tests):
- ✅ Key generation
- ✅ Encryption/decryption cycle
- ✅ Different keys fail to decrypt
- ✅ Empty string handling
- ✅ Unicode text support

**TestPolicyEngine** (6 tests):
- ✅ Policy rules loading
- ✅ Allowed prompts
- ✅ Blocked keywords detection
- ✅ Case-insensitive blocking
- ✅ TTL retrieval
- ✅ Redaction rules retrieval

**TestPIIDetector** (10 tests):
- ✅ Email detection & redaction
- ✅ SSN detection & redaction
- ✅ Phone detection & redaction
- ✅ Credit card detection
- ✅ Multiple PII types
- ✅ No PII handling

**TestIntegration** (2 tests):
- ✅ Encrypt then redact flow
- ✅ Policy then redact flow

**Total**: 24 unit tests

### API Tests (`test_api.py`)

**TestHealthEndpoints** (2 tests):
- ✅ Health check
- ✅ Root redirect

**TestChatAPI** (5 tests):
- ✅ Simple chat request
- ✅ Chat with PII redaction
- ✅ Policy violation blocking
- ✅ Conversation history
- ✅ Get chat history

**TestMemoryAPI** (3 tests):
- ✅ Forget me functionality
- ✅ Memory statistics
- ✅ Cleanup expired memories

**TestAuditAPI** (3 tests):
- ✅ Get audit logs
- ✅ Get audit statistics
- ✅ Filter logs by user

**TestEndToEndScenarios** (2 tests):
- ✅ Complete conversation flow
- ✅ PII protection flow

**Total**: 15 API tests

## Test Requirements

### For Unit Tests
- No server required
- Fast execution (~2 seconds)
- Tests core logic in isolation

### For API Tests
- **Server must be running** on http://localhost:8000
- Tests full request/response cycle
- Requires database access
- Slower execution (~10-15 seconds)

## Starting Server for API Tests

```bash
# Terminal 1: Start server
python -m uvicorn backend.main:app --reload

# Terminal 2: Run API tests
pytest tests/test_api.py -v
```

## Test Output Example

```
tests/test_core.py::TestMemoryCrypto::test_key_generation PASSED
tests/test_core.py::TestMemoryCrypto::test_encryption_decryption PASSED
tests/test_core.py::TestPolicyEngine::test_blocked_keyword PASSED
tests/test_core.py::TestPIIDetector::test_email_redaction PASSED
...

======================== 24 passed in 2.34s ========================
```

## Continuous Integration

### GitHub Actions Example

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-cov
    
    - name: Run unit tests
      run: pytest tests/test_core.py -v
    
    - name: Start server
      run: |
        python -m uvicorn backend.main:app &
        sleep 5
    
    - name: Run API tests
      run: pytest tests/test_api.py -v
```

## Writing New Tests

### Unit Test Template

```python
class TestMyComponent:
    """Test my component."""
    
    @pytest.fixture
    def component(self):
        """Create component instance."""
        return MyComponent()
    
    def test_basic_functionality(self, component):
        """Test basic functionality."""
        result = component.do_something()
        assert result == expected_value
```

### API Test Template

```python
def test_my_endpoint():
    """Test my endpoint."""
    payload = {"key": "value"}
    response = requests.post(f"{BASE_URL}/my-endpoint", json=payload)
    
    assert response.status_code == 200
    data = response.json()
    assert "expected_key" in data
```

## Debugging Failed Tests

### View Detailed Output

```bash
pytest tests/ -v --tb=long
```

### Run Single Test

```bash
pytest tests/test_core.py::TestPIIDetector::test_email_detection -v
```

### Print Debug Info

```python
def test_something():
    result = function_under_test()
    print(f"Debug: result = {result}")  # Will show in pytest output with -s flag
    assert result == expected
```

```bash
pytest tests/test_core.py -v -s  # -s shows print statements
```

## Test Best Practices

1. **Isolation**: Each test should be independent
2. **Fixtures**: Use fixtures for common setup
3. **Assertions**: Use clear, specific assertions
4. **Naming**: Use descriptive test names
5. **Coverage**: Aim for >80% code coverage
6. **Speed**: Keep unit tests fast (<1s each)
7. **Cleanup**: Clean up test data after tests

## Known Issues

### spaCy NER Tests
- Disabled by default (use_ner=False)
- Requires GPU for full functionality
- Enable with: `PIIDetector(use_ner=True)`

### Database Tests
- Use SQLite for testing (faster than PostgreSQL)
- Database is created fresh for each test run
- No cleanup needed

## Future Enhancements

- [ ] Add performance benchmarks
- [ ] Add load testing
- [ ] Add security testing
- [ ] Add mutation testing
- [ ] Increase coverage to 90%+
- [ ] Add property-based testing (Hypothesis)

## Questions?

See [README.md](../README.md) for general documentation or [QUICKSTART.md](../QUICKSTART.md) for getting started.
