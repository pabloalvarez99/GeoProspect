"""Runs the GeoProspect pipeline in a background thread."""
from __future__ import annotations
import gc
import json
import logging
import os
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

# Limit GDAL block cache to 64 MB so it doesn't consume most of Railway's 512 MB
os.environ.setdefault("GDAL_CACHEMAX", "64")

from geoprospect.api.config import DATA_DIR
from geoprospect.api.database import SessionLocal
from geoprospect.api.models import Job, JobStatus
from geoprospect.api import progress as prog
from geoprospect.config.schema import AppConfig
from geoprospect.core.orchestrator import Orchestrator
from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader
from geoprospect.ingestion.dem_fetcher import DEMFetcher, CopDEMFetcher
import rasterio
from geoprospect.preprocessing.band_stack import stack_bands
from geoprospect.spectral_indices.index_stage import SpectralIndexStage
from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
from geoprospect.prospectivity.model import ProspectivityStage
from geoprospect.ranking.engine import RankingStage

logger = logging.getLogger(__name__)


def _build_overviews(out_dir: Path) -> None:
    """Add overview pyramids to all output GeoTIFFs so rio-tiler serves tiles efficiently."""
    from rasterio.enums import Resampling as Rs
    tifs = list(out_dir.rglob("*.tif"))
    for tif in tifs:
        try:
            with rasterio.open(tif, "r+") as ds:
                if ds.overviews(1):
                    continue  # already has overviews
                ds.build_overviews([2, 4, 8, 16, 32], Rs.average)
                ds.update_tags(ns="rio_overview", resampling="average")
            logger.info(f"Built overviews for {tif.name}")
        except Exception as e:
            logger.warning(f"Could not build overviews for {tif}: {e}")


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
                job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def _check_cancel(cancel: "threading.Event | None", job_id: str) -> None:
    if cancel and cancel.is_set():
        raise InterruptedError(f"Job {job_id} cancelled by user")


