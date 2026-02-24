import numpy as np
import rasterio
from rasterio.enums import Resampling
from pathlib import Path


def resample_to_shape(
    src_path: Path,
    target_shape: tuple[int, int],
    output_path: Path,
) -> Path:
    """Resample raster to target (height, width) using bilinear interpolation."""
    with rasterio.open(src_path) as src:
        data = src.read(
            out_shape=(src.count, target_shape[0], target_shape[1]),
            resampling=Resampling.bilinear,
        )
        scale_y = target_shape[0] / src.height
        scale_x = target_shape[1] / src.width
        transform = src.transform * src.transform.scale(1 / scale_x, 1 / scale_y)
        profile = src.profile.copy()
        profile.update(height=target_shape[0], width=target_shape[1], transform=transform, driver="GTiff")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(data)
    return output_path
