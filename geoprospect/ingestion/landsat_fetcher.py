"""Landsat 8/9 Collection 2 Level-2 SR downloader via USGS STAC."""
from __future__ import annotations
import logging
import math
from datetime import datetime
from pathlib import Path
import requests
from pystac_client import Client

logger = logging.getLogger(__name__)

STAC_URL = "https://landsatlook.usgs.gov/stac-server"
# asset key in STAC item → local band name
BAND_ASSETS = {
    "B02": "blue",    # 485nm
    "B04": "red",     # 654nm
    "B05": "nir08",   # 865nm
    "B06": "swir16",  # 1609nm
    "B07": "swir22",  # 2201nm
}

class LandsatFetcher:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(
        self,
        bbox: list[float],
        date: str,
        cloud_cover_max: int = 20,
    ) -> dict[str, Path]:
        """Return dict of band_name→Path for bands closest to `date`."""
        # Check if already cached
        cached = {k: self.output_dir / f"{k}.tif" for k in BAND_ASSETS}
        if all(p.exists() for p in cached.values()):
            return cached

        try:
            catalog = Client.open(STAC_URL)
        except Exception as e:
            logger.warning("Landsat STAC unavailable: %s", e)
            return {}

        year = date.split("-")[0]
        results = list(catalog.search(
            collections=["landsat-c2l2-sr"],
            bbox=bbox,
            datetime=f"{year}-01-01/{year}-12-31",
            query={"eo:cloud_cover": {"lt": cloud_cover_max}},
        ).items())

        if not results:
            logger.warning("No Landsat scenes found for bbox=%s date=%s", bbox, date)
            return {}

        target = datetime.strptime(date, "%Y-%m-%d")
        best = min(results, key=lambda i: abs(
            (i.datetime.replace(tzinfo=None) - target).days
        ))
        logger.info("Using Landsat scene %s (cloud=%.0f%%)", best.id,
                    best.properties.get("eo:cloud_cover", 0))

        paths = {}
        for band_key, asset_key in BAND_ASSETS.items():
            out = self.output_dir / f"{band_key}.tif"
            if out.exists():
                paths[band_key] = out
                continue
            asset = best.assets.get(asset_key)
            if not asset:
                logger.warning("Asset %s not in scene %s", asset_key, best.id)
                continue
            try:
                self._download_file(asset.href, out)
                paths[band_key] = out
            except Exception as e:
                logger.warning("Failed to download Landsat band %s: %s", band_key, e)
        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
