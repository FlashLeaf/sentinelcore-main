"""The encryption key must survive restarts, and a missing or wrong key must stop
startup instead of silently hiding data.

Each test runs the app in fresh Python processes (a real restart) that share one
database and one .env file, and talks to it only through the HTTP API.
"""
import base64
import json
import os
import stat
import subprocess
import sys
import textwrap

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Runs inside the child process: start the app (lifespan included), then run the
# HTTP steps given in STEPS and print one JSON result line.
CHILD = textwrap.dedent("""
    import json, os, sys
    steps = json.loads(os.environ["STEPS"])
    from fastapi.testclient import TestClient
    from backend.main import app
    out = {}
    with TestClient(app) as c:
        def login(uid, pw):
            r = c.post("/auth/token", data={"username": uid, "password": pw})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        def admin():
            from backend.auth.bootstrap import create_admin
            from backend.database import SessionLocal
            db = SessionLocal(); create_admin(db, "ops", "pw-123456"); db.close()
            return login("ops", "pw-123456")
        for step in steps:
            if step == "store":
                c.post("/auth/register", json={"user_id": "alice", "password": "pw-123456"})
                c.post("/store_memory", json={"content": "kept across restarts"},
                       headers=login("alice", "pw-123456"))
            elif step == "read":
                r = c.get("/get_memories/alice", headers=login("alice", "pw-123456"))
                out["memories"] = [m["content"] for m in r.json()["memories"]]
            elif step == "rotate":
                out["rotate"] = c.post("/crypto/rotate_key", headers=admin()).status_code
            elif step in ("rotate_and_die_before_commit", "rotate_and_die_after_commit"):
                # Kill the process at the rotation's database commit, as a power
                # cut or an out-of-memory kill would: no cleanup code runs.
                from sqlalchemy.orm import Session
                headers, real_commit = admin(), Session.commit
                def commit(self):
                    if step == "rotate_and_die_after_commit":
                        real_commit(self)
                    os._exit(3)
                Session.commit = commit
                c.post("/crypto/rotate_key", headers=headers)
            elif step == "rotate_but_disk_fills_after_commit":
                # Every file write fails from the moment the commit is done.
                from sqlalchemy.orm import Session
                headers, real_commit, real_replace = admin(), Session.commit, os.replace
                committed = []
                def commit(self):
                    real_commit(self); committed.append(True)
                def replace(src, dst):
                    if committed:
                        raise OSError(28, "No space left on device")
                    real_replace(src, dst)
                Session.commit, os.replace = commit, replace
                out["rotate"] = c.post("/crypto/rotate_key", headers=headers).status_code
                Session.commit, os.replace = real_commit, real_replace
    print("RESULT " + json.dumps(out))
""")


TEST_SECRET = base64.urlsafe_b64encode(os.urandom(48)).decode()


def new_key():
    return base64.b64encode(os.urandom(32)).decode()


@pytest.fixture
def deployment(tmp_path):
    """A database and .env file shared by every process start in one test."""
    return {"db": tmp_path / "app.db", "env": tmp_path / ".env"}


