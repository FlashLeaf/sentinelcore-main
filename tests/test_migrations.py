"""The schema is managed by Alembic migrations: a new database is built by them,
a database made before migrations existed is upgraded in place with its data
kept, and the models never drift from the migrations."""
import os
import shutil
import sqlite3
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, inspect

from backend.migrations import upgrade_to_head

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The schema as create_all() made it before migrations (main at dc7997b).
LEGACY_SCHEMA = """
CREATE TABLE users (id INTEGER PRIMARY KEY, user_id VARCHAR(255) NOT NULL,
  hashed_password VARCHAR(255) NOT NULL, role VARCHAR(50) NOT NULL,
  created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, last_active DATETIME, is_active BOOLEAN);
CREATE UNIQUE INDEX ix_users_user_id ON users (user_id);
CREATE INDEX ix_users_id ON users (id);
CREATE TABLE memories (id INTEGER PRIMARY KEY, user_id VARCHAR(255) NOT NULL,
  data_type VARCHAR(50) NOT NULL, content_encrypted BLOB NOT NULL,
  created_at DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, ttl_hours INTEGER NOT NULL,
  policy_tag VARCHAR(100) NOT NULL);
CREATE INDEX ix_memories_user_id ON memories (user_id);
CREATE INDEX ix_memories_id ON memories (id);
CREATE TABLE audit_logs (id INTEGER PRIMARY KEY, user_id VARCHAR(255) NOT NULL,
  timestamp DATETIME DEFAULT (CURRENT_TIMESTAMP) NOT NULL, request_type VARCHAR(50) NOT NULL,
  prompt TEXT, response TEXT, policy_applied VARCHAR(100) NOT NULL, redactions_made TEXT,
  policy_violations TEXT, details TEXT, success BOOLEAN, log_hash VARCHAR(64), prev_hash VARCHAR(64));
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);
CREATE INDEX ix_audit_logs_id ON audit_logs (id);
"""


def _legacy_db(path, audit_rows):
    con = sqlite3.connect(path)
    con.executescript(LEGACY_SCHEMA)
    con.execute("INSERT INTO users (user_id, hashed_password, role) VALUES ('alice', 'x', 'user')")
    for prev, log_hash in audit_rows:
        con.execute("INSERT INTO audit_logs (user_id, request_type, policy_applied, prev_hash, log_hash)"
                    " VALUES ('alice', 'infer', 'default', ?, ?)", (prev, log_hash))
    con.commit()
    con.close()


def _inspect(url, fn):
    engine = create_engine(url)
    try:
        return fn(inspect(engine))
    finally:
        engine.dispose()


def _unique_indexes(url, table):
    return _inspect(url, lambda i: {tuple(x["column_names"]) for x in i.get_indexes(table) if x["unique"]})


def test_new_database_is_built_by_the_migrations(tmp_path):
    url = f"sqlite:///{tmp_path / 'new.db'}"
    upgrade_to_head(url)
    tables = set(_inspect(url, lambda i: i.get_table_names()))
    assert {"users", "memories", "audit_logs", "encryption_key_check", "alembic_version"} <= tables
    assert ("prev_hash",) in _unique_indexes(url, "audit_logs")


def test_pre_migration_database_is_upgraded_and_keeps_its_data(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path, [("genesis", "h1"), ("h1", "h2")])
    url = f"sqlite:///{path}"
    upgrade_to_head(url)
    upgrade_to_head(url)  # running again changes nothing
    con = sqlite3.connect(path)
    assert con.execute("SELECT user_id FROM users").fetchall() == [("alice",)]
    assert con.execute("SELECT count(*) FROM audit_logs").fetchone() == (2,)
    con.close()
    assert "encryption_key_check" in _inspect(url, lambda i: i.get_table_names())
    assert ("prev_hash",) in _unique_indexes(url, "audit_logs")


def test_forked_audit_log_stops_the_upgrade_with_a_clear_message(tmp_path):
    path = tmp_path / "forked.db"
    _legacy_db(path, [("genesis", "h1"), ("h1", "h2"), ("h1", "h3")])
    with pytest.raises(RuntimeError, match="forked"):
        upgrade_to_head(f"sqlite:///{path}")


def test_models_match_the_migrations(tmp_path):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from backend.models import Base
    url = f"sqlite:///{tmp_path / 'drift.db'}"
    upgrade_to_head(url)
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == [], f"models and migrations differ; add a migration: {diff}"


def test_alembic_command_finds_the_app(tmp_path):
    """The `alembic` command the docs use (not only `python -m alembic`) can import
    the app's models, from any directory, even with a space in the path."""
    alembic = shutil.which("alembic", path=os.path.dirname(sys.executable))
    if alembic is None:
        pytest.skip("no alembic command installed next to this Python")
    checkout = tmp_path / "my projects" / "sentinelcore"
    shutil.copytree(os.path.join(REPO_ROOT, "backend"), checkout / "backend",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(REPO_ROOT, "alembic.ini"), checkout)
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'cli.db'}"}

    def alembic_run(*args):
        return subprocess.run([alembic, "-c", str(checkout / "alembic.ini"), *args],
                              cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)

    upgrade = alembic_run("upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr
    assert "(head)" in alembic_run("current").stdout
