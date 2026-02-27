"""Shared fixtures for API tests."""
import pytest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from geoprospect.api.database import Base
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module
from geoprospect.api.main import app
import geoprospect.api.deps as deps
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Stub run_job for HTTP-layer tests (autouse keeps pipeline out of API tests)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def stub_run_job():
    """Replace the background pipeline worker with a no-op in all API tests.

    The worker calls SessionLocal() directly (bypassing the test DB override),
    which would fail in tests because the production DB has no tables.
    The worker is integration-tested separately; here we only care about
    HTTP layer behaviour.
    """
    with patch("geoprospect.api.worker.run_job", return_value=None):
        yield


# ---------------------------------------------------------------------------
# Shared in-memory DB for worker unit tests and workflow integration tests
# ---------------------------------------------------------------------------

_WORKER_TEST_DB_URL = "sqlite:///./test_worker_shared.db"
_worker_engine = None
_WorkerSession = None


def _get_worker_engine():
    global _worker_engine, _WorkerSession
    if _worker_engine is None:
        _worker_engine = create_engine(
            _WORKER_TEST_DB_URL, connect_args={"check_same_thread": False}
        )
        _WorkerSession = sessionmaker(bind=_worker_engine)
        Base.metadata.drop_all(_worker_engine)
        Base.metadata.create_all(_worker_engine)
        with _WorkerSession() as s:
            s.add(User(username="testuser", hashed_password=auth_module.hash_password("testpass")))
            s.commit()
    # Always reassert the override — other test modules may have cleared it.
    # Use a generator so FastAPI calls session.close() after each request;
    # a plain lambda never closes sessions and exhausts the connection pool.
    def _test_db():
        db = _WorkerSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[deps.get_db] = _test_db
    return _worker_engine, _WorkerSession


@pytest.fixture
def db_session():
    """Provide a SQLAlchemy session backed by the shared test DB."""
    _, WorkerSession = _get_worker_engine()
    session = WorkerSession()
    yield session
    session.close()


@pytest.fixture
def client():
    """FastAPI test client wired to the shared test DB."""
    _get_worker_engine()
    return TestClient(app)


@pytest.fixture
def auth_headers(client):
    """Return Authorization headers for the test user."""
    r = client.post("/api/auth/login", data={"username": "testuser", "password": "testpass"})
    assert r.status_code == 200, f"Login failed: {r.text}"
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
