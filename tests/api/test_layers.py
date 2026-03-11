import numpy as np
import pytest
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


def test_layer_path_file_not_found_raises_404(tmp_path):
    """_layer_path raises 404 when layer file doesn't exist on disk (line 133)."""
    job_id, job_dir = _make_job(tmp_path, "jl3")
    # known layer 'prospectivity' but no .tif file created
    client, hdr = _get_client_and_token()
    r = client.get(f"/api/tiles/{job_id}/prospectivity/5/10/12.png", headers=hdr)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# quality 404 for missing job_id
# ---------------------------------------------------------------------------

def test_quality_missing_job(tmp_path):
    """quality endpoint returns 404 when job_id not found (line 161)."""
    client, hdr = _get_client_and_token()
    r = client.get("/api/jobs/no-such-job/quality", headers=hdr)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# targets endpoint
# ---------------------------------------------------------------------------

def test_targets_missing_job(tmp_path):
    """targets endpoint returns 404 for unknown job_id (line 235)."""
    client, hdr = _get_client_and_token()
    r = client.get("/api/jobs/no-such-job/targets", headers=hdr)
    assert r.status_code == 404


def test_targets_gpkg_not_yet_computed(tmp_path):
    """targets endpoint returns 404 when targets.gpkg doesn't exist (line 238)."""
    job_id, job_dir = _make_job(tmp_path, "jt1")
    (job_dir / "outputs").mkdir(parents=True, exist_ok=True)
    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/targets", headers=hdr)
    assert r.status_code == 404


def test_targets_returns_geojson(tmp_path):
    """targets endpoint returns valid GeoJSON with lon/lat fields."""
    import geopandas as gpd
    from shapely.geometry import box

    job_id, job_dir = _make_job(tmp_path, "jt2")
    outputs = job_dir / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)

    gdf = gpd.GeoDataFrame(
        {"score_mean": [0.8], "rank": [1]},
        geometry=[box(700000, -3300000, 700100, -3299900)],
        crs="EPSG:32719",
    )
    gdf.to_file(outputs / "targets.gpkg", driver="GPKG")

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/targets", headers=hdr)
    assert r.status_code == 200
    data = r.json()
    assert data["type"] == "FeatureCollection"


# ---------------------------------------------------------------------------
# PDF download
# ---------------------------------------------------------------------------

def test_pdf_download_missing_job(tmp_path):
    """PDF download returns 404 for unknown job_id (line 257)."""
    client, hdr = _get_client_and_token()
    r = client.get("/api/jobs/no-such-job/download/report.pdf", headers=hdr)
    assert r.status_code == 404


def test_pdf_download_not_generated(tmp_path):
    """PDF download returns 404 when report.pdf not yet generated."""
    job_id, job_dir = _make_job(tmp_path, "jpdf")
    (job_dir / "outputs").mkdir(parents=True, exist_ok=True)
    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/download/report.pdf", headers=hdr)
    assert r.status_code == 404


def test_pdf_download_success(tmp_path):
    """PDF download streams the file when it exists."""
    job_id, job_dir = _make_job(tmp_path, "jpdf2")
    outputs = job_dir / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    (outputs / "report.pdf").write_bytes(b"%PDF-1.4 fake content")

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/download/report.pdf", headers=hdr)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"


# ---------------------------------------------------------------------------
# download export zip
# ---------------------------------------------------------------------------

def test_download_export_missing_job(tmp_path):
    """download_export returns 404 for unknown job_id (line 284)."""
    client, hdr = _get_client_and_token()
    r = client.get("/api/jobs/no-such-job/download/excel", headers=hdr)
    assert r.status_code == 404


def test_download_export_dir_not_found(tmp_path):
    """download_export returns 404 when export dir doesn't exist (line 287)."""
    job_id, job_dir = _make_job(tmp_path, "jdl")
    (job_dir / "outputs").mkdir(parents=True, exist_ok=True)
    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/download/excel", headers=hdr)
    assert r.status_code == 404


def test_download_export_success(tmp_path):
    """download_export streams a ZIP when export dir exists."""
    job_id, job_dir = _make_job(tmp_path, "jdl2")
    export_dir = job_dir / "outputs" / "export" / "excel"
    export_dir.mkdir(parents=True, exist_ok=True)
    (export_dir / "targets.xlsx").write_bytes(b"fake excel")

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/download/excel", headers=hdr)
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# _get_raster_range cache hit and edge cases
# ---------------------------------------------------------------------------

def test_stats_cache_hit(tmp_path):
    """Second call to stats uses cached result (line 76)."""
    job_id, job_dir = _make_job(tmp_path, "jsc")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    client, hdr = _get_client_and_token()
    # Call twice — second call exercises cache branch
    client.get(f"/api/jobs/{job_id}/stats", headers=hdr)
    r = client.get(f"/api/jobs/{job_id}/stats", headers=hdr)
    assert r.status_code == 200


def test_stats_uniform_raster(tmp_path):
    """_get_raster_range adjusts vmax when vmax == vmin (line 85)."""
    job_id, job_dir = _make_job(tmp_path, "jsu")
    out = job_dir / "outputs"
    out.mkdir(parents=True, exist_ok=True)

    # Create a raster with all-same values → percentile 2 == percentile 98
    tif = out / "prospectivity.tif"
    transform = rasterio.transform.from_bounds(-71, -31, -70, -30, 256, 256)
    data = np.full((256, 256), 0.5, dtype=np.float32)
    with rasterio.open(tif, "w", driver="GTiff", height=256, width=256,
                       count=1, dtype=np.float32, crs="EPSG:4326", transform=transform) as dst:
        dst.write(data, 1)

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/stats", headers=hdr)
    assert r.status_code == 200
    data_out = r.json()
    # vmax should be vmin + 1.0 after the adjustment
    assert data_out["prospectivity"]["vmax"] > data_out["prospectivity"]["vmin"]


