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


def test_list_layers(tmp_path):
    # Create fake job outputs
    job_dir = tmp_path / "jobs" / "job1"
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    r = client.get(f"/api/jobs/{job_id}/layers", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    layers = r.json()
    assert isinstance(layers, list)
    assert "prospectivity" in layers
