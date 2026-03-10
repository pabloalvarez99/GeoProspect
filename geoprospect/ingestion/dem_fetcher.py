"""
Downloads DEM tiles from:
- SRTM 1-arc-second (AWS elevation tiles, .hgt.gz format)
- COP-DEM GLO-30 (Copernicus DEM on S3, Cloud-Optimised GeoTIFF)

SRTM tiles named by SW corner: N30W071, S30W071, etc.
COP-DEM tiles named by floor(lat)/floor(lon): S31_00_W072_00, etc.
Coquimbo (≈29–32°S, 70–72°W) example COP-DEM tiles: S30_00_W071_00, etc.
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


# ---------------------------------------------------------------------------
# COP-DEM GLO-30
# ---------------------------------------------------------------------------

def copdem_tile_name(lat: float, lon: float) -> str:
    """Return Copernicus DEM GLO-30 tile name for the given coordinate.

    Uses floor() so that the tile name matches the 1°×1° tile that *contains*
    the point.  Examples:
      lat=-30.5, lon=-71.2  →  floor lat=-31 → S31_00, floor lon=-72 → W072_00
                               tile = S31_00_W072_00
      lat=45.3,  lon=10.7   →  floor lat=45  → N45_00, floor lon=10  → E010_00
                               tile = N45_00_E010_00
    """
    lat_floor = math.floor(lat)
    lon_floor = math.floor(lon)

    lat_hem = "N" if lat_floor >= 0 else "S"
    lon_hem = "E" if lon_floor >= 0 else "W"

    lat_str = f"{abs(lat_floor):02d}"
    lon_str = f"{abs(lon_floor):03d}"

    return f"{lat_hem}{lat_str}_00_{lon_hem}{lon_str}_00"


class CopDEMFetcher:
    """Downloads Copernicus DEM GLO-30 tiles from the public S3 bucket as COG GeoTIFFs."""

    BASE_URL = "https://copernicus-dem-30m.s3.amazonaws.com"

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _tiles_for_bbox(self, bbox: list[float]) -> list[str]:
        """Return deduplicated list of tile names covering the bbox.

        bbox: [lon_min, lat_min, lon_max, lat_max]
        Iterates all 1°×1° cells and uses the cell centre to derive tile name.
        """
        lon_min, lat_min, lon_max, lat_max = bbox
        tiles: list[str] = []
        lat = math.floor(lat_min)
        while lat <= math.floor(lat_max):
            lon = math.floor(lon_min)
            while lon <= math.floor(lon_max):
                tiles.append(copdem_tile_name(lat + 0.5, lon + 0.5))
                lon += 1
            lat += 1
        return list(dict.fromkeys(tiles))  # deduplicate, preserve order

    def download_for_bbox(self, bbox: list[float]) -> list[Path]:
        """Download all COP-DEM tiles covering the bbox.

        Returns list of local .tif paths that were successfully downloaded
        (or already existed).  Missing/404 tiles are skipped with a warning.
        """
        tiles = self._tiles_for_bbox(bbox)
        paths: list[Path] = []
        for tile in tiles:
            name = f"Copernicus_DSM_COG_10_{tile}_DEM"
            out = self.output_dir / f"{name}.tif"
            if out.exists():
                paths.append(out)
                continue
            url = f"{self.BASE_URL}/{name}/{name}.tif"
            try:
                self._download_file(url, out)
                if out.exists():
                    paths.append(out)
            except Exception as e:
                logger.warning("COP-DEM tile %s failed: %s", tile, e)
        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        with requests.get(url, stream=True, timeout=120) as r:
            if r.status_code == 404:
                logger.warning("COP-DEM tile not found (404): %s", url)
                return
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
