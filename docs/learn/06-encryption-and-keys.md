# 6. Encryption and keys

## Why it matters here

Memories are the most sensitive data SentinelCore holds: what users told the
assistant. If someone copies the database file, encryption is the last line of
defence. But encryption does not make a secret disappear; it turns a big secret
(the data) into a small one (the key). Most real failures are about the key:
where it lives, who can read it, and what happens when it changes.

## The idea

### Symmetric encryption and AES-GCM

**Symmetric** encryption uses one key to encrypt and decrypt. AES is the standard
cipher; AES-256 uses a 32-byte key. A cipher alone encrypts one 16-byte block, so
it is used in a **mode**. SentinelCore uses **GCM**, which gives two things:

- **Confidentiality.** Without the key, the ciphertext reveals nothing but its length.
- **Integrity.** GCM adds a 16-byte **tag**. If one bit of the ciphertext changes,
  or the key is wrong, decryption fails with an error instead of returning garbage.

This kind of mode is called **authenticated encryption** (AEAD). Never use a mode
without integrity for stored data: an attacker could flip bits in it unnoticed.

### Nonces

GCM needs a **nonce** (number used once): 12 bytes that must never repeat with the
same key. Reusing one is a disaster: it leaks the relation between the two
plaintexts and lets an attacker forge tags. SentinelCore makes a fresh random nonce
for every encryption and stores it in front of the ciphertext. That is safe up to
about 4 billion (2^32) encryptions per key, the limit NIST sets for random nonces.

Because the nonce is new each time, encrypting the same text twice gives two
different outputs. That is a feature: an attacker cannot tell that two memories
say the same thing.

### Associated data

AEAD can also authenticate **associated data**: bytes that are not encrypted but
must match at decryption. Passing the owner's user ID as associated data ties a
ciphertext to that user; moved to another user's row, it no longer decrypts.
SentinelCore does not do this yet (see Known gaps).

### Key management

Questions to ask of any encrypted system:

| Question | Answer here today |
|---|---|
| Where is the key? | `DATABASE_ENCRYPTION_KEY` in `.env`, next to the app |
| Who can read it? | Whoever can read that file (only its owner, once `generate_key.py` has run) or the process memory |
| What if it is lost? | Every memory is gone for good |
| What if it is wrong? | The server refuses to start (key check) |
| How is it changed? | `POST /crypto/rotate_key`, admin only |

### Changing a key without losing data

Rotation changes two things that cannot be committed together: the data in the
database and the key in `.env`. A crash can stop the process between any two
writes, so their order decides what survives. The rule: **save what the data will
need before the data needs it.**

1. Write the new key to disk next to the old one, and wait until it is really
   there. Operating systems keep recent writes in memory for a while; `fsync`
   waits until they reach the disk, so a power cut cannot undo them.
2. Re-encrypt the data in one database transaction.
3. Remove the old key.

Wherever the process stops, the key the data needs is on disk, and the next start
can tell which one it is by trying both. Databases follow the same rule inside:
a write-ahead log records each change durably before it is applied.

### Envelope encryption (where this is going)

In Phase 3 the key moves to a **key management service** (AWS KMS). The pattern
is **envelope encryption**: each piece of data is encrypted with its own **data
key**, and the data key is encrypted ("wrapped") by a **master key** that never
leaves KMS. You store the wrapped data key next to the data. Benefits:

- The master key cannot be copied; KMS only lets you use it, and logs every use.
- Rotation re-wraps small data keys instead of re-encrypting all the data.
- Access can be cut off in one place, by policy.

### At rest, in transit, in use

Encryption **at rest** protects stored data (this chapter). **In transit** means
TLS between client and server (put SentinelCore behind HTTPS in production).
**In use** means protecting data while it is being processed, which needs a
trusted execution environment (TEE). SentinelCore's TEE is **simulated** and says
so: `is_tee: false`, with no real attestation.

## In the code

**Encrypt and decrypt** (`backend/memory/crypto.py`):

```python
nonce = os.urandom(12)  # 96-bit nonce for GCM
aesgcm = AESGCM(self.master_key)
ciphertext = aesgcm.encrypt(nonce, plaintext.encode('utf-8'), None)
combined = nonce + ciphertext
```

