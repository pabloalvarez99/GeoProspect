"""Tests for the pipeline worker — progress events and error-path behaviour."""
import json
from unittest.mock import patch

from geoprospect.api import progress as prog
from geoprospect.api.models import Job, JobStatus

# Save reference to the real run_job before the autouse fixture can patch it.
# The autouse fixture patches `geoprospect.api.worker.run_job` (the module attr).
# Module-level imports happen before fixtures, so this binding is the real function.
import geoprospect.api.worker as _worker_mod
_REAL_RUN_JOB = _worker_mod.run_job


# ---------------------------------------------------------------------------
# Existing progress-store tests
# ---------------------------------------------------------------------------

def test_push_and_get():
    prog.push("job1", "spectral", "running")
    prog.push("job1", "spectral", "complete")
    events = prog.get_events("job1")
    assert len(events) == 2
    assert events[0]["stage"] == "spectral"
    assert events[1]["status"] == "complete"
    prog.clear("job1")


def test_clear():
    prog.push("job2", "ranking", "running")
    prog.clear("job2")
    assert prog.get_events("job2") == []


# ---------------------------------------------------------------------------
# Helpers for worker unit tests
# ---------------------------------------------------------------------------

def _make_job(db_session):
    """Helper: create a minimal job in the test DB."""
    cfg = json.dumps({
        "project": {"name": "t", "crs": "EPSG:32719"},
        "aoi": {"bbox": [-71.5, -31.5, -70.0, -29.5]},
        "sentinel2": {"tile": "19HBB", "date": "2023-01-01", "cloud_cover_max": 20},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
        "structural": {"hillshade_azimuths": [315], "canny_sigma": 2.0,
                       "canny_low_threshold": 0.1, "canny_high_threshold": 0.3, "kde_bandwidth": 500},
        "prospectivity": {"weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
                          "score_threshold": 0.65},
        "ranking": {"top_n": 5, "min_area_ha": 1.0},
        "export": {"formats": ["excel"], "output_dir": "outputs"},
        "reporting": {"include_maps": False, "logo_path": None},
    })
    job = Job(name="error-test", config=cfg, data_dir="/tmp/error-test")
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


class _FakeSessionCtx:
    """Makes SessionLocal() work as a context manager returning the test session."""

    def __init__(self, session):
        self._session = session

    def __call__(self):
        return self

    def __enter__(self):
        return self._session

    def __exit__(self, *args):
        # Don't close — the fixture owns the session lifetime
        return False


def _call_real_run_job(db_session, job_id, config_json, data_dir):
    """Invoke the real run_job with SessionLocal patched to use the test DB."""
    original_sl = _worker_mod.SessionLocal
    _worker_mod.SessionLocal = _FakeSessionCtx(db_session)
    try:
        _REAL_RUN_JOB(job_id, config_json, data_dir)
    finally:
        _worker_mod.SessionLocal = original_sl


# ---------------------------------------------------------------------------
# Worker error-path tests
# ---------------------------------------------------------------------------

def test_worker_sets_failed_status_on_stage_exception(db_session):
    """If _run_stages raises, job.status must be FAILED and job.error non-empty."""
    job = _make_job(db_session)

    with patch.object(_worker_mod, "_run_stages", side_effect=RuntimeError("boom")):
        _call_real_run_job(db_session, job.id, job.config, job.data_dir)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "RuntimeError" in job.error
    assert "boom" in job.error


def test_worker_stores_traceback_in_error_field(db_session):
    """job.error should contain the full traceback string."""
    job = _make_job(db_session)

    with patch.object(_worker_mod, "_run_stages", side_effect=ValueError("bad config")):
        _call_real_run_job(db_session, job.id, job.config, job.data_dir)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "ValueError" in job.error
    assert "bad config" in job.error


def test_worker_handles_cancellation(db_session):
    """InterruptedError from _run_stages → job.status = FAILED, error = 'Cancelled' (lines 252-255)."""
    job = _make_job(db_session)

    with patch.object(_worker_mod, "_run_stages", side_effect=InterruptedError("user cancelled")):
        _call_real_run_job(db_session, job.id, job.config, job.data_dir)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "Cancelled" in job.error


def test_worker_sets_complete_on_success(db_session):
    """On successful run, job.status = COMPLETE and completed_at is set."""
    job = _make_job(db_session)

    with patch.object(_worker_mod, "_run_stages", return_value=None):
        _call_real_run_job(db_session, job.id, job.config, job.data_dir)

    db_session.refresh(job)
    assert job.status == JobStatus.COMPLETE
    assert job.completed_at is not None
