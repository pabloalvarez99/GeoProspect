"""Sentinel-1 GRD downloader via Copernicus Data Space Ecosystem STAC."""
from __future__ import annotations
import logging
from datetime import datetime
from pathlib import Path
import requests

logger = logging.getLogger(__name__)

CDSE_STAC = "https://stac.dataspace.copernicus.eu/v1/"

class Sentinel1Fetcher:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(self, bbox: list[float], date: str) -> dict[str, Path]:
        vv_out = self.output_dir / "VV.tif"
        vh_out = self.output_dir / "VH.tif"
        if vv_out.exists() and vh_out.exists():
            return {"VV": vv_out, "VH": vh_out}

        try:
            from pystac_client import Client
        except ImportError:
            logger.warning("pystac_client not installed; Sentinel-1 download skipped")
            return {}

        try:
            catalog = Client.open(CDSE_STAC)
        except Exception as e:
            logger.warning("Sentinel-1 CDSE STAC unavailable: %s", e)
            return {}

        year = date.split("-")[0]
        try:
            results = list(catalog.search(
                collections=["SENTINEL-1-GRD"],
                bbox=bbox,
                datetime=f"{year}-01-01/{year}-12-31",
            ).items())
        except Exception as e:
            logger.warning("Sentinel-1 STAC search failed: %s", e)
            return {}

        if not results:
            logger.warning("No Sentinel-1 scenes for bbox=%s date=%s", bbox, date)
            return {}

        target = datetime.strptime(date, "%Y-%m-%d")
        best = min(results, key=lambda i: abs(
            (i.datetime.replace(tzinfo=None) - target).days
        ))
        logger.info("Using Sentinel-1 scene: %s", best.id)

        paths = {}
        for pol in ["VV", "VH"]:
            out = self.output_dir / f"{pol}.tif"
            asset = best.assets.get(pol)
            if not asset:
                logger.warning("Polarization %s not in scene %s", pol, best.id)
                continue
            try:
                self._download_file(asset.href, out)
                paths[pol] = out
            except Exception as e:
                logger.warning("Failed to download S1 %s: %s", pol, e)
        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        with requests.get(url, stream=True, timeout=180) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
