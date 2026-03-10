"""ALOS PALSAR-2 ScanSAR L-band SAR downloader via NASA Earthdata ASF DAAC.

ALOS PALSAR-2 ScanSAR Level 2.2 (orthorectified, calibrated backscatter):
- L-band (1.27 GHz) — penetrates vegetation and thin soil
- HH + HV polarizations at 25m resolution
- Free since 2022 via NASA Earthdata / JAXA EORC
- Product: ALOS2-L2.2-ScanSAR (check available short_names via earthaccess)
"""
from __future__ import annotations
import logging
from pathlib import Path

from geoprospect.ingestion.earthdata_auth import ensure_authenticated

logger = logging.getLogger(__name__)

# ALOS PALSAR-2 product short names to try (NASA/JAXA naming may vary)
ALOS_SHORT_NAMES = [
    "ALOS2-L2.2-ScanSAR",
    "ALOS_PALSAR_RTC_HIGH_RES",
    "ALOS_PALSAR_SCENE",
]


class AlosFetcher:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(self, bbox: list[float], date: str) -> dict[str, Path]:
        """Download ALOS PALSAR-2 HH/HV files for bbox.

        Returns dict with "HH" and/or "HV" keys, or empty dict if unavailable.
        Gracefully handles missing credentials or unavailable data.
        """
        import earthaccess

        # Check cache first
        hh_out = self.output_dir / "HH.tif"
        hv_out = self.output_dir / "HV.tif"
        if hh_out.exists() and hv_out.exists():
            return {"HH": hh_out, "HV": hv_out}

        try:
            ensure_authenticated()
        except RuntimeError as e:
            logger.warning("ALOS PALSAR-2 skipped: %s", e)
            return {}

        year = date.split("-")[0]
        results = []

        # Try each known short_name until we find data
        for short_name in ALOS_SHORT_NAMES:
            try:
                found = earthaccess.search_data(
                    short_name=short_name,
                    bounding_box=tuple(bbox),
                    temporal=(f"{year}-01-01", f"{year}-12-31"),
                )
                if found:
                    results = found
                    logger.info("Found ALOS data under short_name=%s", short_name)
                    break
            except Exception as e:
                logger.debug("ALOS short_name=%s search failed: %s", short_name, e)

        if not results:
            logger.warning(
                "No ALOS PALSAR-2 scenes found for bbox=%s date=%s. "
                "Structural analysis will use DEM+Sentinel-1 only.", bbox, date
            )
            return {}

        try:
            paths = earthaccess.download(results[:1], local_path=str(self.output_dir))
        except Exception as e:
            logger.warning("ALOS download failed: %s", e)
            return {}

        downloaded = [Path(p) for p in paths]
        result = {}
        # Identify HH and HV by filename
        for p in downloaded:
            name_upper = p.name.upper()
            if "HH" in name_upper and p.suffix in (".tif", ".tiff", ".img", ".bil"):
                result["HH"] = p
            elif "HV" in name_upper and p.suffix in (".tif", ".tiff", ".img", ".bil"):
                result["HV"] = p

        if result:
            logger.info("ALOS PALSAR-2 bands found: %s", list(result.keys()))
        else:
            logger.warning("ALOS downloaded %d files but couldn't identify HH/HV", len(downloaded))
        return result
