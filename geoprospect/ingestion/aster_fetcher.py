"""ASTER L2 Surface Reflectance downloader via NASA EarthData (earthaccess)."""
from __future__ import annotations
import logging
from pathlib import Path

from geoprospect.ingestion.earthdata_auth import ensure_authenticated

logger = logging.getLogger(__name__)

SWIR_CUTOFF = "2009-04-01"


class AsterFetcher:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(self, bbox: list[float], date: str) -> list[Path]:
        """Download ASTER L2 SR HDF files covering bbox.

        Returns empty list if no scenes found or if credentials unavailable.
        Note: SWIR bands only valid for data acquired before 2009-04-01.
        """
        import earthaccess

        if date >= SWIR_CUTOFF:
            logger.warning(
                "ASTER SWIR detector failed %s. Date %s is after cutoff — "
                "SWIR-bearing bands will be unavailable. Continuing for TIR bands.",
                SWIR_CUTOFF, date,
            )

        try:
            ensure_authenticated()
        except RuntimeError as e:
            logger.warning("ASTER skipped: %s", e)
            return []

        year = date.split("-")[0]
        try:
            results = earthaccess.search_data(
                short_name="AST_07",
                bounding_box=tuple(bbox),
                temporal=(f"{year}-01-01", f"{year}-12-31"),
            )
        except Exception as e:
            logger.warning("ASTER search failed: %s", e)
            return []

        if not results:
            logger.warning("No ASTER scenes found for bbox=%s date=%s", bbox, date)
            return []

        logger.info("Found %d ASTER scenes, downloading first", len(results))
        try:
            paths = earthaccess.download(results[:1], local_path=str(self.output_dir))
            return [Path(p) for p in paths]
        except Exception as e:
            logger.warning("ASTER download failed: %s", e)
            return []
