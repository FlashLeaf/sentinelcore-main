"""Locks an account for a while after repeated failed logins.

Kept in memory, so it is per process and resets on restart; enough for one
server. A shared store (database or Redis) is needed once there are several.
"""
import threading
import time

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60

_failures: dict[str, list[float]] = {}
_lock = threading.Lock()


def _recent(user_id: str, now: float) -> list[float]:
    times = [t for t in _failures.get(user_id, []) if now - t < WINDOW_SECONDS]
    _failures[user_id] = times
    return times


def is_locked(user_id: str) -> bool:
    with _lock:
        return len(_recent(user_id, time.monotonic())) >= MAX_FAILURES


def record_failure(user_id: str) -> None:
    with _lock:
        now = time.monotonic()
        _recent(user_id, now).append(now)


def record_success(user_id: str) -> None:
    with _lock:
        _failures.pop(user_id, None)


def reset() -> None:
    with _lock:
        _failures.clear()
