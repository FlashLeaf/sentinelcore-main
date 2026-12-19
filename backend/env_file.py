"""Location of the one .env file the app reads and key tools write.

Fixed to the repository root (not the current directory) so the server, key
rotation and generate_key.py always agree. Override with SENTINELCORE_ENV_FILE.
"""
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.getenv("SENTINELCORE_ENV_FILE", os.path.join(REPO_ROOT, ".env"))
