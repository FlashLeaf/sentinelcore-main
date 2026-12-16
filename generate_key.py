"""Create the keys SentinelCore needs and save them to .env.

Run once when setting up: python generate_key.py

- DATABASE_ENCRYPTION_KEY encrypts stored memories. An existing valid key is
  never replaced: data encrypted with it would become unreadable. To change a
  key that is in use, use key rotation (POST /crypto/rotate_key).
- SECRET_KEY signs login tokens. An existing strong secret is kept; a missing,
  placeholder or too-short one is replaced (that only signs everyone out).

Exits 1 if both keys were already valid and nothing was written.
"""
import base64
import binascii
import os
import secrets
import sys

from backend.env_file import ENV_FILE
from backend.memory.crypto import MemoryCrypto

# Kept in step with backend/config.py, which this script must not import: loading
# settings would refuse to run before the keys exist.
MIN_SECRET_LENGTH = 32
KNOWN_SECRETS = {"dev-secret-key-CHANGE-IN-PRODUCTION", "your-secret-key-for-jwt-signing"}


def _is_real_db_key(value: str) -> bool:
    try:
        return len(base64.b64decode(value, validate=True)) == 32
    except (binascii.Error, ValueError):
        return False


def _is_strong_secret(value: str) -> bool:
    return value not in KNOWN_SECRETS and len(value) >= MIN_SECRET_LENGTH


KEYS = [
    ("DATABASE_ENCRYPTION_KEY", _is_real_db_key, MemoryCrypto.generate_key),
    ("SECRET_KEY", _is_strong_secret, lambda: secrets.token_urlsafe(48)),
]


def main() -> int:
    lines = []
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE) as f:
            lines = f.read().splitlines()

    written = []
    for name, is_valid, generate in KEYS:
        prefix = name + "="
        existing = [line[len(prefix):].strip() for line in lines if line.startswith(prefix)]
        if any(is_valid(v) for v in existing):
            continue
        lines = [line for line in lines if not line.startswith(prefix)]
        lines.append(prefix + generate())
        written.append(name)

    if not written:
        print(f"{ENV_FILE} already has a valid DATABASE_ENCRYPTION_KEY and SECRET_KEY. "
              "Not replacing them: data encrypted with the key would become unreadable. "
              "To change the encryption key, rotate it.", file=sys.stderr)
        return 1

    tmp_path = ENV_FILE + ".tmp"
    with open(tmp_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp_path, ENV_FILE)
    print(f"Saved a new {' and '.join(written)} to {ENV_FILE}.\n"
          "Back this file up: without the encryption key, stored data cannot be recovered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
