import numpy as np
import rasterio
from rasterio.enums import Resampling
import rasterio.windows
from pathlib import Path

_CHUNK = 1024  # pixels per side


def resample_to_shape(
    src_path: Path,
    target_shape: tuple[int, int],
    output_path: Path,
) -> Path:
    """Resample raster to target (height, width) using bilinear interpolation.
    Uses windowed I/O so peak RAM is proportional to chunk size, not full image.
    """
    with rasterio.open(src_path) as src:
        scale_y = target_shape[0] / src.height
        scale_x = target_shape[1] / src.width
        transform = src.transform * src.transform.scale(1 / scale_x, 1 / scale_y)
        profile = src.profile.copy()
        profile.update(
            height=target_shape[0],
            width=target_shape[1],
            transform=transform,
            driver="GTiff",
            dtype=rasterio.float32,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(src_path) as src:
        with rasterio.open(output_path, "w", **profile) as dst:
            for row_off in range(0, target_shape[0], _CHUNK):
                chunk_h = min(_CHUNK, target_shape[0] - row_off)
                for col_off in range(0, target_shape[1], _CHUNK):
                    chunk_w = min(_CHUNK, target_shape[1] - col_off)
                    src_win = rasterio.windows.Window(
                        col_off / scale_x,
                        row_off / scale_y,
                        chunk_w / scale_x,
                        chunk_h / scale_y,
                    )
                    out_win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)
                    data = src.read(
                        out_shape=(src.count, chunk_h, chunk_w),
                        window=src_win,
                        resampling=Resampling.bilinear,
                    )
                    dst.write(data.astype(np.float32), window=out_win)

    return output_path