def start(deployment, env_text, steps):
    """Start the app in a new process with the given .env contents."""
    deployment["env"].write_text(env_text)
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_ENCRYPTION_KEY"}
    env.update({
        "SECRET_KEY": TEST_SECRET,  # these tests are about the encryption key only
        "SENTINELCORE_ENV_FILE": str(deployment["env"]),
        "DATABASE_URL": f"sqlite:///{deployment['db']}",
        "STEPS": json.dumps(steps),
        "PYTHONPATH": REPO_ROOT,
    })
    proc = subprocess.run([sys.executable, "-c", CHILD], cwd=REPO_ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    results = [line for line in proc.stdout.splitlines() if line.startswith("RESULT ")]
    return proc, (json.loads(results[-1][7:]) if results else None)


def test_data_is_readable_after_a_restart(deployment):
    key = new_key()
    proc, _ = start(deployment, f"DATABASE_ENCRYPTION_KEY={key}\n", ["store"])
    assert proc.returncode == 0, proc.stderr

    proc, out = start(deployment, f"DATABASE_ENCRYPTION_KEY={key}\n", ["read"])
    assert proc.returncode == 0, proc.stderr
    assert out["memories"] == ["kept across restarts"]


def test_startup_fails_without_a_key(deployment):
    proc, out = start(deployment, "SECRET_KEY=x\n", ["read"])
    assert proc.returncode != 0
    assert out is None
    assert "DATABASE_ENCRYPTION_KEY" in proc.stderr
    assert "generate_key.py" in proc.stderr


@pytest.mark.parametrize("bad_key", [
    "your-32-byte-base64-encoded-key-here",           # the .env.example placeholder
    base64.b64encode(os.urandom(16)).decode(),        # valid base64, wrong length
])
def test_startup_fails_with_an_invalid_key(deployment, bad_key):
    proc, out = start(deployment, f"DATABASE_ENCRYPTION_KEY={bad_key}\n", ["read"])
    assert proc.returncode != 0
    assert out is None
    assert "DATABASE_ENCRYPTION_KEY" in proc.stderr


def test_startup_fails_with_an_invalid_pending_key(deployment):
    env_text = f"DATABASE_ENCRYPTION_KEY={new_key()}\nDATABASE_ENCRYPTION_KEY_PENDING=not-a-key\n"
    proc, out = start(deployment, env_text, ["read"])
    assert proc.returncode != 0
    assert out is None
    assert "DATABASE_ENCRYPTION_KEY_PENDING is not a valid key" in proc.stderr


def test_startup_fails_when_the_key_does_not_match_the_database(deployment):
    proc, _ = start(deployment, f"DATABASE_ENCRYPTION_KEY={new_key()}\n", ["store"])
    assert proc.returncode == 0, proc.stderr

    proc, out = start(deployment, f"DATABASE_ENCRYPTION_KEY={new_key()}\n", ["read"])
    assert proc.returncode != 0
    assert out is None
    assert "does not match" in proc.stderr


def test_rotated_key_works_after_a_restart(deployment):
    proc, out = start(deployment, f"DATABASE_ENCRYPTION_KEY={new_key()}\n", ["store", "rotate"])
    assert proc.returncode == 0, proc.stderr
    assert out["rotate"] == 200

    # Restart with the .env exactly as rotation left it.
    rotated_env = deployment["env"].read_text()
    proc, out = start(deployment, rotated_env, ["read"])
    assert proc.returncode == 0, proc.stderr
    assert out["memories"] == ["kept across restarts"]


def restart_with_env_as_left(deployment):
    """Start again with the .env file exactly as the last process left it."""
    return start(deployment, deployment["env"].read_text(), ["read"])


def test_dying_right_after_the_rotation_commit_keeps_the_data_readable(deployment):
    # The data is now encrypted with the new key, so the new key must be on disk.
    original = new_key()
    proc, _ = start(deployment, f"DATABASE_ENCRYPTION_KEY={original}\n",
                    ["store", "rotate_and_die_after_commit"])
    assert proc.returncode == 3, proc.stderr   # it died at the commit

    proc, out = restart_with_env_as_left(deployment)
    assert proc.returncode == 0, proc.stderr
    assert out["memories"] == ["kept across restarts"]
    assert key_in(deployment["env"]) != original
    assert "PENDING" not in deployment["env"].read_text()


def test_dying_right_before_the_rotation_commit_keeps_the_old_key(deployment):
    # The data is still encrypted with the old key, so .env must keep the old key.
    original = new_key()
    proc, _ = start(deployment, f"DATABASE_ENCRYPTION_KEY={original}\n",
                    ["store", "rotate_and_die_before_commit"])
    assert proc.returncode == 3, proc.stderr

    proc, out = restart_with_env_as_left(deployment)
    assert proc.returncode == 0, proc.stderr
    assert out["memories"] == ["kept across restarts"]
    assert key_in(deployment["env"]) == original
    assert "PENDING" not in deployment["env"].read_text()


def test_a_rotation_after_an_unfinished_one_keeps_the_data_readable(deployment):
    # The first rotation commits but cannot finish updating .env (full disk). The
    # second dies before its commit, so the data needs the first rotation's key.
    proc, _ = start(deployment, f"DATABASE_ENCRYPTION_KEY={new_key()}\n",
                    ["store", "rotate_but_disk_fills_after_commit", "rotate_and_die_before_commit"])
    assert proc.returncode == 3, proc.stderr

    proc, out = restart_with_env_as_left(deployment)
    assert proc.returncode == 0, proc.stderr
    assert out["memories"] == ["kept across restarts"]


def run_generate_key(env_file):
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_ENCRYPTION_KEY", "SECRET_KEY")}
    env.update({"SENTINELCORE_ENV_FILE": str(env_file), "PYTHONPATH": REPO_ROOT})
    return subprocess.run([sys.executable, os.path.join(REPO_ROOT, "generate_key.py")],
                          cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=60)


def key_in(env_file):
    keys = [line.split("=", 1)[1] for line in env_file.read_text().splitlines()
            if line.startswith("DATABASE_ENCRYPTION_KEY=")]
    assert len(keys) == 1
    return keys[0]


class TestGenerateKey:
    def test_creates_env_file_with_a_usable_key(self, tmp_path, deployment):
        env_file = tmp_path / ".env"
        assert run_generate_key(env_file).returncode == 0
        assert len(base64.b64decode(key_in(env_file))) == 32

        proc, _ = start(deployment, env_file.read_text(), ["store"])
        assert proc.returncode == 0, proc.stderr

    def test_replaces_the_placeholder_and_keeps_other_settings(self, tmp_path):
        env_file = tmp_path / ".env"
        env_file.write_text("TEE_MODE=simulated\nDATABASE_ENCRYPTION_KEY=your-32-byte-base64-encoded-key-here\n")
        assert run_generate_key(env_file).returncode == 0
        assert "TEE_MODE=simulated" in env_file.read_text()
        assert len(base64.b64decode(key_in(env_file))) == 32

    @pytest.mark.skipif(os.name == "nt", reason="Windows has no Unix permission bits")
    def test_new_env_file_is_readable_only_by_its_owner(self, tmp_path, permissive_umask):
        env_file = tmp_path / ".env"
        assert run_generate_key(env_file).returncode == 0
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600

    @pytest.mark.skipif(os.name == "nt", reason="Windows has no Unix permission bits")
    def test_copied_env_file_becomes_readable_only_by_its_owner(self, tmp_path, permissive_umask):
        env_file = tmp_path / ".env"
        env_file.write_text(open(os.path.join(REPO_ROOT, ".env.example")).read())
        env_file.chmod(0o644)   # as `cp .env.example .env` leaves it: readable by everyone
        assert run_generate_key(env_file).returncode == 0
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600

    def test_never_overwrites_an_existing_key(self, tmp_path):
        env_file = tmp_path / ".env"
        existing = new_key()
        env_file.write_text(f"DATABASE_ENCRYPTION_KEY={existing}\n")
        run_generate_key(env_file)   # may still add a SECRET_KEY
        assert key_in(env_file) == existing
