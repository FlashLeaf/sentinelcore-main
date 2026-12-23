"""A key rotation must not strand memories written while it runs or by another
process that still holds the old key: every memory stays readable afterwards."""
import threading
import time

import pytest


@pytest.fixture
def admin_headers(test_client):
    from backend.auth.bootstrap import create_admin
    from backend.database import SessionLocal
    user_id = f"rot_admin_{time.time_ns()}"
    db = SessionLocal()
    create_admin(db, user_id, "password123")
    db.close()
    token = test_client.post("/auth/token", data={"username": user_id, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def read_back(user_id):
    from backend.database import SessionLocal
    from backend.memory.store import memory_store
    db = SessionLocal()
    try:
        return [m["content"] for m in memory_store.get_memories(db, user_id)]
    finally:
        db.close()


def store_with(store, user_id, content):
    from backend.database import SessionLocal
    db = SessionLocal()
    try:
        store.store_memory(db, user_id, content, ttl_hours=24)
    finally:
        db.close()


def test_a_memory_stored_while_a_rotation_runs_stays_readable(test_client, admin_headers, monkeypatch):
    from backend.api import crypto as crypto_api
    from backend.memory.store import memory_store

    in_rotation, may_continue = threading.Event(), threading.Event()
    real_update = crypto_api.update_env_file

    def paused_update(path, changes):
        if not in_rotation.is_set():          # the first .env write: memories listed, not yet re-encrypted
            in_rotation.set()
            may_continue.wait(10)
        real_update(path, changes)

    monkeypatch.setattr(crypto_api, "update_env_file", paused_update)
    user_id = f"mid_rotation_{time.time_ns()}"
    rotation = threading.Thread(target=lambda: test_client.post("/crypto/rotate_key", headers=admin_headers))
    rotation.start()
    assert in_rotation.wait(10)
    writer = threading.Thread(target=store_with, args=(memory_store, user_id, "stored mid-rotation"))
    writer.start()
    time.sleep(0.5)                           # without a lock, the writer finishes here, with the old key
    may_continue.set()
    rotation.join(30)
    writer.join(30)

    assert read_back(user_id) == ["stored mid-rotation"]


def test_a_process_holding_the_old_key_does_not_write_with_it(test_client, admin_headers):
    """A second worker keeps the key it started with; after another worker rotates,
    its writes must still be readable."""
    from backend.memory.store import MemoryStore
    other_worker = MemoryStore()               # started before the rotation: old key
    assert test_client.post("/crypto/rotate_key", headers=admin_headers).status_code == 200

    user_id = f"other_worker_{time.time_ns()}"
    store_with(other_worker, user_id, "written by a worker that started earlier")
    assert read_back(user_id) == ["written by a worker that started earlier"]


def test_a_process_holding_the_old_key_can_still_read(test_client, admin_headers):
    from backend.database import SessionLocal
    from backend.memory.store import MemoryStore, memory_store
    user_id = f"reader_{time.time_ns()}"
    store_with(memory_store, user_id, "before the rotation")
    other_worker = MemoryStore()
    assert test_client.post("/crypto/rotate_key", headers=admin_headers).status_code == 200

    db = SessionLocal()
    try:
        assert [m["content"] for m in other_worker.get_memories(db, user_id)] == ["before the rotation"]
    finally:
        db.close()
