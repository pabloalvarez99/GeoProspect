import geopandas as gpd
from pathlib import Path
from shapely.geometry import Point
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_targets.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def make_gpkg(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(
        {"rank": [1], "score_mean": [0.8], "score_max": [0.9],
         "area_ha": [5.0], "x_centroid": [700000.0], "y_centroid": [-3300000.0]},
        geometry=[Point(700000, -3300000)], crs="EPSG:32719",
    )
    gdf.to_file(path, driver="GPKG")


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
    for fname in ("test_targets.db", "test_targets.db-shm", "test_targets.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


def test_get_targets(tmp_path):
    job_dir = tmp_path / "jobs" / "j1"
    make_gpkg(job_dir / "outputs" / "targets.gpkg")
    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    r = client.get(f"/api/jobs/{job_id}/targets", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 1


def test_download_export(tmp_path):
    job_dir = tmp_path / "jobs" / "j2"
    export_dir = job_dir / "outputs" / "export" / "excel"
    export_dir.mkdir(parents=True, exist_ok=True)
    (export_dir / "targets.xlsx").write_bytes(b"fake xlsx content")

    with TestSession() as s:
        job = Job(name="t2", config="{}", data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    r = client.get(f"/api/jobs/{job_id}/download/excel", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