# ---------------------------------------------------------------------------
# Tile endpoint (lines 199-222) — mock rio_tiler via sys.modules
# ---------------------------------------------------------------------------

def _make_rio_tiler_mocks(tile_side_effect=None, tile_return=None):
    """Return (mock_modules_dict, FakeTileOutsideBounds)."""
    from unittest.mock import MagicMock

    class FakeTileOutsideBounds(Exception):
        pass

    mock_instance = MagicMock()
    mock_instance.__enter__ = MagicMock(return_value=mock_instance)
    mock_instance.__exit__ = MagicMock(return_value=False)
    if tile_side_effect is not None:
        mock_instance.tile.side_effect = tile_side_effect
    if tile_return is not None:
        mock_instance.tile.return_value = tile_return

    mock_cog_class = MagicMock(return_value=mock_instance)
    mock_io = MagicMock()
    mock_io.COGReader = mock_cog_class
    mock_errors = MagicMock()
    mock_errors.TileOutsideBounds = FakeTileOutsideBounds

    mods = {
        "rio_tiler": MagicMock(),
        "rio_tiler.io": mock_io,
        "rio_tiler.errors": mock_errors,
    }
    return mods, FakeTileOutsideBounds


def test_tile_outside_bounds_returns_transparent_png(tmp_path):
    """TileOutsideBounds → returns transparent 1×1 PNG (lines 110, 212)."""
    from unittest.mock import patch

    job_id, job_dir = _make_job(tmp_path, "jtt1")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    mods, FakeTOB = _make_rio_tiler_mocks(tile_side_effect=lambda *a, **kw: (_ for _ in ()).throw(FakeTOB("out")))
    # re-create with correct reference now that class exists
    mods, FakeTOB = _make_rio_tiler_mocks()
    mods["rio_tiler.io"].COGReader.return_value.tile.side_effect = FakeTOB("out of bounds")

    client, hdr = _get_client_and_token()
    with patch.dict("sys.modules", mods):
        r = client.get(f"/api/tiles/{job_id}/prospectivity/15/1/1.png", headers=hdr)

    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"


def test_tile_generic_exception_returns_transparent_png(tmp_path):
    """Generic tile error → returns transparent PNG (lines 213-215)."""
    from unittest.mock import patch

    job_id, job_dir = _make_job(tmp_path, "jtt2")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    mods, _ = _make_rio_tiler_mocks(tile_side_effect=RuntimeError("rendering failed"))

    client, hdr = _get_client_and_token()
    with patch.dict("sys.modules", mods):
        r = client.get(f"/api/tiles/{job_id}/prospectivity/15/1/1.png", headers=hdr)

    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"


def test_tile_success_returns_png(tmp_path):
    """Successful tile render returns image/png (lines 199-222)."""
    from unittest.mock import patch, MagicMock

    job_id, job_dir = _make_job(tmp_path, "jtt3")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    mock_img = MagicMock()
    mock_img.render.return_value = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
    mods, _ = _make_rio_tiler_mocks(tile_return=mock_img)

    client, hdr = _get_client_and_token()
    with patch.dict("sys.modules", mods):
        r = client.get(f"/api/tiles/{job_id}/prospectivity/10/100/200.png", headers=hdr)

    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"


# ---------------------------------------------------------------------------
# _get_raster_range: empty raster returns (0.0, 1.0) (line 81)
# ---------------------------------------------------------------------------

def test_stats_empty_raster(tmp_path):
    """Stats endpoint returns (0.0, 1.0) when raster has no valid pixels (line 81)."""
    job_id, job_dir = _make_job(tmp_path, "jse")
    out = job_dir / "outputs"
    out.mkdir(parents=True, exist_ok=True)

    tif = out / "prospectivity.tif"
    transform = rasterio.transform.from_bounds(-71, -31, -70, -30, 256, 256)
    data = np.full((256, 256), -9999.0, dtype=np.float32)
    with rasterio.open(str(tif), "w", driver="GTiff", height=256, width=256,
                       count=1, dtype=np.float32, crs="EPSG:4326",
                       transform=transform, nodata=-9999.0) as dst:
        dst.write(data, 1)

    client, hdr = _get_client_and_token()
    r = client.get(f"/api/jobs/{job_id}/stats", headers=hdr)
    assert r.status_code == 200
    data_out = r.json()
    assert data_out["prospectivity"]["vmin"] == pytest.approx(0.0)
    assert data_out["prospectivity"]["vmax"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# get_tile: job not found → 404 (line 199)
# ---------------------------------------------------------------------------

def test_tile_job_not_found_returns_404(tmp_path):
    """Tile endpoint returns 404 for unknown job_id (line 199)."""
    client, hdr = _get_client_and_token()
    r = client.get("/api/tiles/no-such-job/prospectivity/5/1/1.png", headers=hdr)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# get_tile: rio-tiler not installed → 503 (lines 205-206)
# ---------------------------------------------------------------------------

def test_tile_rio_tiler_not_installed_returns_503(tmp_path):
    """Tile endpoint returns 503 when rio-tiler is not installed (lines 205-206)."""
    from unittest.mock import patch

    job_id, job_dir = _make_job(tmp_path, "jtt_ni")
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    client, hdr = _get_client_and_token()
    # Setting a sys.modules entry to None causes ImportError on 'from X import Y'
    with patch.dict("sys.modules", {"rio_tiler": None, "rio_tiler.io": None, "rio_tiler.errors": None}):
        r = client.get(f"/api/tiles/{job_id}/prospectivity/5/1/1.png", headers=hdr)

    assert r.status_code == 503
