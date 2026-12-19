# 5. Authentication and access control

## Why it matters here

Before SentinelCore decides where data may flow, it has to know **who is asking**
(authentication) and **what they may do** (authorization). Get either wrong and
every later protection is pointless: an attacker who can log in as Priya reads
Priya's memories without touching the model at all.

## The idea

### Storing passwords

Never store a password. Store a **hash**: the output of a one-way function. At
login, hash what the user typed and compare. For passwords the hash must be:

- **Salted.** A random value mixed in per user, so two people with the same
  password get different hashes and precomputed tables are useless.
- **Slow.** A fast hash (SHA-256) lets an attacker with a stolen database try
  billions of guesses a second. [bcrypt](https://en.wikipedia.org/wiki/Bcrypt)
  is deliberately slow, and the cost can be raised as computers get faster.

A bcrypt hash looks like `$2b$12$` + salt + hash: the version, the cost (2^12
rounds), then the data. bcrypt reads only the first **72 bytes** of a password,
so longer passwords need a decision (here: reject them).

### Tokens

After a successful login the server hands out a **token**, and the client sends
it with each request (`Authorization: Bearer <token>`). SentinelCore uses a
[JSON Web Token](https://datatracker.ietf.org/doc/html/rfc7519) (JWT), which has
three base64url parts joined by dots:

```
header . payload . signature
{"alg":"HS256","typ":"JWT"} . {"sub":"alice","role":"user","exp":1766232000} . <HMAC>
```

- The **signature** is an HMAC-SHA256 of the first two parts, made with the
  server's `SECRET_KEY`. Without the key nobody can make a valid one, so nobody
  can change the payload.
- The payload is **signed, not encrypted**. Anyone holding the token can read it.
  Never put secrets in it.
- `exp` is the expiry time. Expired tokens are rejected.
- The classic JWT attack sets the header to `"alg": "none"` and drops the
  signature. A server that lets the token choose its own algorithm accepts it.
  The fix is to tell the library which algorithm you expect.

### Guessing attacks

| Attack | Defence here |
|---|---|
| One client guesses many passwords fast | Rate limit per client address: 20 logins a minute |
| Many addresses guess one account | Lockout per account: 5 failures in 15 minutes locks it for the rest of the window |
| Finding which user names exist | The same error for "no such user" and "wrong password", and the same time taken |

Lockout has a cost: someone can lock you out on purpose by failing logins with
your name. A short window (15 minutes) keeps that annoying rather than serious.

**Timing** leaks are easy to miss. If the server returns at once for an unknown
user but spends 200 ms in bcrypt for a known one, a stopwatch tells an attacker
which names exist. The fix is to run bcrypt against a dummy hash when the user
does not exist.

### Authorization

Two checks happen on almost every endpoint:

1. **Role.** Some actions are for admins only: editing policies, reading the
   audit log, rotating the encryption key.
2. **Ownership.** A user may touch only their own data. An admin may touch anyone's.

**Least privilege**: give each account the smallest set of rights it needs.
Sign-up always creates a normal user; admins are created on the server.

## In the code

**Sign-up rules** (`backend/auth/rules.py`), shared by the API and `create_admin.py`:

```python
USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72  # bcrypt reads only the first 72 bytes and rejects longer input
```

The user ID pattern also limits what can reach other people's screens (see the
dashboard fix below).

**Hashing and tokens** (`backend/auth/security.py`):

- `get_password_hash` hashes with a fresh salt.
- `verify_password` returns `False` for anything over 72 bytes instead of
  letting bcrypt raise an error.
- `_DUMMY_HASH` is a hash of a throwaway password, made once at import.
- `create_access_token` adds `exp` and signs with `SECRET_KEY`.
- `get_current_user` decodes the token **with the algorithm pinned**, then loads
  the user from the database:

  ```python
  payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
  user_id: str = payload.get("sub")
  ```

  Any failure is a 401 with the same message.
- `get_current_admin_user` builds on it and returns 403 if `current_user.role`
  is not `"admin"`.

The token carries a `role` claim, but the server never trusts it: the role comes
from the database row on every request. If an admin is demoted, their next
request is treated as a normal user's, even though their old token still says
`"admin"`.

**Login** (`backend/api/auth.py`), in order:

```python
if lockout.is_locked(user_id):
    raise HTTPException(status_code=429, ...)
user = db.query(User).filter(User.user_id == user_id).first()
valid = verify_password(form_data.password, user.hashed_password if user else _DUMMY_HASH)
if not user or not valid:
    lockout.record_failure(user_id)
    raise HTTPException(status_code=401, detail="Incorrect username or password", ...)
lockout.record_success(user_id)
```

**Lockout** (`backend/auth/lockout.py`) keeps failure times in a dictionary,
guarded by a lock. Its docstring states the limit honestly: it lives in one
process and resets on restart, so several servers would need a shared store.

**Ownership** is one line, repeated where needed (`backend/api/memory.py`,
`backend/api/infer.py`):

```python
if current_user.role != "admin" and current_user.user_id != user_id:
    raise HTTPException(status_code=403, ...)
```

**The secret key** (`backend/config.py`) is required, must be at least 32
characters, and known example values are refused at startup.

## Try it

Create a user, log in and read your own token:

```bash
curl -s -X POST localhost:8000/auth/register -H 'content-type: application/json' \
     -d '{"user_id":"alice","password":"alice-password-1"}'

TOKEN=$(curl -s -X POST localhost:8000/auth/token \
  -d 'username=alice&password=alice-password-1' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

python - "$TOKEN" <<'EOF'
import base64, json, sys
payload = sys.argv[1].split(".")[1]
print(json.loads(base64.urlsafe_b64decode(payload + "==")))
EOF
```

Anyone can read it. Now change the first character of the signature (the part
after the last dot) and call `/auth/me` with it: 401. Then trigger the lockout:

```bash
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/auth/token \
       -d 'username=alice&password=wrong-password'
done
```

Five 401s, then 429. (The lockout lives in memory: restart the server to clear it.)

## What went wrong, and the fix

1. **The secret key had a default.** Anyone who read the source could sign their
   own admin token. Fix: `SECRET_KEY` is required, long, and not a known example;
   the server refuses to start otherwise.
2. **Long passwords crashed the server.** bcrypt raised an error above 72 bytes,
   which became a 500. Fix: sign-up returns 422, login returns 401. Tests:
   `test_over_72_bytes_is_rejected_not_a_500` and its login twin.
3. **Unknown users answered faster.** That leaked which accounts exist. Fix: the
   dummy hash.
4. **Unlimited guessing.** Fix: a rate limit per client and a lockout per account,
   with tests in `tests/test_auth_hardening.py`.
5. **Stored XSS in the dashboard.** The static page in `dashboard/app.js` built
   HTML from audit entries with `innerHTML`, so a crafted value would run as
   script in an admin's browser. Fix: every value goes through `escapeHtml`, and
   user IDs may no longer contain HTML characters.
6. **Clients could sign up as admin** (chapter 3).

## Build it yourself

Add accounts to your notes API. Tests first:

```python
def test_other_user_cannot_read_my_note(client):
    ana, bob = login(client, "ana"), login(client, "bob")
    note_id = client.post("/notes", json={"text": "mine"}, headers=ana).json()["id"]
    assert client.get(f"/notes/{note_id}", headers=bob).status_code == 403

def test_tampered_token_is_rejected(client):
    token = login(client, "ana")["Authorization"]
    assert client.get("/me", headers={"Authorization": token[:-1] + "x"}).status_code == 401

def test_alg_none_is_rejected(client):
    ...  # build an unsigned token by hand, as tests/test_security.py does

def test_account_locks_after_five_failures(client):
    ...
```

Steps:

1. Store bcrypt hashes. Check in the database that no password is readable.
2. Issue JWTs with PyJWT, with `sub` and `exp`. Pin the algorithm when decoding.
3. Take `owner` from the token, never from the request body.
4. Add the lockout, then write a test that the fifth failure locks and a success
   clears the count.

## Check yourself

1. Why is SHA-256 a bad way to store passwords, when it is a good hash?
2. What stops a user from editing the `role` claim in their token to `admin`?
   And what would happen if they managed to?
3. Why does the login run bcrypt even when the user does not exist?
4. Rate limit or lockout: which one stops a botnet of 10,000 addresses guessing
   one account? Which one stops one address guessing 10,000 accounts?
5. Why does the code return 401 for every token problem, instead of saying
   "expired" or "bad signature"?

## Go deeper

- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [RFC 7519: JSON Web Token](https://datatracker.ietf.org/doc/html/rfc7519)
- [FastAPI: OAuth2 with JWT](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [OWASP API2:2023 Broken Authentication](https://owasp.org/API-Security/editions/2023/en/0xa2-broken-authentication/)
  and [API5:2023 Broken Function Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa5-broken-function-level-authorization/)

Next: [6. Encryption and keys](06-encryption-and-keys.md)
