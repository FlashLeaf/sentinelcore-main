"""Detect a wrong encryption key at startup instead of losing data silently.

The database stores one value encrypted with the current key. AES-GCM
authenticates on decrypt, so a different key fails loudly here instead of every
memory quietly failing to decrypt later.
"""
from sqlalchemy.orm import Session

from backend.memory.crypto import MemoryCrypto
from backend.models import EncryptionKeyCheck, Memory

CHECK_PLAINTEXT = "sentinelcore-key-check-v1"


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
    check = db.query(EncryptionKeyCheck).first()
    if check is not None:
        try:
            ok = crypto.decrypt(check.ciphertext) == CHECK_PLAINTEXT
        except Exception:
            ok = False
        if not ok:
            raise _mismatch()
        return

    existing = db.query(Memory).first()
    if existing is not None:
        try:
            crypto.decrypt(existing.content_encrypted)
        except Exception:
            raise _mismatch() from None

    set_key_check(db, crypto)
    db.commit()


def set_key_check(db: Session, crypto: MemoryCrypto) -> None:
    """Store the check value for `crypto`'s key. The caller commits, so key
    rotation can update it in the same transaction as the data."""
    ciphertext, _ = crypto.encrypt(CHECK_PLAINTEXT)
    check = db.query(EncryptionKeyCheck).first()
    if check is None:
        db.add(EncryptionKeyCheck(ciphertext=ciphertext))
    else:
        check.ciphertext = ciphertext
