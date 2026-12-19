# 3. Web APIs with FastAPI

## Why it matters here

Everything SentinelCore does is reached through an HTTP API: logging in, sending
a prompt, editing a policy. The API is also where most security checks live, so
you need to read it fluently.

## The idea

### HTTP in five minutes

A client sends a **request**: a method, a path, headers and sometimes a body.
The server sends back a **response**: a status code, headers and a body.

```
POST /store_memory HTTP/1.1
Authorization: Bearer eyJhbGciOi...
Content-Type: application/json

{"content": "Meeting moved to Friday", "policy_tag": "strict"}
```

| Method | Meaning | Example here |
|---|---|---|
| `GET` | Read, change nothing | `GET /get_memories/alice` |
| `POST` | Create or run something | `POST /infer`, `POST /auth/token` |
| `PUT` | Replace something | `PUT /policies` |
| `DELETE` | Delete | `DELETE /sanitize_user/alice` |

The status codes this project uses, and what each one tells the client:

| Code | Meaning | When SentinelCore returns it |
|---|---|---|
| 200 | OK | It worked |
| 400 | Bad request | You asked for something the rules forbid: an unknown policy, a TTL above the policy's limit, invalid policy rules |
| 401 | Not authenticated | No token, a bad token, an expired token, or a wrong password |
| 403 | Forbidden | You are logged in but not allowed: someone else's data, an admin-only endpoint, a blocked keyword |
| 409 | Conflict | Key rotation cannot persist the new key safely |
| 422 | Unprocessable | The body has the wrong shape or type: a password too short, a TTL of 0 |
| 429 | Too many requests | Rate limit hit, or the account is locked after failed logins |
| 500 | Server error | A bug, or a failure the server could not handle |

401 against 403 matters: 401 means "I don't know who you are", 403 means "I know
who you are, and the answer is no".

### FastAPI

