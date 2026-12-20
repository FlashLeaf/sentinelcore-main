"""A memory past its TTL can no longer be read by anyone, and expired memories
are deleted automatically without an admin having to call /memory/cleanup."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest


@pytest.fixture(scope="module")
def client(test_client):
    return test_client


@pytest.fixture
def user(client):
    uid = f"exp_{uuid.uuid4().hex[:10]}"
    client.post("/auth/register", json={"user_id": uid, "password": "pw-123456"})
    r = client.post("/auth/token", data={"username": uid, "password": "pw-123456"})
    return uid, {"Authorization": f"Bearer {r.json()['access_token']}"}


def _store_and_expire(client, headers, content):
    """Store a memory, then move its creation time 2 days into the past."""
    from backend.database import SessionLocal
    from backend.models import Memory
    memory_id = client.post("/store_memory", json={"content": content}, headers=headers).json()["memory_id"]
    db = SessionLocal()
    try:
        m = db.get(Memory, memory_id)
        m.created_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=2)
        db.commit()
    finally:
        db.close()
    return memory_id


def _exists(memory_id):
    from backend.database import SessionLocal
    from backend.models import Memory
    db = SessionLocal()
    try:
        return db.get(Memory, memory_id) is not None
    finally:
        db.close()


class TestExpiredMemoriesAreUnreadable:
    def test_include_expired_does_not_reveal_them(self, client, user):
        uid, headers = user
        _store_and_expire(client, headers, "past retention")
        client.post("/store_memory", json={"content": "still fresh"}, headers=headers)
        r = client.get(f"/get_memories/{uid}", params={"include_expired": True}, headers=headers)
        assert r.status_code == 200
        contents = [m["content"] for m in r.json()["memories"]]
        assert contents == ["still fresh"]

    def test_reading_deletes_the_users_expired_memories(self, client, user):
        uid, headers = user
        memory_id = _store_and_expire(client, headers, "past retention")
        client.get(f"/get_memories/{uid}", headers=headers)
        assert not _exists(memory_id)

    def test_chat_history_does_not_show_them(self, client, user):
        uid, headers = user
        _store_and_expire(client, headers, "old chat")
        r = client.get(f"/chat/history/{uid}", headers=headers)
        assert "old chat" not in r.text


def test_startup_deletes_expired_memories(client, user):
    from fastapi.testclient import TestClient

    from backend.main import app
    uid, headers = user
    memory_id = _store_and_expire(client, headers, "past retention")
    with TestClient(app):
        pass
    assert not _exists(memory_id)


def test_cleanup_runs_on_a_schedule():
    import asyncio

    from backend.memory import cleanup

    calls = []

    async def run():
        # Wait for three runs rather than a fixed time: each run starts a worker
        # thread, and a slow CI machine fitted only one into 0.1 seconds.
        task = asyncio.create_task(cleanup.run_periodically(0.01, lambda: calls.append(1)))
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 5
        while len(calls) < 3 and loop.time() < deadline:
            await asyncio.sleep(0.01)
        task.cancel()

    asyncio.run(run())
    assert len(calls) >= 3
