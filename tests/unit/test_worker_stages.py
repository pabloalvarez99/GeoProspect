"""Tests for geoprospect.api.worker._run_stages internals."""
import json
import pytest
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from pathlib import Path
from unittest.mock import patch, MagicMock
from geoprospect.api.worker import _run_stages, _set_status


MINIMAL_CONFIG = {
    "project": {"name": "t", "crs": "EPSG:32719"},
    "aoi": {"bbox": [-71.5, -31.5, -70.0, -29.5]},
    "sentinel2": {"tile": "19HBB", "date": "2023-01-01", "cloud_cover_max": 20},
    "dem": {"source": "srtm"},
    "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
    "structural": {
        "hillshade_azimuths": [315],
        "canny_sigma": 2.0,
        "canny_low_threshold": 0.1,
        "canny_high_threshold": 0.3,
        "kde_bandwidth": 500.0,
    },
    "prospectivity": {
        "weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
        "score_threshold": 0.65,
    },
    "ranking": {"top_n": 5, "min_area_ha": 1.0},
    "export": {"formats": ["excel"], "output_dir": "outputs"},
    "reporting": {"include_maps": False, "logo_path": None},
}


def _make_b02_tif(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(0, 0, 1, 1, 10, 10)
    with rasterio.open(
        path, "w", driver="GTiff", height=10, width=10,
        count=1, dtype="uint16", crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(np.ones((1, 10, 10), dtype="uint16"))


def test_run_stages_calls_downloader(tmp_path):
    """_run_stages calls Sentinel2Downloader.download_all_bands."""
    band_paths = {b: tmp_path / f"{b}.jp2" for b in ["B02", "B04", "B08", "B11", "B12"]}
    for p in band_paths.values():
        _make_b02_tif(p)

    job = MagicMock()
    job.id = "test-id"

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher") as MockDEM, \
         patch("geoprospect.api.worker.stack_bands") as mock_stack, \
         patch("geoprospect.api.worker.Orchestrator") as MockOrch, \
         patch("geoprospect.api.worker._set_status"), \
         patch("rasterio.open") as mock_rio:

        MockDL.return_value.download_all_bands.return_value = band_paths
        mock_src = MagicMock()
        mock_src.__enter__ = MagicMock(return_value=mock_src)
        mock_src.__exit__ = MagicMock(return_value=False)
        mock_src.height = 10
        mock_src.width = 10
        mock_rio.return_value = mock_src

        _run_stages(job, json.dumps(MINIMAL_CONFIG), str(tmp_path), None)

    MockDL.return_value.download_all_bands.assert_called_once()
    mock_stack.assert_called_once()


def test_run_stages_skips_structural_when_no_dem(tmp_path):
    """If no .hgt files exist, structural stage is skipped."""
    band_paths = {b: tmp_path / f"{b}.jp2" for b in ["B02", "B04", "B08", "B11", "B12"]}
    for p in band_paths.values():
        _make_b02_tif(p)

    job = MagicMock()
    job.id = "test-id"
    run_stage_calls = []

    def capture_run_stage(stage):
        run_stage_calls.append(type(stage).__name__)

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher"), \
         patch("geoprospect.api.worker.stack_bands"), \
         patch("geoprospect.api.worker.Orchestrator") as MockOrch, \
         patch("geoprospect.api.worker._set_status"), \
         patch("rasterio.open") as mock_rio:

        MockDL.return_value.download_all_bands.return_value = band_paths
        mock_src = MagicMock()
        mock_src.__enter__ = MagicMock(return_value=mock_src)
        mock_src.__exit__ = MagicMock(return_value=False)
        mock_src.height = 10
        mock_src.width = 10
        mock_rio.return_value = mock_src

        orch_instance = MockOrch.return_value
        orch_instance.run_stage.side_effect = capture_run_stage

        _run_stages(job, json.dumps(MINIMAL_CONFIG), str(tmp_path), None)

    # StructuralAnalysisStage should NOT be called (no dem dir)
    assert "StructuralAnalysisStage" not in run_stage_calls


def test_run_stages_structural_with_dem(tmp_path):
    """StructuralAnalysisStage is invoked when .hgt files exist (line 140)."""
    band_paths = {b: tmp_path / f"{b}.jp2" for b in ["B02", "B04", "B08"]}
    for p in band_paths.values():
        _make_b02_tif(p)

    # Create a fake DEM .hgt file so dem_files is non-empty
    dem_dir = tmp_path / "raw" / "dem"
    dem_dir.mkdir(parents=True)
    (dem_dir / "tile.hgt").write_bytes(b"\x00" * 100)

    job = MagicMock()
    job.id = "struct-test"
    structural_called = []

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher"), \
         patch("geoprospect.api.worker.stack_bands"), \
         patch("geoprospect.api.worker.Orchestrator") as MockOrch, \
         patch("geoprospect.api.worker._set_status"), \
         patch("geoprospect.api.worker._build_overviews"), \
         patch("rasterio.open") as mock_rio:

        MockDL.return_value.download_all_bands.return_value = band_paths
        mock_src = MagicMock()
        mock_src.__enter__ = MagicMock(return_value=mock_src)
        mock_src.__exit__ = MagicMock(return_value=False)
        mock_rio.return_value = mock_src

        orch_instance = MockOrch.return_value
        from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
        def capture_stage(stage):
            if isinstance(stage, StructuralAnalysisStage):
                structural_called.append(True)
        orch_instance.run_stage.side_effect = capture_stage

        _run_stages(job, json.dumps(MINIMAL_CONFIG), str(tmp_path), None)

    assert structural_called, "StructuralAnalysisStage should have been called with DEM present"


def test_run_stages_gdal_cache_clear_when_available(tmp_path):
    """gdal.VSICurlClearCache() is called when osgeo is available (line 129)."""
    band_paths = {b: tmp_path / f"{b}.jp2" for b in ["B02", "B04"]}
    job = MagicMock()
    job.id = "gdal-test"
    mock_osgeo = MagicMock()

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher"), \
         patch("geoprospect.api.worker.stack_bands"), \
         patch("geoprospect.api.worker.Orchestrator"), \
         patch("geoprospect.api.worker._set_status"), \
         patch("geoprospect.api.worker._build_overviews"), \
         patch("rasterio.open") as mock_rio, \
         patch.dict("sys.modules", {"osgeo": mock_osgeo}):

        MockDL.return_value.download_all_bands.return_value = band_paths
        mock_src = MagicMock()
        mock_src.__enter__ = MagicMock(return_value=mock_src)
        mock_src.__exit__ = MagicMock(return_value=False)
        mock_rio.return_value = mock_src

        _run_stages(job, json.dumps(MINIMAL_CONFIG), str(tmp_path), None)

    mock_osgeo.gdal.VSICurlClearCache.assert_called()


def test_run_stages_export_and_quality_happy_path(tmp_path):
    """Export block and quality.json are written when outputs exist (lines 179-232)."""
    import geopandas as gpd
    from shapely.geometry import box

    interim_dir = tmp_path / "interim"
    out_dir = tmp_path / "outputs"
    interim_dir.mkdir()
    out_dir.mkdir()

    # Create fake band_stack.tif (for cloud coverage calculation)
    band_stack_path = interim_dir / "bands_stack.tif"
    transform = from_bounds(700000, -3300000, 701000, -3299000, 10, 10)
    with rasterio.open(band_stack_path, "w", driver="GTiff", height=10, width=10,
                       count=1, dtype="uint16", crs="EPSG:32719", transform=transform) as dst:
        dst.write(np.ones((1, 10, 10), dtype="uint16") * 500)  # all < 4000 → 0% cloud

    # Create fake targets.gpkg
    gdf = gpd.GeoDataFrame({
        "score_mean": [0.8, 0.7],
        "score_max": [0.9, 0.8],
        "area_ha": [5.0, 3.0],
        "rank": [1, 2],
    }, geometry=[box(700000, -3300000, 700100, -3299900),
                 box(700200, -3300200, 700300, -3300100)], crs="EPSG:32719")
    gdf.to_file(out_dir / "targets.gpkg", driver="GPKG")

    job = MagicMock()
    job.id = "export-test"
    band_paths = {b: tmp_path / f"{b}.jp2" for b in ["B02", "B04"]}

    config = dict(MINIMAL_CONFIG)
    config["export"]["output_dir"] = "outputs"

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher"), \
         patch("geoprospect.api.worker.stack_bands"), \
         patch("geoprospect.api.worker.Orchestrator"), \
         patch("geoprospect.api.worker._set_status"), \
         patch("geoprospect.api.worker._build_overviews"):

        MockDL.return_value.download_all_bands.return_value = band_paths
        _run_stages(job, json.dumps(config), str(tmp_path), None)

    quality_path = out_dir / "quality.json"
    assert quality_path.exists(), "quality.json must be written"
    quality = json.loads(quality_path.read_text())
    assert "tile" in quality
    assert quality.get("target_count") == 2
    assert "cloud_coverage_pct" in quality


def test_run_stages_quality_exception_caught(tmp_path):
    """Quality block exception is caught and logged; no crash (lines 233-234)."""
    out_dir = tmp_path / "outputs"
    out_dir.mkdir()

    # Create a corrupt targets.gpkg so geopandas.read_file raises inside quality block
    (out_dir / "targets.gpkg").write_bytes(b"not a geopackage")

    job = MagicMock()
    job.id = "qual-except"
    band_paths = {"B02": tmp_path / "B02.jp2"}

    config = dict(MINIMAL_CONFIG)
    config["export"]["output_dir"] = "outputs"

    with patch("geoprospect.api.worker.Sentinel2Downloader") as MockDL, \
         patch("geoprospect.api.worker.DEMFetcher"), \
         patch("geoprospect.api.worker.stack_bands"), \
         patch("geoprospect.api.worker.Orchestrator"), \
         patch("geoprospect.api.worker._set_status"), \
         patch("geoprospect.api.worker._build_overviews"):

        MockDL.return_value.download_all_bands.return_value = band_paths
        # Should not raise — exception is caught inside _run_stages
        _run_stages(job, json.dumps(config), str(tmp_path), None)


def test_set_status_updates_db(tmp_path):
    """_set_status opens a new DB session and updates job.status."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from geoprospect.api.database import Base
    from geoprospect.api.models import Job, JobStatus
    import geoprospect.api.models  # noqa

    db_url = f"sqlite:///{tmp_path}/test_set_status.db"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as s:
        job = Job(name="x", config="{}", data_dir=str(tmp_path))
        s.add(job)
        s.commit()
        job_id = job.id

    with patch("geoprospect.api.worker.SessionLocal", Session):
        _set_status(job_id, JobStatus.DOWNLOADING)

    with Session() as s:
        j = s.get(Job, job_id)
        assert j.status == JobStatus.DOWNLOADING


def test_set_status_complete_sets_completed_at(tmp_path):
    """_set_status with COMPLETE sets completed_at timestamp (line 63)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from geoprospect.api.database import Base
    from geoprospect.api.models import Job, JobStatus

    db_url = f"sqlite:///{tmp_path}/test_complete.db"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as s:
        job = Job(name="comp", config="{}", data_dir=str(tmp_path))
        s.add(job)
        s.commit()
        job_id = job.id

    with patch("geoprospect.api.worker.SessionLocal", Session):
        _set_status(job_id, JobStatus.COMPLETE)

    with Session() as s:
        j = s.get(Job, job_id)
        assert j.status == JobStatus.COMPLETE
        assert j.completed_at is not None


# ---------------------------------------------------------------------------
# _build_overviews
# ---------------------------------------------------------------------------

def test_build_overviews_adds_pyramids(tmp_path):
    """_build_overviews adds overview levels to GeoTIFFs that lack them (lines 38-44)."""
    from geoprospect.api.worker import _build_overviews

    tif_path = tmp_path / "result.tif"
    transform = from_bounds(0, 0, 1, 1, 64, 64)
    with rasterio.open(tif_path, "w", driver="GTiff", height=64, width=64,
                       count=1, dtype="float32", crs="EPSG:32719", transform=transform) as dst:
        dst.write(np.random.rand(64, 64).astype("float32"), 1)

    _build_overviews(tmp_path)

    with rasterio.open(tif_path) as ds:
        assert ds.overviews(1), "Overview levels should be present after _build_overviews"


def test_build_overviews_skips_if_already_built(tmp_path):
    """_build_overviews skips files that already have overviews (line 41: continue)."""
    from geoprospect.api.worker import _build_overviews

    tif_path = tmp_path / "already.tif"
    transform = from_bounds(0, 0, 1, 1, 64, 64)
    with rasterio.open(tif_path, "w", driver="GTiff", height=64, width=64,
                       count=1, dtype="float32", crs="EPSG:32719", transform=transform) as dst:
        dst.write(np.ones((64, 64), dtype="float32"), 1)

    _build_overviews(tmp_path)   # first pass builds overviews
    _build_overviews(tmp_path)   # second pass: already has overviews → continue branch


def test_build_overviews_handles_corrupt_file(tmp_path):
    """Corrupt .tif file is skipped with a warning, no exception raised (lines 45-46)."""
    from geoprospect.api.worker import _build_overviews

    bad_tif = tmp_path / "corrupt.tif"
    bad_tif.write_bytes(b"this is not a valid geotiff")

    _build_overviews(tmp_path)  # must not raise


# ---------------------------------------------------------------------------
# run_job edge cases
# ---------------------------------------------------------------------------

def test_run_job_returns_early_for_missing_job(tmp_path):
    """run_job exits immediately if job_id not in DB (line 246)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from geoprospect.api.database import Base
    from geoprospect.api.worker import run_job

    db_url = f"sqlite:///{tmp_path}/missing.db"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with patch("geoprospect.api.worker.SessionLocal", Session):
        run_job("nonexistent-id", "{}", str(tmp_path))  # must not raise