def _run_stages(job: Job, config_json: str, data_dir: str, db, cancel: "threading.Event | None" = None) -> None:
    """Execute all pipeline stages, updating intermediate status as we go."""
    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.DOWNLOADING)
    prog.push(job.id, "downloading", "running")

    cfg_dict = json.loads(config_json)
    data_sources = set(cfg_dict.get("data_sources", ["sentinel2"]))
    data_dir_path = Path(data_dir)
    cfg_dict["export"]["output_dir"] = str(data_dir_path / "outputs")
    cfg = AppConfig.model_validate(cfg_dict)

    raw_dir = data_dir_path / "raw"
    interim_dir = data_dir_path / "interim"
    interim_dir.mkdir(parents=True, exist_ok=True)

    # Download Sentinel-2
    prog.push(job.id, "downloading", "running", message=f"Downloading tile {cfg.sentinel2.tile} ({cfg.sentinel2.date})")
    dl = Sentinel2Downloader(
        output_dir=raw_dir, tile=cfg.sentinel2.tile, date=cfg.sentinel2.date
    )
    band_paths = dl.download_all_bands()
    prog.push(job.id, "downloading", "complete", message=f"Downloaded {len(band_paths)} bands")

    # DEM
    if cfg.aoi.bbox:
        raw_dem_dir = raw_dir / "dem"
        if cfg.dem.source == "copdem":
            dem_fetcher = CopDEMFetcher(output_dir=raw_dem_dir)
        else:
            dem_fetcher = DEMFetcher(output_dir=raw_dir)
        dem_fetcher.download_for_bbox(list(cfg.aoi.bbox))

    # --- SAR sources for structural analysis ---
    # Priority: ALOS PALSAR-2 (L-band, deeper penetration) > Sentinel-1 (C-band)
    sar_paths = None

    if "sentinel1" in data_sources:
        from geoprospect.ingestion.sentinel1_fetcher import Sentinel1Fetcher
        s1_paths = Sentinel1Fetcher(raw_dir / "sentinel1").download_for_bbox(
            list(cfg.aoi.bbox) if cfg.aoi.bbox else [], cfg.sentinel2.date
        )
        if s1_paths:
            sar_paths = s1_paths
            logger.info("Sentinel-1 SAR available: %s", list(s1_paths.keys()))

    if "alos" in data_sources:
        from geoprospect.ingestion.alos_fetcher import AlosFetcher
        alos_paths = AlosFetcher(raw_dir / "alos").download_for_bbox(
            list(cfg.aoi.bbox) if cfg.aoi.bbox else [], cfg.sentinel2.date
        )
        if alos_paths:
            sar_paths = alos_paths  # ALOS overrides Sentinel-1 (better L-band penetration)
            logger.info("ALOS PALSAR-2 SAR available (L-band priority): %s", list(alos_paths.keys()))

    # --- ASTER (optional) ---
    aster_files = []
    if "aster" in data_sources:
        from geoprospect.ingestion.aster_fetcher import AsterFetcher
        aster_files = AsterFetcher(raw_dir / "aster").download_for_bbox(
            list(cfg.aoi.bbox) if cfg.aoi.bbox else [], cfg.sentinel2.date
        )
        if aster_files:
            logger.info("ASTER files downloaded: %d", len(aster_files))

    # --- NASA EMIT (optional) ---
    emit_index_paths = {}
    if "emit" in data_sources:
        from geoprospect.ingestion.emit_fetcher import EmitFetcher
        emit_fetcher = EmitFetcher(raw_dir / "emit")
        emit_nc_files = emit_fetcher.download_for_bbox(
            list(cfg.aoi.bbox) if cfg.aoi.bbox else [], cfg.sentinel2.date
        )
        emit_indices_dir = Path(cfg.export.output_dir) / "indices"
        for nc_path in emit_nc_files:
            extracted = emit_fetcher.extract_mineral_bands(nc_path, emit_indices_dir)
            emit_index_paths.update(extracted)
        if emit_index_paths:
            logger.info("EMIT indices extracted: %s", list(emit_index_paths.keys()))

    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.PREPROCESSING)
    prog.push(job.id, "preprocessing", "running", message="Stacking bands + resampling to 10 m")

    band_stack_path = interim_dir / "bands_stack.tif"
    bbox = tuple(cfg.aoi.bbox) if cfg.aoi.bbox else None
    stack_bands(
        band_paths=band_paths,
        output_path=band_stack_path,
        bbox=bbox,
        scl_path=band_paths.get("SCL"),
    )
    prog.push(job.id, "preprocessing", "complete", message="Band stack ready")

    out_dir = Path(cfg.export.output_dir)
    orch = Orchestrator(output_dir=out_dir, force=False)

    # Spectral indices
    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.SPECTRAL)
    prog.push(job.id, "spectral", "running", message="Computing NDVI, Iron Oxide, Clay indices")
    indices_dir = out_dir / "indices"
    orch.run_stage(SpectralIndexStage(output_dir=indices_dir, band_stack_path=band_stack_path))
    prog.push(job.id, "spectral", "complete", message="Spectral indices ready")
    gc.collect()
    try:
        from osgeo import gdal
        gdal.VSICurlClearCache()
    except Exception:
        pass

    # Structural
    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.STRUCTURAL)
    prog.push(job.id, "structural", "running", message="Computing hillshade + lineament density")
    structural_dir = out_dir / "structural"
    _dem_dir = raw_dir / "dem"
    if _dem_dir.exists():
        dem_files = list(_dem_dir.glob("*.tif")) or list(_dem_dir.glob("*.hgt"))
    else:
        dem_files = []
    if dem_files:
        orch.run_stage(StructuralAnalysisStage(
            output_dir=structural_dir,
            dem_path=dem_files[0],
            config=cfg.structural,
            bbox=bbox,
            sar_paths=sar_paths,
        ))
    prog.push(job.id, "structural", "complete")
    gc.collect()  # release structural arrays before prospectivity

    # Prospectivity
    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.PROSPECTIVITY)
    prog.push(job.id, "prospectivity", "running", message="Running weighted overlay model")
    orch.run_stage(ProspectivityStage(
        output_dir=out_dir, indices_dir=indices_dir,
        structural_dir=structural_dir, config=cfg,
    ))
    prog.push(job.id, "prospectivity", "complete")

    # Ranking
    _check_cancel(cancel, job.id)
    _set_status(job.id, JobStatus.RANKING)
    prog.push(job.id, "ranking", "running", message="Clustering high-score zones + ranking")
    orch.run_stage(RankingStage(
        output_dir=out_dir,
        prospectivity_path=out_dir / "prospectivity.tif",
        config=cfg,
        indices_dir=indices_dir,
        structural_dir=structural_dir,
    ))
    prog.push(job.id, "ranking", "complete")

    # Run exporters + PDF report
    import geopandas as gpd
    from geoprospect.export.excel import ExcelExporter
    from geoprospect.export.qgis import QGISExporter
    from geoprospect.reporting.pdf_report import build_executive_report
    try:
        targets_gpkg = out_dir / "targets.gpkg"
        if targets_gpkg.exists():
            targets_gdf = gpd.read_file(targets_gpkg)
            excel_dir = out_dir / "export" / "excel"
            excel_dir.mkdir(parents=True, exist_ok=True)
            ExcelExporter(output_dir=excel_dir).export(targets_gdf)
            qgis_dir = out_dir / "export" / "qgis"
            qgis_dir.mkdir(parents=True, exist_ok=True)
            QGISExporter(output_dir=qgis_dir).export(
                targets_gdf, prospectivity_path=out_dir / "prospectivity.tif"
            )
            stats_dict = {
                "targets_found": len(targets_gdf),
                "mean_score": round(float(targets_gdf["score_mean"].mean()), 4) if "score_mean" in targets_gdf.columns else 0.0,
                "max_score": round(float(targets_gdf["score_max"].max()), 4) if "score_max" in targets_gdf.columns else 0.0,
                "total_area_ha": round(float(targets_gdf["area_ha"].sum()), 2) if "area_ha" in targets_gdf.columns else 0.0,
                "tile": cfg.sentinel2.tile,
                "date": cfg.sentinel2.date,
            }
            build_executive_report(
                output_path=out_dir / "report.pdf",
                project_name=cfg.project.name,
                targets=targets_gdf,
                stats=stats_dict,
            )
    except Exception as _e:
        logger.warning(f"Export failed (non-fatal): {_e}")

    # Write quality report
    try:
        quality: dict = {
            "tile": cfg.sentinel2.tile,
            "date": cfg.sentinel2.date,
            "bbox": list(cfg.aoi.bbox) if cfg.aoi.bbox else None,
            "crs": cfg.project.crs,
        }
        # Estimate cloud coverage from B02
        if band_stack_path.exists():
            with rasterio.open(band_stack_path) as src:
                b02 = src.read(1, out_shape=(256, 256)).astype("float32")
                total = b02.size
                cloud_px = int((b02 > 4000).sum())
                quality["cloud_coverage_pct"] = round(cloud_px / total * 100, 1)
                quality["valid_pixel_pct"] = round((1 - cloud_px / total) * 100, 1)
        # Target stats from ranking
        targets_gpkg = out_dir / "targets.gpkg"
        if targets_gpkg.exists():
            import geopandas as _gpd
            _gdf = _gpd.read_file(targets_gpkg)
            quality["target_count"] = len(_gdf)
            if len(_gdf) > 0 and "score_mean" in _gdf.columns:
                quality["top_score"] = round(float(_gdf["score_mean"].max()), 4)
                quality["mean_score"] = round(float(_gdf["score_mean"].mean()), 4)
        import json as _json
        (out_dir / "quality.json").write_text(_json.dumps(quality, indent=2))
    except Exception as _e:
        logger.warning(f"Quality report failed (non-fatal): {_e}")

    # Build overviews on all output rasters so rio-tiler serves tiles efficiently
    _build_overviews(out_dir)
    gc.collect()


def run_job(job_id: str, config_json: str, data_dir: str, cancel: "threading.Event | None" = None) -> None:
    """Entry point called by FastAPI BackgroundTasks (runs in thread pool)."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        try:
            _run_stages(job, config_json, data_dir, db, cancel)
            job.status = JobStatus.COMPLETE
            job.completed_at = datetime.now(timezone.utc)
        except InterruptedError:
            logger.info(f"Job {job_id} cancelled")
            job.status = JobStatus.FAILED
            job.error = "Cancelled by user"
            prog.push(job_id, "pipeline", "failed", message="Cancelled by user")
        except Exception as exc:
            logger.exception(f"Job {job_id} failed: {exc}")
            job.status = JobStatus.FAILED
            job.error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
            prog.push(job_id, "pipeline", "failed", message=str(exc))
        finally:
            db.commit()
    if job.status == JobStatus.COMPLETE:
        prog.push(job_id, "pipeline", "complete")
