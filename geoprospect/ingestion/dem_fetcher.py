"""
Downloads SRTM 1-arc-second DEM tiles from AWS elevation tiles.
Tiles named by SW corner: N30W071, S30W071, etc.
Coquimbo (≈29–32°S, 70–72°W) tiles: S30W071, S31W071, S32W071, etc.
"""
from __future__ import annotations

import gzip
import logging
import math
from pathlib import Path

import requests

from geoprospect.core.exceptions import IngestError

logger = logging.getLogger(__name__)

SRTM_AWS_BASE = "https://s3.amazonaws.com/elevation-tiles-prod/skadi"


def latlon_to_srtm_tile(lat: float, lon: float) -> str:
    """Convert lat/lon to SRTM tile name, e.g. S30W071."""
    lat_floor = math.floor(lat)
    lon_floor = math.floor(lon)
    lat_hem = "N" if lat_floor >= 0 else "S"
    lon_hem = "E" if lon_floor >= 0 else "W"
    lat_str = f"{abs(lat_floor):02d}"
    lon_str = f"{abs(lon_floor):03d}"
    return f"{lat_hem}{lat_str}{lon_hem}{lon_str}"


class DEMFetcher:
    """Downloads and decompresses SRTM elevation tiles from AWS."""

    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir) / "dem"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(
        self, bbox: tuple[float, float, float, float]
    ) -> list[Path]:
        """
        Download all SRTM tiles covering the bounding box.
        bbox: (lon_min, lat_min, lon_max, lat_max) in WGS84 degrees.
        Returns list of local decompressed .hgt paths.
        """
        lon_min, lat_min, lon_max, lat_max = bbox
        paths: list[Path] = []

        lat = math.floor(lat_min)
        while lat <= math.floor(lat_max):
            lon = math.floor(lon_min)
            while lon <= math.floor(lon_max):
                tile_name = latlon_to_srtm_tile(lat, lon)
                hgt_path = self.output_dir / f"{tile_name}.hgt"
                if not hgt_path.exists():
                    gz_path = self.output_dir / f"{tile_name}.hgt.gz"
                    url = f"{SRTM_AWS_BASE}/{tile_name[:3]}/{tile_name}.hgt.gz"
                    logger.info(f"Downloading DEM tile {tile_name}")
                    self._download_file(url, gz_path)
                    self._decompress(gz_path, hgt_path)
                    gz_path.unlink(missing_ok=True)
                paths.append(hgt_path)
                lon += 1
            lat += 1

        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        try:
            r = requests.get(url, stream=True, timeout=120)
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
        except requests.RequestException as e:
            dest.unlink(missing_ok=True)
            raise IngestError(f"DEM download failed for {url}: {e}") from e

    def _decompress(self, gz_path: Path, out_path: Path) -> None:
        with gzip.open(gz_path, "rb") as f_in, open(out_path, "wb") as f_out:
            f_out.write(f_in.read())
        logger.info(f"Decompressed {out_path.name}")
