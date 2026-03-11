"""Tests for Sprint 3+4 features: owner isolation, queue, cancel, stats, PDF."""
from __future__ import annotations
import threading
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from fastapi.testclient import TestClient
from shapely.geometry import box
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from geoprospect.api import auth as auth_module
from geoprospect.api.database import Base
from geoprospect.api.main import app
from geoprospect.api.models import Job, User
import geoprospect.api.deps as deps

# ---------------------------------------------------------------------------
# Shared test DB
# ---------------------------------------------------------------------------

test_engine = create_engine(
    "sqlite:///./test_sprint3.db", connect_args={"check_same_thread": False}
)
TestSession = sessionmaker(bind=test_engine)

VALID_CONFIG = {
    "name": "Sprint3 Run",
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
        s.add(User(username="alice", hashed_password=auth_module.hash_password("pass")))
        s.add(User(username="bob", hashed_password=auth_module.hash_password("pass")))
        s.commit()
    app.dependency_overrides[deps.get_db] = _get_test_db


def teardown_module():
    import os
    test_engine.dispose()
    app.dependency_overrides.pop(deps.get_db, None)
    for fname in ("test_sprint3.db", "test_sprint3.db-shm", "test_sprint3.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


def _token(username: str) -> str:
    client = TestClient(app)
    r = client.post("/api/auth/login", data={"username": username, "password": "pass"})
    return r.json()["access_token"]


def _auth(username: str):
    return {"Authorization": f"Bearer {_token(username)}"}


# ---------------------------------------------------------------------------
# Owner isolation
# ---------------------------------------------------------------------------

def test_owner_isolation_list():
    """Alice can't see Bob's jobs."""
    client = TestClient(app)
    # Bob creates a job
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Bob job"}, headers=_auth("bob"))
    assert r.status_code == 201
    # Alice lists — should not include Bob's job
    r2 = client.get("/api/jobs", headers=_auth("alice"))
    assert r2.status_code == 200
    ids = [j["id"] for j in r2.json()]
    assert r.json()["id"] not in ids


def test_owner_isolation_get_403():
    """Alice gets 403 for Bob's job."""
    client = TestClient(app)
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Bob private"}, headers=_auth("bob"))
    job_id = r.json()["id"]
    r2 = client.get(f"/api/jobs/{job_id}", headers=_auth("alice"))
    assert r2.status_code == 403


def test_owner_isolation_delete_403():
    """Alice can't delete Bob's job."""
    client = TestClient(app)
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Bob delete"}, headers=_auth("bob"))
    job_id = r.json()["id"]
    r2 = client.delete(f"/api/jobs/{job_id}", headers=_auth("alice"))
    assert r2.status_code == 403


def test_delete_own_job():
    """Owner can delete their own job."""
    client = TestClient(app)
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Alice delete"}, headers=_auth("alice"))
    job_id = r.json()["id"]
    r2 = client.delete(f"/api/jobs/{job_id}", headers=_auth("alice"))
    assert r2.status_code == 204
    # Confirm gone
    r3 = client.get(f"/api/jobs/{job_id}", headers=_auth("alice"))
    assert r3.status_code == 404


def test_owner_id_set_on_create():
    """owner_id is stored when job is created."""
    client = TestClient(app)
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Owner test"}, headers=_auth("alice"))
    job_id = r.json()["id"]
    with TestSession() as s:
        job = s.get(Job, job_id)
        assert job.owner_id is not None


# ---------------------------------------------------------------------------
# Cancel job (tasks module)
# ---------------------------------------------------------------------------

def test_cancel_unknown_job_returns_false():
    from geoprospect.api.tasks import cancel_job
    assert cancel_job("nonexistent-job-id") is False


def test_cancel_job_sets_event():
    """cancel_job sets the threading.Event for a known job_id."""
    from geoprospect.api import tasks

    event = threading.Event()
    with tasks._lock:
        tasks._cancel_flags["test-cancel-123"] = event

    result = tasks.cancel_job("test-cancel-123")
    assert result is True
    assert event.is_set()

    with tasks._lock:
        tasks._cancel_flags.pop("test-cancel-123", None)


# ---------------------------------------------------------------------------
# Worker cancel helper
# ---------------------------------------------------------------------------

def test_check_cancel_raises_when_set():
    from geoprospect.api.worker import _check_cancel
    event = threading.Event()
    event.set()
    with pytest.raises(InterruptedError):
        _check_cancel(event, "job-abc")


def test_check_cancel_noop_when_not_set():
    from geoprospect.api.worker import _check_cancel
    event = threading.Event()
    _check_cancel(event, "job-abc")  # Should not raise


def test_check_cancel_noop_when_none():
    from geoprospect.api.worker import _check_cancel
    _check_cancel(None, "job-abc")  # Should not raise


# ---------------------------------------------------------------------------
# Stats endpoint
# ---------------------------------------------------------------------------

def _make_tif(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(-71, -31, -70, -30, 256, 256)
    data = np.random.rand(256, 256).astype(np.float32)
    with rasterio.open(
        path, "w", driver="GTiff", height=256, width=256,
        count=1, dtype=np.float32, crs="EPSG:4326", transform=transform
    ) as dst:
        dst.write(data, 1)


def _create_job_with_outputs(tmp_path: Path, username: str) -> tuple[str, TestClient]:
    client = TestClient(app)
    r = client.post("/api/jobs", json={**VALID_CONFIG, "name": "Stats Test"}, headers=_auth(username))
    job_id = r.json()["id"]
    # Patch data_dir to tmp_path
    with TestSession() as s:
        job = s.get(Job, job_id)
        job.data_dir = str(tmp_path)
        s.commit()
    return job_id, client


def test_stats_endpoint_returns_layers(tmp_path):
    job_id, client = _create_job_with_outputs(tmp_path, "alice")
    out = tmp_path / "outputs"
    _make_tif(out / "prospectivity.tif")
    _make_tif(out / "indices" / "ndvi.tif")

    r = client.get(f"/api/jobs/{job_id}/stats", headers=_auth("alice"))
    assert r.status_code == 200
    data = r.json()
    assert "prospectivity" in data
    assert "vmin" in data["prospectivity"]
    assert "vmax" in data["prospectivity"]
    assert data["prospectivity"]["vmax"] >= data["prospectivity"]["vmin"]
    assert "ndvi" in data


def test_stats_endpoint_missing_job():
    client = TestClient(app)
    r = client.get("/api/jobs/nonexistent/stats", headers=_auth("alice"))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# PDF download endpoint
# ---------------------------------------------------------------------------

def test_pdf_download_404_when_missing(tmp_path):
    job_id, client = _create_job_with_outputs(tmp_path, "alice")
    r = client.get(f"/api/jobs/{job_id}/download/report.pdf", headers=_auth("alice"))
    assert r.status_code == 404


def test_pdf_download_200_when_present(tmp_path):
    job_id, client = _create_job_with_outputs(tmp_path, "alice")
    pdf_path = tmp_path / "outputs" / "report.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    r = client.get(f"/api/jobs/{job_id}/download/report.pdf", headers=_auth("alice"))
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"


# ---------------------------------------------------------------------------
# PDF report generation (unit test)
# ---------------------------------------------------------------------------

def test_build_executive_report(tmp_path):
    from geoprospect.reporting.pdf_report import build_executive_report

    geoms = [box(-71, -31, -70.9, -30.9), box(-70.9, -30.9, -70.8, -30.8)]
    gdf = gpd.GeoDataFrame(
        {
            "rank": [1, 2],
            "score_mean": [0.8, 0.7],
            "score_max": [0.9, 0.75],
            "area_ha": [5.0, 3.0],
            "x_centroid": [316000.0, 317000.0],
            "y_centroid": [6700000.0, 6701000.0],
        },
        geometry=geoms,
        crs="EPSG:4326",
    )
    stats = {"targets_found": 2, "mean_score": 0.75, "tile": "19JCH", "date": "2023-10-15"}
    out_path = tmp_path / "report.pdf"
    result = build_executive_report(out_path, "Test Project", gdf, stats)
    assert result == out_path
    assert out_path.exists()
    assert out_path.stat().st_size > 1000  # Non-trivial PDF


def test_build_executive_report_empty_targets(tmp_path):
    from geoprospect.reporting.pdf_report import build_executive_report

    gdf = gpd.GeoDataFrame({"rank": [], "score_mean": [], "score_max": [], "area_ha": [],
                            "x_centroid": [], "y_centroid": []},
                           geometry=[], crs="EPSG:4326")
    out_path = tmp_path / "empty_report.pdf"
    result = build_executive_report(out_path, "Empty", gdf, {})
    assert out_path.exists()
