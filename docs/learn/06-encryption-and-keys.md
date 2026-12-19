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
| Who can read it? | Anyone who can read that file or the process memory |
| What if it is lost? | Every memory is gone for good |
| What if it is wrong? | The server refuses to start (key check) |
| How is it changed? | `POST /crypto/rotate_key`, admin only |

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
base64-encoded; `generate_key.py` writes one to `.env` and never replaces an
existing key.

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
3. Re-encrypt everything with a new key, update the key check, `db.commit()`.
4. Write the new key to `.env`: write a temporary file, then `os.replace` it over
   the old one, so the file is never half-written.
5. Switch the running process to the new key. The key is never returned to the
   caller.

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

## Known gaps

These are real weaknesses in the current code. Each is a good exercise.

1. **A failed `.env` write after the commit loses everything.** Between step 3 and
   step 4 the database holds data encrypted under a key that exists only in
   memory. If the process dies there, or the write fails (a full disk, a
   read-only file), the new key is lost, the key check no longer matches the key
   on disk, and the server will not start. This was reproduced with a test that
   makes the write fail. The fix is to make the new key durable **before** the
   data depends on it, for example by writing it as a pending key first, and
   accepting either key at startup until the rotation finishes.
2. **One process only.** The running process switches keys, but a second worker
   process would keep the old one. Run a single worker, or move to KMS.
3. **No associated data.** A ciphertext copied into another user's row decrypts
   without error. Passing the user ID as associated data would stop that.
4. **The key sits next to the data.** Whoever can read `.env` and the database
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
   the commit. Watch your data become unreadable. Then make the test pass by
   saving the new key before committing. This is Known gap 1, fixed in miniature.

## Check yourself

1. What does the GCM tag protect against that encryption alone does not?
2. Why must a nonce never repeat under one key, and how does this code avoid it?
3. Why does rotation decrypt every memory before changing anything?
4. Walk through what happens if the power fails right after `db.commit()` in
   `rotate_key`. Which key is in `.env`, and which key encrypted the data?
5. How does envelope encryption make rotation cheaper?

## Go deeper

- [cryptography: AEAD (AESGCM)](https://cryptography.io/en/latest/hazmat/primitives/aead/)
- [NIST SP 800-38D: GCM](https://csrc.nist.gov/pubs/sp/800/38/d/final), section 8 on nonce limits
- [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
- [OWASP Key Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)
- [AWS KMS concepts: envelope encryption](https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html#enveloping)

Next: [7. Policies and PII](07-policies-and-pii.md)