The stored bytes are `nonce (12) ‖ ciphertext ‖ tag (16)`; the library appends the
tag. The `None` is the associated data. `generate_key()` returns 32 random bytes,
base64-encoded; `generate_key.py` writes one to `.env`, never replaces an
existing key, and leaves the file readable only by its owner.

**The key check** (`backend/memory/key_check.py`). The database holds one row with
the text `sentinelcore-key-check-v1` encrypted under the current key. At startup,
`verify_key_matches_database` decrypts it. If that fails, it raises
`KeyMismatchError` and the server does not start. Without this, a wrong key would
only show up later as missing data.

**Rotation** (`backend/api/crypto.py`, `rotate_key`):

1. Refuse (409) if there is no `.env`, or if the key is set in the process
   environment, which would override `.env` at the next start.
2. Decrypt **every** memory with the old key. If one fails, stop: nothing has
   changed yet.
3. Save the new key in `.env` as `DATABASE_ENCRYPTION_KEY_PENDING`, next to the
   old key. No data needs it yet.
4. Re-encrypt everything with the new key, update the key check, `db.commit()`,
   and switch the running process to the new key.
5. Make the new key `DATABASE_ENCRYPTION_KEY` and drop the pending line. The key
   is never returned to the caller.

Every `.env` change goes through `update_env_file` (`backend/env_file.py`): write
a temporary file, `fsync` it, `os.replace` it over the old one, then `fsync` the
directory so the rename itself is on disk. The file is never half-written, and
each step is on disk before the next one starts. The temporary file starts out
readable only by its owner and takes the old file's permissions before any key
goes into it.

**Recovery** (`settle_pending_key` in `backend/memory/key_check.py`). If the
process stops between steps 3 and 5, `.env` holds both keys. At the next start
the key check is tried with each. If the old key opens the database, the commit
never happened and the pending key is dropped; if the new key does, it becomes
`DATABASE_ENCRYPTION_KEY`. The same check runs when `db.commit()` raises,
because a network database such as PostgreSQL can commit and then lose the
connection before it confirms. If only step 5 fails, the response carries a
`warning` and the next start finishes the job.

## Try it

Run this from the repository root:

```bash
python - <<'EOF'
from cryptography.exceptions import InvalidTag
from backend.memory.crypto import MemoryCrypto

c = MemoryCrypto(MemoryCrypto.generate_key())
a, _ = c.encrypt("meet at 5")
b, _ = c.encrypt("meet at 5")
print(a != b, len(a))          # True 37: 12 nonce + 9 text + 16 tag
print(c.decrypt(a))

tampered = a[:-1] + bytes([a[-1] ^ 1])
try:
    c.decrypt(tampered)
except InvalidTag:
    print("tampering detected")

try:
    MemoryCrypto(MemoryCrypto.generate_key()).decrypt(a)
except InvalidTag:
    print("wrong key detected")
EOF
```

Then see the key check work: copy `.env` to `.env.bak`, replace
`DATABASE_ENCRYPTION_KEY` with a new value from
`python -c "from backend.memory.crypto import MemoryCrypto as M; print(M.generate_key())"`,
and start the server. It refuses and explains why. Restore `.env.bak`.

## What went wrong, and the fix

1. **A missing key was replaced silently.** With no key set, the server made a
   random one at every start, so everything stored before a restart became
   unreadable and quietly vanished from results. Fix: the key is required and
   validated, and the key check stops the server on a wrong key.
   `tests/test_encryption_key.py` starts the app in separate processes against
   one database to test restarts with missing, invalid and wrong keys.
2. **Rotation destroyed the data.** It read a field that did not exist,
   re-encrypted nothing, swapped the key anyway, and returned the new key in the
   response. Fix: the five steps above, with tests that memories survive
   rotation and that the response never contains the key.
3. **The app read `.env` from one place and rotation wrote to another.** Fix: one
   location (the repository root, or `SENTINELCORE_ENV_FILE`) for both.
