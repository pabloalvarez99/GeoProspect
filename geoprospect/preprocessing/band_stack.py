from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.preprocessing.resampler import resample_to_shape

logger = logging.getLogger(__name__)

BAND_ORDER = ["B02", "B04", "B08", "B11", "B12"]


def stack_bands(
    band_paths: dict[str, Path],
    output_path: Path,
    target_shape: tuple[int, int],
) -> Path:
    """
    Stack 5 Sentinel-2 bands into a single multi-band GeoTIFF.
    Resamples 20m bands (B11, B12) to target_shape if needed.
    target_shape: (height, width) of 10m bands.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    arrays: list[np.ndarray] = []
    profile = None

    for band_name in BAND_ORDER:
        path = band_paths[band_name]
        with rasterio.open(path) as src:
            if (src.height, src.width) != target_shape:
                logger.info(f"Resampling {band_name} from {src.height}x{src.width} to {target_shape}")
                tmp = output_path.parent / f"_tmp_{band_name}.tif"
                resample_to_shape(path, target_shape, tmp)
                with rasterio.open(tmp) as r:
                    arrays.append(r.read(1))
                    if profile is None:
                        profile = r.profile.copy()
                tmp.unlink(missing_ok=True)
            else:
                arrays.append(src.read(1))
                if profile is None:
                    profile = src.profile.copy()

    profile.update(count=len(BAND_ORDER), dtype=rasterio.float32, driver="GTiff")
    stacked = np.stack(arrays).astype(np.float32)

    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(stacked)

    logger.info(f"Band stack saved to {output_path}")
    return output_path
