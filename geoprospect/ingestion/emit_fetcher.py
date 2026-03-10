"""NASA EMIT hyperspectral ingester (ISS-based, 285 bands, 380-2500nm, 60m resolution).

EMIT L2A Reflectance product: short_name='EMITL2ARFL'
Files are NetCDF4 (.nc). Coverage: ~52°S to 52°N (covers Coquimbo at 30°S).
Active mission: 2022 - present.
"""
from __future__ import annotations
import logging
from pathlib import Path

import numpy as np

from geoprospect.ingestion.earthdata_auth import ensure_authenticated

logger = logging.getLogger(__name__)


def find_band_index(wavelengths: list[float], target_nm: float) -> int:
    """Return index of the wavelength closest to target_nm."""
    return min(range(len(wavelengths)), key=lambda i: abs(wavelengths[i] - target_nm))


# Key wavelengths for mineral identification
MINERAL_BANDS = {
    "emit_clay2200": 2200.0,       # Al-OH clay minerals (kaolinite, alunite)
    "emit_carbonate2340": 2340.0,  # Carbonate (calcite, dolomite)
    "emit_iron1000": 1000.0,       # Iron oxide (hematite, goethite)
    "emit_vegetation680": 680.0,   # Chlorophyll absorption (vegetation mask)
}


class EmitFetcher:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(self, bbox: list[float], date: str) -> list[Path]:
        """Download EMIT L2A Reflectance scenes for bbox/year.

        Returns list of downloaded .nc file paths (empty if none found or error).
        """
        import earthaccess

        try:
            ensure_authenticated()
        except RuntimeError as e:
            logger.warning("EMIT skipped: %s", e)
            return []

        year = date.split("-")[0]
        try:
            results = earthaccess.search_data(
                short_name="EMITL2ARFL",
                bounding_box=tuple(bbox),
                temporal=(f"{year}-01-01", f"{year}-12-31"),
            )
        except Exception as e:
            logger.warning("EMIT search failed: %s", e)
            return []

        if not results:
            logger.warning("No EMIT scenes found for bbox=%s date=%s", bbox, date)
            return []

        logger.info("Found %d EMIT scenes, downloading up to 2", len(results))
        try:
            paths = earthaccess.download(results[:2], local_path=str(self.output_dir))
            return [Path(p) for p in paths]
        except Exception as e:
            logger.warning("EMIT download failed: %s", e)
            return []

    def extract_mineral_bands(self, nc_path: Path, output_dir: Path) -> dict[str, Path]:
        """Extract key mineral-diagnostic single-band GeoTIFFs from EMIT NetCDF4 file.

        Returns dict of band_name→Path for each extracted band.
        Returns empty dict if extraction fails (e.g. missing netCDF4 library).
        """
        try:
            import netCDF4 as nc_lib  # noqa: N813
        except ImportError:
            logger.warning("netCDF4 not installed — skipping EMIT band extraction")
            return {}

        import rasterio
        from rasterio.transform import from_bounds

        output_dir.mkdir(parents=True, exist_ok=True)
        result = {}

        try:
            with nc_lib.Dataset(str(nc_path)) as ds:
                # Shape: (lines, samples, bands)
                refl = ds.variables["reflectance"][:]
                wl = list(ds.variables["wavelengths"][:])

                # Try to get geolocation from EMIT location group
                try:
                    lat = ds.variables["latitude"][:]
                    lon = ds.variables["longitude"][:]
                    lat_min, lat_max = float(lat.min()), float(lat.max())
                    lon_min, lon_max = float(lon.min()), float(lon.max())
                    height, width = refl.shape[:2]
                    transform = from_bounds(lon_min, lat_min, lon_max, lat_max, width, height)
                    crs = "EPSG:4326"
                except Exception:
                    transform = None
                    crs = None

            for band_name, target_nm in MINERAL_BANDS.items():
                out_path = output_dir / f"{band_name}.tif"
                if out_path.exists():
                    result[band_name] = out_path
                    continue

                idx = find_band_index(wl, target_nm)
                band_data = np.array(refl[:, :, idx], dtype=np.float32)

                profile = {
                    "driver": "GTiff",
                    "dtype": "float32",
                    "count": 1,
                    "height": band_data.shape[0],
                    "width": band_data.shape[1],
                    "compress": "deflate",
                    "tiled": True,
                    "blockxsize": 256,
                    "blockysize": 256,
                }
                if transform and crs:
                    profile["transform"] = transform
                    profile["crs"] = crs

                with rasterio.open(out_path, "w", **profile) as dst:
                    dst.write(band_data, 1)
                result[band_name] = out_path
                logger.info("EMIT band %s (%.0fnm) → %s", band_name, target_nm, out_path)

        except Exception as e:
            logger.warning("EMIT band extraction failed for %s: %s", nc_path.name, e)

        return result
