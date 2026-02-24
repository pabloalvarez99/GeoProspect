from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from rasterio.enums import Resampling
import rasterio.windows

logger = logging.getLogger(__name__)

BAND_ORDER = ["B02", "B04", "B08", "B11", "B12"]
_CHUNK = 1024  # pixels per side — keeps peak RAM under ~30 MB


def stack_bands(
    band_paths: dict[str, Path],
    output_path: Path,
    target_shape: tuple[int, int],
) -> Path:
    """
    Stack 5 Sentinel-2 bands into a single multi-band GeoTIFF.
    Uses windowed reading so only one 1024×1024 chunk is in RAM at a time.
    Resamples 20m bands (B11, B12) to target_shape inline — no temp files.
    target_shape: (height, width) of 10m bands.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Build output profile from first native-resolution band
    first_path = band_paths[BAND_ORDER[0]]
    with rasterio.open(first_path) as src:
        profile = src.profile.copy()

    profile.update(
        count=len(BAND_ORDER),
        dtype=rasterio.float32,
        driver="GTiff",
        height=target_shape[0],
        width=target_shape[1],
        tiled=True,
        blockxsize=_CHUNK,
        blockysize=_CHUNK,
    )

    with rasterio.open(output_path, "w", **profile) as dst:
        for row_off in range(0, target_shape[0], _CHUNK):
            chunk_h = min(_CHUNK, target_shape[0] - row_off)
            for col_off in range(0, target_shape[1], _CHUNK):
                chunk_w = min(_CHUNK, target_shape[1] - col_off)
                out_win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)

                for band_idx, band_name in enumerate(BAND_ORDER, start=1):
                    with rasterio.open(band_paths[band_name]) as src:
                        scale_y = target_shape[0] / src.height
                        scale_x = target_shape[1] / src.width
                        if scale_y != 1.0 or scale_x != 1.0:
                            # 20 m band — map output window back to source coords
                            src_win = rasterio.windows.Window(
                                col_off / scale_x,
                                row_off / scale_y,
                                chunk_w / scale_x,
                                chunk_h / scale_y,
                            )
                            data = src.read(
                                1,
                                window=src_win,
                                out_shape=(chunk_h, chunk_w),
                                resampling=Resampling.bilinear,
                            )
                        else:
                            data = src.read(1, window=out_win)

                    dst.write(data.astype(np.float32), band_idx, window=out_win)

    logger.info(f"Band stack saved to {output_path}")
    return output_path
