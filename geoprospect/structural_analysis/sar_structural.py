"""SAR-based structural density computation from Sentinel-1 or ALOS PALSAR-2."""
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from rasterio.enums import Resampling

logger = logging.getLogger(__name__)


def compute_sar_ratio(vv: np.ndarray, vh: np.ndarray) -> np.ndarray:
    """VV/VH ratio — sensitive to surface roughness and structural orientation."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(vh > 0, vv / vh, 0.0)
    return np.clip(ratio, 0.0, 10.0).astype(np.float32)


def sar_to_structural_density(
    vv_path: Path,
    vh_path: Path,
    output_path: Path,
    kde_bandwidth_px: int = 15,
) -> Path:
    """Compute VV/VH ratio → normalize → Canny edges → Gaussian KDE → structural density."""
    from scipy.ndimage import gaussian_filter
    from skimage.filters import canny

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(vv_path) as src:
        profile = src.profile.copy()
        vv = src.read(1).astype(np.float32)
    with rasterio.open(vh_path) as src:
        vh = src.read(1).astype(np.float32)

    ratio = compute_sar_ratio(vv, vh)

    valid = ratio > 0
    if valid.any():
        r_min, r_max = np.percentile(ratio[valid], [2, 98])
        norm = np.clip((ratio - r_min) / max(r_max - r_min, 1e-6), 0.0, 1.0)
    else:
        norm = np.zeros_like(ratio)

    edges = canny(norm, sigma=2.0, low_threshold=0.1, high_threshold=0.3).astype(np.float32)
    density = gaussian_filter(edges, sigma=float(kde_bandwidth_px))
    d_max = density.max()
    if d_max > 0:
        density /= d_max

    profile.update(
        dtype="float32", count=1, compress="deflate",
        tiled=True, blockxsize=256, blockysize=256,
    )
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(density.astype(np.float32), 1)
    logger.info("SAR structural density written: %s", output_path)
    return output_path


def fuse_density_rasters(path_a: Path, path_b: Path, output_path: Path, weight_a: float = 0.5) -> Path:
    """Average two structural density rasters with given weight for path_a."""
    with rasterio.open(path_a) as src:
        profile = src.profile.copy()
        da = src.read(1).astype(np.float32)
    with rasterio.open(path_b) as src:
        db = src.read(1).astype(np.float32)
        # Resample b to match a's shape if needed
        if db.shape != da.shape:
            import rasterio.transform
            from rasterio.warp import reproject
            db_aligned = np.zeros_like(da)
            reproject(
                source=db, destination=db_aligned,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=profile["transform"], dst_crs=profile["crs"],
                resampling=Resampling.bilinear,
            )
            db = db_aligned

    fused = weight_a * da + (1 - weight_a) * db
    fused = np.clip(fused, 0.0, 1.0).astype(np.float32)

    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(fused, 1)
    return output_path
