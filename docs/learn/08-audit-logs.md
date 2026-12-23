# 8. Audit logs

## Why it matters here

When something goes wrong, the first questions are "what happened, to whom, and
when?" The audit log answers them. For a security gateway it is also evidence:
proof of what it allowed and blocked. Evidence is only useful if nobody can quietly
change it, including an attacker who got into the server.

## The idea

### What to record

Each entry answers: **who** (user), **what** (request type, prompt, answer),
**which rule** (policy, violations), **what was decided** (success or blocked, and
why), and **when** (a server-side timestamp, never one from the client).

Equally important is what **not** to record. A log full of raw emails and card
numbers is a second copy of the data you were protecting, usually less well
guarded. SentinelCore masks PII with placeholders before writing (chapter 7), and
never logs passwords, tokens or keys.

### Tamper evidence with a hash chain

A **hash** (SHA-256 here) turns any input into a 64-character fingerprint; change
one character of the input and the fingerprint changes completely. A **hash chain**
links entries: each entry's hash covers its own fields **and the previous entry's
hash**.

```
entry 1: prev = "genesis",  hash = H(fields1 + "genesis")
entry 2: prev = hash1,      hash = H(fields2 + hash1)
entry 3: prev = hash2,      hash = H(fields3 + hash2)
```

Edit entry 2 and its hash no longer matches its fields; fix that hash and entry 3's
`prev` no longer matches. Deleting or reordering entries breaks a link the same way.

### What a hash chain cannot do

Be precise about the guarantee. The hash is plain SHA-256 with no secret, so:

- Someone who can write to the database can **rewrite the chain**: edit an entry,
  then recompute every hash after it. The chain verifies as valid.
- **Deleting the newest entries** leaves a shorter chain that is still valid.

The chain only catches tampering by someone who cannot, or does not think to,
recompute it. The standard fix is an **anchor**: regularly copy the latest hash
somewhere the attacker cannot write, such as write-once storage (S3 Object Lock) or
a separate log system (a SIEM). Any rewrite or truncation then disagrees with the
anchor. That is planned for Phase 4. A secret key (an HMAC instead of a plain hash)
also helps, if the key is kept away from the database.

### Concurrency: the fork

Two requests arrive together. Both read "the latest entry is 41", both write an
entry linking to 41. Now the chain has a **fork**: two children of one entry, and
verification fails even though nobody tampered with anything. Two defences work
together:

1. A lock, so only one thread in a process appends at a time.
2. A **unique index** on `prev_hash`. Across processes or servers, the database
   rejects the second child, and that writer retries, linking to the new latest entry.

The lock makes the common case fast; the database constraint makes it correct.

## In the code

`backend/audit_chain.py` is the only place entries are written or verified.

```python
HASHED_FIELDS = (
    "user_id", "request_type", "prompt", "response", "policy_applied",
    "redactions_made", "policy_violations", "details", "success",
)

def entry_hash(entry: AuditLog) -> str:
    payload = {field: getattr(entry, field) for field in HASHED_FIELDS}
    payload["timestamp"] = entry.timestamp.replace(tzinfo=None).isoformat()
    payload["prev_hash"] = entry.prev_hash
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
```

`sort_keys=True` matters: the same fields must always give the same bytes, or the
hash would change for no reason.

`append_audit_log` takes the lock, links to the latest entry, computes the hash and
commits. If the commit fails on the unique index, it rolls back, waits a short
random time (**jitter**, so retrying writers do not collide again in step), and
tries again, up to 50 times.

`verify_chain` walks the log from the start, recomputing each hash and checking
each link. It returns `chain_valid` and, if broken, the first bad entry's ID.

Admin-only endpoints (`backend/api/audit.py`): `GET /audit_logs`, `GET /audit/stats`,
`GET /audit/verify_chain` and `GET /audit/export`.

Migration 0002 (chapter 4) added the unique index, and refuses to run on a log that
is already forked.

## Try it

After the demo has made some entries, run this from the repository root. It works
on a copy, so your real database is untouched:

