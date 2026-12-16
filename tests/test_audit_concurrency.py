"""Concurrent requests must not fork the audit hash chain: two entries pointing
at the same previous entry would make verify_chain() report tampering."""
import threading
from collections import Counter

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.audit_chain import append_audit_log, verify_chain
from backend.models import AuditLog, Base

THREADS = 8
PER_THREAD = 15


@pytest.fixture
def make_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'audit.db'}",
                           connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _wal(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")

    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


def _hammer(make_session):
    start = threading.Barrier(THREADS)
    errors = []

    def worker(n):
        start.wait()
        for i in range(PER_THREAD):
            db = make_session()
            try:
                append_audit_log(db, user_id=f"t{n}", request_type="infer", details=str(i))
            except Exception as e:
                errors.append(repr(e))
            finally:
                db.close()

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return errors


def _check(make_session):
    db = make_session()
    try:
        entries = db.query(AuditLog).all()
        assert len(entries) == THREADS * PER_THREAD
        forks = [h for h, n in Counter(e.prev_hash for e in entries).items() if n > 1]
        assert forks == []
        assert verify_chain(db)["chain_valid"] is True
    finally:
        db.close()


def test_concurrent_appends_keep_one_chain(make_session):
    assert _hammer(make_session) == []
    _check(make_session)


def test_chain_holds_across_processes_without_the_in_process_lock(make_session, monkeypatch):
    """Several server processes do not share the lock: the database constraint
    plus retry must still keep the chain linear."""
    import contextlib

    from backend import audit_chain
    monkeypatch.setattr(audit_chain, "_append_lock", contextlib.nullcontext())
    assert _hammer(make_session) == []
    _check(make_session)
