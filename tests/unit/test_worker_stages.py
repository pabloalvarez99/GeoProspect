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
