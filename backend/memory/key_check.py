"""Detect a wrong encryption key at startup instead of losing data silently.

The database stores one value encrypted with the current key. AES-GCM
authenticates on decrypt, so a different key fails loudly here instead of every
memory quietly failing to decrypt later.

Key rotation saves its new key in .env as DATABASE_ENCRYPTION_KEY_PENDING before
the data needs it. If a rotation stops part-way, settle_pending_key decides at
the next start which of the two keys the data uses.
"""
from sqlalchemy.orm import Session

from backend.env_file import update_env_file
from backend.memory.crypto import MemoryCrypto
from backend.models import EncryptionKeyCheck, Memory

CHECK_PLAINTEXT = "sentinelcore-key-check-v1"
KEY_NAME = "DATABASE_ENCRYPTION_KEY"
PENDING_KEY_NAME = "DATABASE_ENCRYPTION_KEY_PENDING"


class KeyMismatchError(RuntimeError):
    pass


def _mismatch() -> KeyMismatchError:
    return KeyMismatchError(
        "DATABASE_ENCRYPTION_KEY does not match the key this database was encrypted "
        "with. Restore the original key in .env; with any other key the stored data "
        "cannot be read."
    )


def verify_key_matches_database(db: Session, crypto: MemoryCrypto) -> None:
    """Raise KeyMismatchError unless `crypto` can read this database.

    On first use the check value is created. A database from before this check
    existed is verified against one of its memories first.
    """
    if not key_opens_database(db, crypto):
        raise _mismatch()
    if db.query(EncryptionKeyCheck).first() is None:
        set_key_check(db, crypto)
        db.commit()


def key_opens_database(db: Session, crypto: MemoryCrypto) -> bool:
    """True if `crypto` decrypts the check value, or, in a database from before the
    check existed, one of its memories. An empty database opens with any key."""
    check = db.query(EncryptionKeyCheck).first()
    if check is not None:
        return _decrypt_or_none(crypto, check.ciphertext) == CHECK_PLAINTEXT
    memory = db.query(Memory).first()
    return memory is None or _decrypt_or_none(crypto, memory.content_encrypted) is not None


def _decrypt_or_none(crypto: MemoryCrypto, ciphertext: bytes) -> str | None:
    try:
        return crypto.decrypt(ciphertext)
    except Exception:
        return None


def settle_pending_key(db: Session, env_path: str, current_key: str, pending_key: str) -> str:
    """Finish or undo a key rotation that stopped part-way, and return the key the
    data is encrypted with.

    If the data still opens with the current key, the rotation never committed:
    the pending key is dropped from .env. If it opens with the pending key, the
    rotation committed: the pending key becomes DATABASE_ENCRYPTION_KEY. A key is
    kept only after it has decrypted the data, so .env never loses the key in use.
    """
    if key_opens_database(db, MemoryCrypto(current_key)):
        update_env_file(env_path, {PENDING_KEY_NAME: None})
        return current_key
    if key_opens_database(db, MemoryCrypto(pending_key)):
        update_env_file(env_path, {KEY_NAME: pending_key, PENDING_KEY_NAME: None})
        return pending_key
    raise _mismatch()


def set_key_check(db: Session, crypto: MemoryCrypto) -> None:
    """Store the check value for `crypto`'s key. The caller commits, so key
    rotation can update it in the same transaction as the data."""
    ciphertext, _ = crypto.encrypt(CHECK_PLAINTEXT)
    check = db.query(EncryptionKeyCheck).first()
    if check is None:
        db.add(EncryptionKeyCheck(ciphertext=ciphertext))
    else:
        check.ciphertext = ciphertext
