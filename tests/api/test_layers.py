import numpy as np
import rasterio
from rasterio.transform import from_bounds
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_layers.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def make_tif(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(-71, -31, -70, -30, 256, 256)
    data = np.random.rand(256, 256).astype(np.float32)
    with rasterio.open(path, "w", driver="GTiff", height=256, width=256,
                       count=1, dtype=np.float32, crs="EPSG:4326", transform=transform) as dst:
        dst.write(data, 1)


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
    app.dependency_overrides.clear()
    for fname in ("test_layers.db", "test_layers.db-shm", "test_layers.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


def _get_client_and_token():
    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def _make_job(tmp_path, subdir="job_x", config=None):
    job_dir = tmp_path / "jobs" / subdir
    config_str = config or "{}"
    with TestSession() as s:
        job = Job(name="t", config=config_str, data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        return job.id, job_dir


def test_list_layers(tmp_path):
    job_id, job_dir = _make_job(tmp_path, "jl1")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/layers", headers=hdr)
    assert r.status_code == 200
    layers = r.json()
    assert isinstance(layers, list)
    assert "prospectivity" in layers


def test_list_layers_not_found(tmp_path):
    client, hdr = _get_client_and_token()
    r = client.get("/api/jobs/nonexistent-id/layers", headers=hdr)
    assert r.status_code == 404


def test_quality_endpoint(tmp_path):
    import json
    job_id, job_dir = _make_job(tmp_path, "jq1")
    q = {"tile": "19JCH", "date": "2023-10-15", "cloud_coverage_pct": 5.0, "target_count": 3}
    (job_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (job_dir / "outputs" / "quality.json").write_text(json.dumps(q))

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/quality", headers=hdr)
    assert r.status_code == 200
    data = r.json()
    assert data["cloud_coverage_pct"] == 5.0
    assert data["target_count"] == 3


def test_quality_not_found(tmp_path):
    job_id, job_dir = _make_job(tmp_path, "jq2")
    # No quality.json created
    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/quality", headers=hdr)
    assert r.status_code == 404


def test_stats_endpoint(tmp_path):
    job_id, job_dir = _make_job(tmp_path, "js1")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/stats", headers=hdr)
    assert r.status_code == 200
    data = r.json()
    assert "prospectivity" in data
    assert "vmin" in data["prospectivity"]
    assert "vmax" in data["prospectivity"]


def test_layer_path_unknown_layer_raises_404(tmp_path):
    job_id, job_dir = _make_job(tmp_path, "jl2")
    client, hdr = _get_client_and_token()
    # Tile endpoint with unknown layer name
    r = client.get(f"/api/tiles/{job_id}/unknown_layer/5/10/12.png", headers=hdr)
    assert r.status_code == 404
