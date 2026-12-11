"""Create or promote an admin account. Run on the server: python create_admin.py <user_id>"""
import getpass
import sys

from backend.auth.bootstrap import create_admin
from backend.database import SessionLocal, init_db

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python create_admin.py <user_id>")
    password = getpass.getpass("Admin password: ")
    if len(password) < 8:
        sys.exit("password must be at least 8 characters")
    init_db()
    db = SessionLocal()
    try:
        create_admin(db, sys.argv[1], password)
    finally:
        db.close()
    print(f"admin '{sys.argv[1]}' ready")