[FastAPI](https://fastapi.tiangolo.com/) turns Python functions into HTTP
endpoints. Three features do most of the work:

1. **Routes.** A decorator links a method and path to a function.
2. **Pydantic models.** You describe the body as a class; FastAPI parses the JSON,
   checks every field and returns 422 with a clear message if anything is wrong.
   Your function only ever sees valid data.
3. **Dependencies.** A parameter declared with `Depends(...)` is computed by
   FastAPI before your function runs: a database session, the logged-in user, an
   admin check. If the dependency raises an error, your function never runs.

## In the code

### Routers group endpoints

`backend/main.py` creates the app and includes one router per file in
`backend/api/`:

```python
from backend.api import audit, auth, crypto, infer, memory, policy
...
app.include_router(auth.router)
app.include_router(infer.router)
```

### A body model with validation

`backend/api/memory.py`:

```python
class StoreMemoryRequest(BaseModel):
    content: str
    data_type: str = "document"  # conversation, document, context
    # Optional: the policy sets the TTL. A client may ask for a shorter one only.
    ttl_hours: int | None = Field(default=None, ge=1)
    policy_tag: str = "default"
```

`ge=1` means "greater than or equal to 1". Send `"ttl_hours": 0` and FastAPI
answers 422 before any of our code runs.

For rules that a type cannot express, Pydantic runs your own check.
`backend/api/auth.py`:

```python
class UserCreate(BaseModel):
    user_id: str
    password: str

    @field_validator("user_id")
    @classmethod
    def _user_id(cls, v: str) -> str:
        return check_user_id(v)
```

`check_user_id` (in `backend/auth/rules.py`) raises `ValueError` for a bad user
ID, and Pydantic turns that into a 422.

### Dependencies do the security checks

```python
@router.post("/store_memory", response_model=StoreMemoryResponse)
async def store_memory(
    request: StoreMemoryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
```

- `get_db` (in `backend/database.py`) opens a database session, hands it over,
  and closes it when the request ends, even if it fails.
- `get_current_user` (in `backend/auth/security.py`) reads the token and loads
  the user, or answers 401.

Admin-only endpoints use a dependency built on top of that one:

```python
async def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """Dependency for endpoints that require admin role."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges"
        )
    return current_user
```

Writing the check once and reusing it means no endpoint can forget it in a
slightly different way.

### Ownership checks

Being logged in is not enough to read *someone else's* data. Endpoints that take
a `user_id` in the path check it against the caller:

```python
if current_user.role != "admin" and current_user.user_id != user_id:
    raise HTTPException(status_code=403, detail="Not authorized to access these memories")
```

Forgetting this check is one of the most common API bugs. OWASP calls it
**Broken Object Level Authorization** and ranks it first in its
[API Security Top 10](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/).

### Startup checks

`backend/main.py` defines a `lifespan` function that runs once when the server
starts, before any request is served:

1. Apply database migrations (chapter 4).
2. Check the encryption key matches the database (chapter 6).
3. Delete expired memories, and schedule that every few minutes (chapter 7).
4. Report the TEE as simulated.

If any step fails, the server does not start. That is better than starting and
failing on the first real request.

### Rate limits

`backend/limiter.py` sets up [slowapi](https://slowapi.readthedocs.io/). An
endpoint opts in with a decorator, for example `@limiter.limit("20/minute")` on
the login endpoint. slowapi needs the raw `request: Request` as a parameter to
know the client's address.

## Try it

With the server running (chapter 2):

```bash
# 422: the body breaks a rule
curl -s -X POST localhost:8000/auth/register -H 'content-type: application/json' \
     -d '{"user_id":"ab","password":"x"}'

# 401: no token
curl -s localhost:8000/get_memories/alice

# 200: a public endpoint
curl -s localhost:8000/policies
```

Then open <http://localhost:8000/docs>, register, log in with the **Authorize**
button, and call `/store_memory` with `"policy_tag": "nope"` (400) and with
`"ttl_hours": 0` (422).

## What went wrong, and the fix

1. **Clients could make themselves admin.** The sign-up body used to accept a
   `role` field and trusted it. Fix: `UserCreate` has only `user_id` and
   `password`; admins are created on the server (`create_admin.py`). Lesson:
   never let the client set fields that control permissions. OWASP calls this
   *mass assignment*.
2. **Chat history had no login check.** `GET /chat/history/{user_id}` returned
   anyone's history to anyone. Fix: it now requires the owner or an admin, with
   a test for each case in `tests/test_security.py`.
3. **The client chose how long data was kept.** `ttl_hours` came from the body,
   so a user could keep "strict" data (1 hour) for a year. Fix: `resolve_ttl` in
   `backend/api/memory.py` takes the TTL from the policy, and only allows a
   shorter one. Lesson: values that enforce a rule must come from the server.

## Build it yourself

Build a tiny **notes API** in a new folder. It is the skeleton you will extend in
later chapters.

- `POST /notes` with body `{"owner": str, "text": str}` returns `{"id": int}`.
- `GET /notes/{id}` returns the note.
- `text` must be 1 to 500 characters (422 otherwise).
- Keep notes in a Python dictionary for now.

Write the tests first, with FastAPI's `TestClient`:

```python
from fastapi.testclient import TestClient
from notes import app

client = TestClient(app)

def test_create_and_read():
    r = client.post("/notes", json={"owner": "ana", "text": "hello"})
    assert r.status_code == 200
    assert client.get(f"/notes/{r.json()['id']}").json()["text"] == "hello"

def test_empty_text_is_rejected():
    assert client.post("/notes", json={"owner": "ana", "text": ""}).status_code == 422

def test_unknown_note_is_404():
    assert client.get("/notes/999").status_code == 404
```

You are done when all three pass. Keep the folder: chapter 4 adds a database.

## Check yourself

1. What is the difference between 401 and 403? Which does an admin-only endpoint
   return to a normal user?
2. Where does a 422 come from, and does your function run when it happens?
3. Why is `get_current_admin_user` built on `get_current_user` rather than
   copying its code?
4. A new endpoint `GET /notes/{owner}` returns all notes of `owner` to any
   logged-in user. What is the bug called, and how do you fix it?

## Go deeper

- [FastAPI: dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/)
- [FastAPI: request body and Pydantic](https://fastapi.tiangolo.com/tutorial/body/)
- [MDN: HTTP response status codes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status)
- [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)

Next: [4. Databases and migrations](04-databases-and-migrations.md)