```bash
cp sentinelcore.db /tmp/audit-copy.db
DATABASE_URL=sqlite:////tmp/audit-copy.db python - <<'EOF'
from backend.audit_chain import GENESIS, entry_hash, verify_chain
from backend.database import SessionLocal
from backend.models import AuditLog

db = SessionLocal()
print("start:", verify_chain(db)["chain_valid"])

first = db.query(AuditLog).order_by(AuditLog.id).first()
first.policy_applied = "open"
db.commit()
print("after an edit:", verify_chain(db))

prev = GENESIS
for e in db.query(AuditLog).order_by(AuditLog.id).all():
    e.prev_hash = prev
    e.log_hash = entry_hash(e)
    prev = e.log_hash
db.commit()
print("after rewriting every hash:", verify_chain(db)["chain_valid"])

db.delete(db.query(AuditLog).order_by(AuditLog.id.desc()).first())
db.commit()
print("after deleting the newest entry:", verify_chain(db)["chain_valid"])
EOF
```

The edit is caught. The rewrite and the deletion are not. That is the gap the
Phase 4 anchor closes.

## What went wrong, and the fix

1. **The hash covered only some fields.** An attacker could change unhashed fields
   (the answer, the details) without breaking the chain, and verification did not
   recompute hashes anyway. Fix: `HASHED_FIELDS` covers every recorded field and the
   stored timestamp, and `verify_chain` recomputes each hash. Tests edit each field
   in turn and check the chain breaks (`tests/test_security.py`).
2. **The logging code was copied in two places** and the copies drifted apart. Fix:
   one module, `backend/audit_chain.py`.
3. **Concurrent requests forked the chain.** Fix: the lock, the unique index and the
   retry. `tests/test_audit_concurrency.py` runs many writers in parallel threads,
   once with the lock and once without it (standing in for separate processes,
   which do not share a lock), and checks the chain stays linear.
4. **The log stored raw PII.** Fix: `redact_for_storage` before every write.
5. **Verification stopped at 100 entries.** `GET /audit/verify_chain` checked only the
   oldest 100 by default, so an edit to any later entry was reported as "verified".
   Fix: it checks the whole log unless you pass `limit`, and the answer's `checked`
   says how many entries it covered. Lesson: a check that passes silently on part of
   the data is worse than no check, because people trust it.

## Build it yourself

Add an audit log to your notes API. Tests first:

```python
def test_chain_is_valid_after_writes(log):
    for i in range(5):
        log.append(user="ana", action=f"note-{i}")
    assert log.verify()

def test_editing_any_field_breaks_the_chain(log):
    ...

def test_concurrent_appends_do_not_fork(log):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: log.append(user="ana", action=str(i)), range(200)))
    assert log.verify()

def test_rewrite_is_caught_by_the_anchor(log, anchor):
    ...  # save the head hash to `anchor`, rewrite the chain, verify against it
```

Steps:

1. Build the chain with SHA-256 and `json.dumps(..., sort_keys=True)`.
2. Write the concurrency test **before** adding the lock and the unique index, and
   watch it fail.
3. Add an anchor: after each append, write the head hash to a file the app opens
   only for appending. Then make `verify` compare the chain's head with the last line.
4. Stretch: replace SHA-256 with HMAC-SHA256 and a key held outside the database.
   Who can still rewrite the chain?

## Check yourself

1. Why does each entry include the previous entry's hash, instead of hashing each
   entry on its own?
2. An attacker with write access to the database changes a blocked request into an
   allowed one. Under what condition does `verify_chain` still say valid?
3. Why is the unique index needed when there is already a lock?
4. Why does the retry wait a random time rather than a fixed one?
5. How would you reconcile "forget me" with a log that must never change?
   (Hint: what if the log never contained the data in the first place?)

## Go deeper

- [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- [NIST SP 800-92: Guide to Computer Security Log Management](https://csrc.nist.gov/pubs/sp/800/92/final)
- [AWS CloudTrail log file integrity validation](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html):
  a production design with chained, signed digest files
- [RFC 9162: Certificate Transparency 2.0](https://datatracker.ietf.org/doc/html/rfc9162),
  for Merkle trees, the next step after a chain

Next: [9. LLMs and agents](09-llms-and-agents.md)
