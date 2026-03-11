"""Coverage tests for api/routes/progress.py event_generator body and api/deps.py get_db."""
import pytest
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module, progress as prog
import geoprospect.api.deps as deps

_engine = create_engine("sqlite:///./test_progress_cov.db", connect_args={"check_same_thread": False})
_Session = sessionmaker(bind=_engine)


def _get_test_db():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


def setup_module():
    Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)
    with _Session() as s:
        s.add(User(username="pg1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = _get_test_db


def teardown_module():
    import os
    _engine.dispose()
    app.dependency_overrides.pop(deps.get_db, None)
    for f in ("test_progress_cov.db", "test_progress_cov.db-shm", "test_progress_cov.db-wal"):
        try:
            if os.path.exists(f):
                os.remove(f)
        except PermissionError:
            pass


def _token():
    client = TestClient(app)
    return client.post("/api/auth/login", data={"username": "pg1", "password": "secret"}).json()["access_token"]


# ---------------------------------------------------------------------------
# api/deps.py get_db (lines 17-21)
# ---------------------------------------------------------------------------

def test_get_db_yields_session_and_closes():
    """get_db yields a session then closes it (lines 17-21 in deps.py)."""
    mock_db = MagicMock()
    mock_sl = MagicMock(return_value=mock_db)

    with patch("geoprospect.api.deps.SessionLocal", mock_sl):
        gen = deps.get_db()
        db = next(gen)
        assert db is mock_db
        try:
            next(gen)
        except StopIteration:
            pass
    mock_db.close.assert_called_once()


# ---------------------------------------------------------------------------
# progress.py event_generator — inner while loop (lines 32-35)
# ---------------------------------------------------------------------------

def test_progress_stream_yields_pipeline_complete_event():
    """event_generator inner while loop yields event and returns on pipeline complete (lines 32-35)."""
    client = TestClient(app)
    token = _token()

    with _Session() as s:
        job = Job(name="prog1", config="{}", data_dir="/tmp", status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    prog.push(job_id, "pipeline", "complete")

    lines = []
    with client.stream("GET", f"/api/jobs/{job_id}/progress",
                       headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line:
                lines.append(line)

    assert any("complete" in line for line in lines)
    prog.clear(job_id)


# ---------------------------------------------------------------------------
# progress.py event_generator — terminal state check (lines 36-38)
# ---------------------------------------------------------------------------

def test_progress_stream_terminal_state_no_events():
    """Generator yields synthetic terminal event when job is complete but no events (lines 36-38)."""
    client = TestClient(app)
    token = _token()

    with _Session() as s:
        job = Job(name="prog2", config="{}", data_dir="/tmp", status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    # No events pushed — generator uses terminal-state path

    lines = []
    with client.stream("GET", f"/api/jobs/{job_id}/progress",
                       headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line:
                lines.append(line)

    assert any("complete" in line for line in lines)


# ---------------------------------------------------------------------------
# progress.py idx += 1 (line 32) — non-terminal event increments idx
# ---------------------------------------------------------------------------

def test_progress_stream_non_terminal_event_increments_idx():
    """Non-terminal event causes idx += 1 before terminal event exits stream (line 32)."""
    client = TestClient(app)
    token = _token()

    with _Session() as s:
        job = Job(name="prog3", config="{}", data_dir="/tmp", status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    # Push a non-terminal stage event first, then pipeline complete
    prog.push(job_id, "spectral", "running")
    prog.push(job_id, "pipeline", "complete")

    lines = []
    with client.stream("GET", f"/api/jobs/{job_id}/progress",
                       headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line:
                lines.append(line)

    assert any("spectral" in line for line in lines)
    assert any("complete" in line for line in lines)
    prog.clear(job_id)
