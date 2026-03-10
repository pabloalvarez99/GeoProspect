"""Coverage tests for geoprospect/api/main.py — startup and health edge cases."""
import threading
from unittest.mock import patch, MagicMock

import pytest


# Helpers -------------------------------------------------------------------

def _make_session_factory(tmp_path, name="test.db"):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from geoprospect.api.database import Base

    db_url = f"sqlite:///{tmp_path}/{name}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


# ---------------------------------------------------------------------------
# create_tables (lines 41-55)
# ---------------------------------------------------------------------------

def test_create_tables_seeds_admin_when_no_users(tmp_path):
    """create_tables seeds admin user when DB is empty (lines 41-55)."""
    from geoprospect.api.models import User
    import geoprospect.api.main as main_mod

    Session = _make_session_factory(tmp_path, "tables.db")

    with patch.object(main_mod, "_schedule_cleanup"), \
         patch.object(main_mod, "engine", Session.kw["bind"]), \
         patch("geoprospect.api.database.SessionLocal", Session):
        main_mod.create_tables()

    with Session() as s:
        users = s.query(User).all()
    assert len(users) >= 1


def test_create_tables_skips_seed_when_users_exist(tmp_path):
    """create_tables does not duplicate admin when user already exists (line 51)."""
    from geoprospect.api.models import User
    from geoprospect.api.auth import hash_password
    import geoprospect.api.main as main_mod

    Session = _make_session_factory(tmp_path, "existing.db")

    with Session() as s:
        s.add(User(username="existing", hashed_password=hash_password("pw")))
        s.commit()

    with patch.object(main_mod, "_schedule_cleanup"), \
         patch.object(main_mod, "engine", Session.kw["bind"]), \
         patch("geoprospect.api.database.SessionLocal", Session):
        main_mod.create_tables()

    with Session() as s:
        count = s.query(User).count()
    assert count == 1  # no duplicates


# ---------------------------------------------------------------------------
# _schedule_cleanup (lines 60-83)
# ---------------------------------------------------------------------------

def _run_cleanup_sync(Session):
    """Run _schedule_cleanup synchronously using a SyncThread shim."""
    import geoprospect.api.main as main_mod

    captured = {}

    class SyncThread:
        def __init__(self, target, daemon=True, **kw):
            captured["target"] = target

        def start(self):
            captured["target"]()

    with patch("threading.Thread", SyncThread), \
         patch("geoprospect.api.database.SessionLocal", Session):
        main_mod._schedule_cleanup()


def test_schedule_cleanup_no_old_jobs(tmp_path):
    """Cleanup runs without error when there are no old jobs (lines 69-83)."""
    Session = _make_session_factory(tmp_path, "clean.db")
    _run_cleanup_sync(Session)


def test_schedule_cleanup_deletes_old_jobs(tmp_path):
    """Cleanup deletes jobs older than max_age_days (lines 73-79)."""
    from geoprospect.api.models import Job
    from datetime import datetime, timedelta, timezone

    Session = _make_session_factory(tmp_path, "old.db")

    with Session() as s:
        old_job = Job(name="old", config="{}", data_dir=str(tmp_path / "old_data"))
        old_job.created_at = datetime.now(timezone.utc) - timedelta(days=40)
        s.add(old_job)
        s.commit()

    with patch.dict("os.environ", {"JOB_MAX_AGE_DAYS": "30"}):
        _run_cleanup_sync(Session)

    with Session() as s:
        remaining = s.query(Job).count()
    assert remaining == 0


def test_schedule_cleanup_exception_caught(tmp_path):
    """Cleanup exception is caught and logged; no crash (lines 80-81)."""
    import geoprospect.api.main as main_mod

    class FailingSession:
        def __enter__(self):
            raise RuntimeError("DB exploded")

        def __exit__(self, *args):
            return False

        def __call__(self):
            return self

    _run_cleanup_sync(FailingSession())  # must not raise


# ---------------------------------------------------------------------------
# /api/health — DB unavailable path (lines 94-95)
# ---------------------------------------------------------------------------

def test_health_db_unavailable(client):
    """Health endpoint returns ok even when DB raises (lines 94-95)."""

    class BrokenSession:
        def __enter__(self):
            raise RuntimeError("DB down")

        def __exit__(self, *args):
            return False

        def __call__(self):
            return self

    with patch("geoprospect.api.database.SessionLocal", BrokenSession()):
        r = client.get("/api/health")

    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "jobs" not in data
