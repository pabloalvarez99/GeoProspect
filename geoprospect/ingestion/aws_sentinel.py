"""
Downloads Sentinel-2 L2A bands from AWS Open Data (no authentication required).
Data URL pattern:
  https://sentinel-s2-l2a.s3.amazonaws.com/tiles/{zone}/{lat_band}/{grid_sq}/{year}/{month}/{day}/0/{resolution}/{band}.jp2
"""
from __future__ import annotations

import logging
from pathlib import Path

import requests

from geoprospect.core.exceptions import IngestError

logger = logging.getLogger(__name__)

BASE_URL = "https://sentinel-s2-l2a.s3.amazonaws.com/tiles"

# Bands required and their native resolution folder
REQUIRED_BANDS: dict[str, str] = {
    "B02": "R10m",
    "B04": "R10m",
    "B08": "R10m",
    "B11": "R20m",
    "B12": "R20m",
    "SCL": "R20m",   # Scene Classification Layer for cloud masking
}


def build_band_url(tile: str, date: str, band: str, resolution: str) -> str:
    """Build public AWS S3 URL for a Sentinel-2 L2A band file."""
    zone = tile[:2]
    lat_band = tile[2]
    grid_sq = tile[3:]
    year, month, day = date.split("-")
    # AWS uses integer month/day (no leading zeros)
    return f"{BASE_URL}/{zone}/{lat_band}/{grid_sq}/{year}/{int(month)}/{int(day)}/0/{resolution}/{band}.jp2"


class Sentinel2Downloader:
    """Downloads required Sentinel-2 L2A bands from AWS Open Data."""

    def __init__(self, output_dir: str | Path, tile: str, date: str) -> None:
        self.output_dir = Path(output_dir)
        self.tile = tile
        self.date = date
        self.zone = tile[:2]
        self.lat_band = tile[2]
        self.grid_square = tile[3:]

    def download_all_bands(self) -> dict[str, Path]:
        """
        Download all required bands to disk.
        Skips files that already exist.
        Returns dict of band_name → local Path.
        """
        tile_dir = self.output_dir / "sentinel" / self.tile / self.date
        tile_dir.mkdir(parents=True, exist_ok=True)

        paths: dict[str, Path] = {}
        for band, resolution in REQUIRED_BANDS.items():
            local_path = tile_dir / f"{band}.jp2"
            if local_path.exists():
                logger.info(f"Band {band} already present, skipping download")
                paths[band] = local_path
                continue
            url = build_band_url(self.tile, self.date, band, resolution)
            logger.info(f"Downloading {band} from {url}")
            self._download_file(url, local_path)
            paths[band] = local_path

        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        try:
            response = requests.get(url, stream=True, timeout=120)
            response.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in response.iter_content(chunk_size=65536):
                    f.write(chunk)
            logger.info(f"Saved {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        except requests.RequestException as e:
            dest.unlink(missing_ok=True)  # Remove partial file
            raise IngestError(f"Failed to download {url}: {e}") from e
