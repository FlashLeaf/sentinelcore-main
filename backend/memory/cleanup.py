"""Deletes expired memories at startup and then on a fixed schedule."""
import asyncio
from collections.abc import Callable


def delete_expired_now() -> int:
    from backend.database import SessionLocal
    from backend.memory.store import memory_store
    db = SessionLocal()
    try:
        return memory_store.cleanup_expired(db)
    finally:
        db.close()


async def run_periodically(interval_seconds: float, job: Callable[[], object] = delete_expired_now):
    """Run job every interval_seconds, first after one interval, until cancelled.
    A failed run is logged and the schedule carries on."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await asyncio.to_thread(job)
        except Exception as e:
            print(f"Expired-memory cleanup failed: {e}")
