"""Create the database encryption key and save it to .env.

Run once when setting up: python generate_key.py

It never replaces an existing key: data encrypted with that key would become
unreadable. To change a key that is in use, use key rotation (POST /crypto/rotate_key).
"""
import base64
import binascii
import os
import sys

from backend.env_file import ENV_FILE
from backend.memory.crypto import MemoryCrypto

KEY_VAR = "DATABASE_ENCRYPTION_KEY="


def _is_real_key(value: str) -> bool:
    try:
        return len(base64.b64decode(value, validate=True)) == 32
    except (binascii.Error, ValueError):
        return False


def main() -> int:
    lines = []
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE) as f:
            lines = f.read().splitlines()

    existing = [l[len(KEY_VAR):].strip() for l in lines if l.startswith(KEY_VAR)]
    if any(_is_real_key(v) for v in existing):
        print(f"{ENV_FILE} already has a DATABASE_ENCRYPTION_KEY. Not replacing it:\n"
              "data encrypted with it would become unreadable. To change it, rotate it.",
              file=sys.stderr)
        return 1

    lines = [l for l in lines if not l.startswith(KEY_VAR)]
    lines.append(KEY_VAR + MemoryCrypto.generate_key())
    tmp_path = ENV_FILE + ".tmp"
    with open(tmp_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp_path, ENV_FILE)
    print(f"Saved a new DATABASE_ENCRYPTION_KEY to {ENV_FILE}.\n"
          "Back this file up: without the key, stored data cannot be recovered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