4. **A crash or a failed `.env` write after the commit lost every memory.**
   Rotation committed the re-encrypted data first and wrote the new key to `.env`
   second. If the process died in between, or the write failed (a full disk, a
   read-only file), the only copy of the new key was in memory: after a restart
   the key check failed and the server would not start. Fix: steps 3 to 5 above,
   and recovery at startup. `tests/test_encryption_key.py` kills the process just
   before and just after the commit, then restarts it. `tests/test_security.py`
   makes the `.env` write fail before and after the commit, and makes the commit
   fail, or succeed and still report an error.
5. **Rewriting `.env` loosened its permissions.** Rotation and `generate_key.py`
   wrote the new file with default permissions, usually readable by every user on
   the host, even when `.env` had been made readable only by its owner
   (`chmod 600`). Fix: the new file keeps the old one's permissions, and
   `generate_key.py` makes `.env` readable only by its owner, so the usual setup
   (`cp .env.example .env` gives a file everyone can read) ends up private too.
   Tests check the permissions after rotation and after `generate_key.py`.
6. **A memory written during a rotation became unreadable.** Rotation lists the
   memories, re-encrypts them and only then switches key, and another process kept
   the old key for good. A memory written in between, or by that other process, was
   encrypted with a key nothing used any more, and every later rotation then
   refused to run, because one memory could not be decrypted. Fix: rotation holds
   a lock that every read and write of memories waits for, and a process whose key
   no longer opens the database loads the current one from `.env` first
   (`tests/test_rotation_writers.py`).

## Known gaps

These are real weaknesses in the current code. Each is a good exercise.

1. **Several processes are safe only between writes.** Before each read or write,
   a process checks that its key still opens the database, and loads the new one
   from `.env` if another process rotated it. A write that starts just before
   another process commits its rotation can still use the old key; closing that
   needs a database lock shared by every process. Until then, run a single worker
   while rotating, or move to KMS.
2. **No associated data.** A ciphertext copied into another user's row decrypts
   without error. Passing the user ID as associated data would stop that.
3. **The key sits next to the data.** Whoever can read `.env` and the database
   can read every memory. Phase 3 moves the master key into KMS.

## Build it yourself

Add encryption to your notes. Tests first:

```python
def test_round_trip():
    c = Crypto(Crypto.new_key())
    assert c.decrypt(c.encrypt("hi", owner="ana"), owner="ana") == "hi"

def test_same_text_encrypts_differently():
    c = Crypto(Crypto.new_key())
    assert c.encrypt("hi", owner="ana") != c.encrypt("hi", owner="ana")

def test_tampering_is_detected():
    ...

def test_ciphertext_cannot_move_to_another_owner():
    c = Crypto(Crypto.new_key())
    blob = c.encrypt("hi", owner="ana")
    with pytest.raises(InvalidTag):
        c.decrypt(blob, owner="bob")
```

Then:

1. Implement `Crypto` with `AESGCM`, using `owner.encode()` as associated data.
2. Store only ciphertext in the database, and check by hand that the text is
   unreadable there.
3. Add a key check row and a test that starting with a wrong key fails.
4. Write rotation, then write a test that makes the key-file write fail after
   the commit. Watch your data become unreadable. Then make the test pass: save
   the new key before committing, and at startup keep whichever key opens the
   data. SentinelCore fixed the same bug this way (What went wrong, item 4).

## Check yourself

1. What does the GCM tag protect against that encryption alone does not?
2. Why must a nonce never repeat under one key, and how does this code avoid it?
3. Why does rotation decrypt every memory before changing anything?
4. Walk through what happens if the power fails right after `db.commit()` in
   `rotate_key`. Which key is in `.env`, and which key encrypted the data?
5. Step 3 also writes the current key to `.env`. When is that not already the
   key in `.env`, and what would be lost without it?
6. Why does the temporary `.env` start out readable only by its owner, instead of
   getting its final permissions after the keys are written?
7. How does envelope encryption make rotation cheaper?

## Go deeper

- [cryptography: AEAD (AESGCM)](https://cryptography.io/en/latest/hazmat/primitives/aead/)
- [NIST SP 800-38D: GCM](https://csrc.nist.gov/pubs/sp/800/38/d/final), section 8 on nonce limits
- [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
- [OWASP Key Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)
- [AWS KMS concepts: envelope encryption](https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html#enveloping)

Next: [7. Policies and PII](07-policies-and-pii.md)
