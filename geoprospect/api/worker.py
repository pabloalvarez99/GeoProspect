"""Runs the GeoProspect pipeline in a background thread."""
from __future__ import annotations
import json
import logging
from datetime import datetime
from pathlib import Path

from geoprospect.api.config import DATA_DIR
from geoprospect.api.database import SessionLocal
from geoprospect.api.models import Job, JobStatus
from geoprospect.api import progress as prog
from geoprospect.config.schema import AppConfig
from geoprospect.core.orchestrator import Orchestrator
from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader
from geoprospect.ingestion.dem_fetcher import DEMFetcher
from geoprospect.preprocessing.band_stack import stack_bands
from geoprospect.spectral_indices.index_stage import SpectralIndexStage
from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
from geoprospect.prospectivity.model import ProspectivityStage
from geoprospect.ranking.engine import RankingStage

logger = logging.getLogger(__name__)

STAGES = [
    JobStatus.DOWNLOADING, JobStatus.PREPROCESSING, JobStatus.SPECTRAL,
    JobStatus.STRUCTURAL, JobStatus.PROSPECTIVITY, JobStatus.RANKING,
]


def _set_status(job_id: str, status: JobStatus, error: str | None = None) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job:
            job.status = status
            job.error = error
            if status in (JobStatus.COMPLETE, JobStatus.FAILED):
                job.completed_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


def run_job(job_id: str, config_json: str, data_dir: str) -> None:
    """Entry point called by FastAPI BackgroundTasks (runs in thread pool)."""
    try:
        _set_status(job_id, JobStatus.DOWNLOADING)
        prog.push(job_id, "downloading", "running")

        cfg_dict = json.loads(config_json)
        data_dir_path = Path(data_dir)
        cfg_dict["export"]["output_dir"] = str(data_dir_path / "outputs")
        cfg = AppConfig.model_validate(cfg_dict)

        raw_dir = data_dir_path / "raw"
        interim_dir = data_dir_path / "interim"
        interim_dir.mkdir(parents=True, exist_ok=True)

        # Download Sentinel-2
        dl = Sentinel2Downloader(
            output_dir=raw_dir, tile=cfg.sentinel2.tile, date=cfg.sentinel2.date
        )
        band_paths = dl.download_all_bands()
        prog.push(job_id, "downloading", "complete")

        # DEM
        if cfg.aoi.bbox:
            dem_fetcher = DEMFetcher(output_dir=raw_dir)
            dem_fetcher.download_for_bbox(tuple(cfg.aoi.bbox))

        _set_status(job_id, JobStatus.PREPROCESSING)
        prog.push(job_id, "preprocessing", "running")

        band_stack_path = interim_dir / "bands_stack.tif"
        b02_path = band_paths.get("B02")
        import rasterio
        with rasterio.open(b02_path) as src:
            target_shape = (src.height, src.width)
        stack_bands(band_paths=band_paths, output_path=band_stack_path, target_shape=target_shape)
        prog.push(job_id, "preprocessing", "complete")

        out_dir = Path(cfg.export.output_dir)
        orch = Orchestrator(output_dir=out_dir, force=False)

        # Spectral indices
        _set_status(job_id, JobStatus.SPECTRAL)
        prog.push(job_id, "spectral", "running")
        indices_dir = out_dir / "indices"
        orch.run_stage(SpectralIndexStage(output_dir=indices_dir, band_stack_path=band_stack_path))
        prog.push(job_id, "spectral", "complete")

        # Structural
        _set_status(job_id, JobStatus.STRUCTURAL)
        prog.push(job_id, "structural", "running")
        structural_dir = out_dir / "structural"
        dem_files = list((raw_dir / "dem").glob("*.hgt")) if (raw_dir / "dem").exists() else []
        if dem_files:
            orch.run_stage(StructuralAnalysisStage(
                output_dir=structural_dir,
                dem_path=dem_files[0],
                config=cfg.structural,
            ))
        prog.push(job_id, "structural", "complete")

        # Prospectivity
        _set_status(job_id, JobStatus.PROSPECTIVITY)
        prog.push(job_id, "prospectivity", "running")
        orch.run_stage(ProspectivityStage(
            output_dir=out_dir, indices_dir=indices_dir,
            structural_dir=structural_dir, config=cfg,
        ))
        prog.push(job_id, "prospectivity", "complete")

        # Ranking
        _set_status(job_id, JobStatus.RANKING)
        prog.push(job_id, "ranking", "running")
        orch.run_stage(RankingStage(
            output_dir=out_dir,
            prospectivity_path=out_dir / "prospectivity.tif",
            config=cfg,
        ))
        prog.push(job_id, "ranking", "complete")

        _set_status(job_id, JobStatus.COMPLETE)
        prog.push(job_id, "pipeline", "complete")

    except Exception as exc:
        logger.exception(f"Job {job_id} failed: {exc}")
        _set_status(job_id, JobStatus.FAILED, error=str(exc))
        prog.push(job_id, "pipeline", "failed", message=str(exc))
