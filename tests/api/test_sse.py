from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module, progress as prog
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_sse.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def setup_module():
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = lambda: TestSession()


def teardown_module():
    import os
    test_engine.dispose()
    app.dependency_overrides.pop(deps.get_db, None)
    for fname in ("test_sse.db", "test_sse.db-shm", "test_sse.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


def test_progress_endpoint_returns_sse():
    client = TestClient(app)
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    token = r.json()["access_token"]

    # Create a job with terminal status so SSE closes immediately
    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir="/tmp", status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    # Pre-populate terminal event so generator exits
    prog.push(job_id, "pipeline", "complete")

    with client.stream("GET", f"/api/jobs/{job_id}/progress",
                       headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
    prog.clear(job_id)
