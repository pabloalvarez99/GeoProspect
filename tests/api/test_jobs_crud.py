import json
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_jobs.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)

VALID_CONFIG = {
    "name": "Test Run",
    "tile": "19JCH",
    "date": "2023-10-15",
    "bbox": [-71.0, -31.0, -70.0, -30.0],
    "ndvi_threshold": 0.3,
    "weight_iron": 0.4,
    "weight_clay": 0.35,
    "weight_density": 0.25,
    "score_threshold": 0.65,
    "top_n": 10,
    "min_area_ha": 1.0,
}


def _get_test_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


def setup_module():
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = _get_test_db


def teardown_module():
    import os
    test_engine.dispose()
    app.dependency_overrides.pop(deps.get_db, None)
    for fname in ("test_jobs.db", "test_jobs.db-shm", "test_jobs.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


def get_token():
    client = TestClient(app)
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    return r.json()["access_token"]


def test_create_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending"
    assert "id" in data


def test_list_jobs():
    client = TestClient(app)
    token = get_token()
    r = client.get("/api/jobs", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_get_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    job_id = r.json()["id"]
    r2 = client.get(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200
    assert r2.json()["id"] == job_id


def test_create_job_requires_auth():
    client = TestClient(app)
    r = client.post("/api/jobs", json=VALID_CONFIG)
    assert r.status_code == 401


def test_get_job_not_found():
    client = TestClient(app)
    token = get_token()
    r = client.get("/api/jobs/nonexistent-id", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404


def test_retry_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    job_id = r.json()["id"]
    r2 = client.post(f"/api/jobs/{job_id}/retry", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 201
    data = r2.json()
    assert data["id"] != job_id
    assert "(retry)" in data["name"]


def test_retry_job_not_found():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs/nonexistent-id/retry", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404


def test_delete_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    job_id = r.json()["id"]
    r2 = client.delete(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 204


def test_delete_job_not_found():
    client = TestClient(app)
    token = get_token()
    r = client.delete("/api/jobs/nonexistent-id", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404


def test_retry_job_wrong_owner():
    """retry_job returns 403 when another user owns the job (line 110)."""
    from geoprospect.api.models import User
    from geoprospect.api import auth as auth_module

    # Create a second user directly in DB
    with TestSession() as s:
        if not s.query(User).filter_by(username="geo2").first():
            s.add(User(username="geo2", hashed_password=auth_module.hash_password("secret2")))
            s.commit()

    client = TestClient(app)
    token1 = get_token()  # geo1
    r2 = client.post("/api/auth/login", data={"username": "geo2", "password": "secret2"})
    token2 = r2.json()["access_token"]

    # geo1 creates the job
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token1}"})
    job_id = r.json()["id"]

    # geo2 tries to retry it
    r3 = client.post(f"/api/jobs/{job_id}/retry", headers={"Authorization": f"Bearer {token2}"})
    assert r3.status_code == 403
