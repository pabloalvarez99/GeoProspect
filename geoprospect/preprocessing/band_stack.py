from __future__ import annotations
import logging
import math
from pathlib import Path
import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds
import rasterio.windows

logger = logging.getLogger(__name__)

BAND_ORDER = ["B02", "B04", "B08", "B11", "B12"]
_CHUNK = 1024  # pixels per side — keeps peak RAM under ~30 MB


_WGS84 = CRS.from_epsg(4326)


def _reproject_bbox(
    bbox: tuple[float, float, float, float],
    dst_crs: CRS,
) -> tuple[float, float, float, float]:
    """Reproject bbox from WGS84 to dst_crs if they differ."""
    if dst_crs and dst_crs != _WGS84:
        return transform_bounds(_WGS84, dst_crs, *bbox)
    return bbox


def _clamp_window(win: rasterio.windows.Window, full_width: int, full_height: int) -> rasterio.windows.Window:
    """Clamp a window to the image bounds."""
    col = max(0, int(win.col_off))
    row = max(0, int(win.row_off))
    right = min(int(win.col_off + win.width), full_width)
    bottom = min(int(win.row_off + win.height), full_height)
    w = right - col
    h = bottom - row
    if w <= 0 or h <= 0:
        raise ValueError(
            f"AOI bbox does not intersect the raster extent "
            f"(window col={win.col_off} row={win.row_off} w={win.width} h={win.height}, "
            f"raster {full_width}×{full_height})"
        )
    return rasterio.windows.Window(col, row, w, h)


# SCL values considered cloudy/invalid: no-data, saturated, cloud shadow,
# cloud medium probability, cloud high probability, thin cirrus.
_CLOUD_SCL = frozenset([0, 1, 3, 8, 9, 10])


def stack_bands(
    band_paths: dict[str, Path],
    output_path: Path,
    target_shape: tuple[int, int] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    scl_path: Path | None = None,
) -> Path:
    """
    Stack 5 Sentinel-2 bands into a single multi-band GeoTIFF.
    Uses windowed reading so only one 1024×1024 chunk is in RAM at a time.
    Resamples 20m bands (B11, B12) to 10m resolution inline — no temp files.

    If bbox=(minx, miny, maxx, maxy) is provided the output is cropped to that
    extent, which drastically reduces file size for small AOIs.
    target_shape is ignored when bbox is provided.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    first_path = band_paths[BAND_ORDER[0]]
    with rasterio.open(first_path) as src:
        profile = src.profile.copy()
        if bbox:
            # bbox arrives in WGS84 (map coordinates); reproject to the band's native CRS
            bbox_native = _reproject_bbox(bbox, src.crs)
            ref_win = _clamp_window(
                rasterio.windows.from_bounds(*bbox_native, transform=src.transform).round_lengths().round_offsets(),
                src.width, src.height,
            )
            target_shape = (int(ref_win.height), int(ref_win.width))
            # Cap to MAX_PX per side — auto-downsamples large AOIs so pipeline stays fast.
            # (1° AOI at 10 m ≈ 10000 px → capped to 2500 px = 40 m effective resolution)
            MAX_PX = 2500
            if target_shape[0] > MAX_PX or target_shape[1] > MAX_PX:
                scale = min(MAX_PX / target_shape[0], MAX_PX / target_shape[1])
                target_shape = (max(1, int(target_shape[0] * scale)), max(1, int(target_shape[1] * scale)))
                logger.info(f"AOI downsampled to {target_shape} (capped at {MAX_PX} px/side)")
            profile.update(transform=rasterio.windows.transform(ref_win, src.transform))
        else:
            ref_win = None
            if target_shape is None:
                target_shape = (src.height, src.width)

    # Precompute each band's AOI window in its own native resolution
    band_aoi_wins: dict[str, rasterio.windows.Window | None] = {}
    for band_name in BAND_ORDER:
        if bbox:
            with rasterio.open(band_paths[band_name]) as src:
                bbox_native = _reproject_bbox(bbox, src.crs)
                band_aoi_wins[band_name] = _clamp_window(
                    rasterio.windows.from_bounds(*bbox_native, transform=src.transform).round_lengths().round_offsets(),
                    src.width, src.height,
                )
        else:
            band_aoi_wins[band_name] = None

    # Precompute SCL AOI window (same logic as 20m bands)
    scl_aoi_win: rasterio.windows.Window | None = None
    if scl_path and Path(scl_path).exists() and bbox:
        with rasterio.open(scl_path) as src:
            bbox_native = _reproject_bbox(bbox, src.crs)
            scl_aoi_win = _clamp_window(
                rasterio.windows.from_bounds(*bbox_native, transform=src.transform).round_lengths().round_offsets(),
                src.width, src.height,
            )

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

                # Build cloud mask from SCL for this chunk
                cloud_mask: np.ndarray | None = None
                if scl_path and Path(scl_path).exists():
                    try:
                        with rasterio.open(scl_path) as src_scl:
                            aoi = scl_aoi_win
                            if aoi is not None:
                                scale_y = target_shape[0] / aoi.height
                                scale_x = target_shape[1] / aoi.width
                                src_win = rasterio.windows.Window(
                                    aoi.col_off + col_off / scale_x,
                                    aoi.row_off + row_off / scale_y,
                                    chunk_w / scale_x,
                                    chunk_h / scale_y,
                                )
                            else:
                                scale_y = target_shape[0] / src_scl.height
                                scale_x = target_shape[1] / src_scl.width
                                src_win = rasterio.windows.Window(
                                    col_off / scale_x, row_off / scale_y,
                                    chunk_w / scale_x, chunk_h / scale_y,
                                )
                            scl_chunk = src_scl.read(
                                1, window=src_win,
                                out_shape=(chunk_h, chunk_w),
                                resampling=Resampling.nearest,
                            )
                        cloud_mask = np.isin(scl_chunk, list(_CLOUD_SCL))
                    except Exception as e:
                        logger.warning(f"SCL cloud masking failed for chunk ({row_off},{col_off}): {e}")

                for band_idx, band_name in enumerate(BAND_ORDER, start=1):
                    with rasterio.open(band_paths[band_name]) as src:
                        aoi_win = band_aoi_wins[band_name]
                        if aoi_win is not None:
                            # Scale: 10m AOI shape vs this band's AOI shape
                            scale_y = target_shape[0] / aoi_win.height
                            scale_x = target_shape[1] / aoi_win.width
                            if abs(scale_y - 1.0) > 0.01 or abs(scale_x - 1.0) > 0.01:
                                # 20m band — offset into its AOI then resample to chunk size
                                src_win = rasterio.windows.Window(
                                    aoi_win.col_off + col_off / scale_x,
                                    aoi_win.row_off + row_off / scale_y,
                                    chunk_w / scale_x,
                                    chunk_h / scale_y,
                                )
                                data = src.read(
                                    1, window=src_win,
                                    out_shape=(chunk_h, chunk_w),
                                    resampling=Resampling.bilinear,
                                )
                            else:
                                # 10m band — direct offset into AOI
                                src_win = rasterio.windows.Window(
                                    aoi_win.col_off + col_off,
                                    aoi_win.row_off + row_off,
                                    chunk_w, chunk_h,
                                )
                                data = src.read(1, window=src_win)
                        else:
                            # No crop: original full-tile logic
                            scale_y = target_shape[0] / src.height
                            scale_x = target_shape[1] / src.width
                            if scale_y != 1.0 or scale_x != 1.0:
                                src_win = rasterio.windows.Window(
                                    col_off / scale_x, row_off / scale_y,
                                    chunk_w / scale_x, chunk_h / scale_y,
                                )
                                data = src.read(
                                    1, window=src_win,
                                    out_shape=(chunk_h, chunk_w),
                                    resampling=Resampling.bilinear,
                                )
                            else:
                                data = src.read(1, window=out_win)

                    data = data.astype(np.float32)
                    if cloud_mask is not None:
                        data[cloud_mask] = 0.0
                    dst.write(data, band_idx, window=out_win)

    logger.info(f"Band stack saved to {output_path} shape={target_shape}")
    return output_path


LANDSAT_BAND_ORDER = ["B02", "B04", "B05", "B06", "B07"]


def stack_landsat_bands(
    band_paths: dict[str, Path],
    output_path: Path,
    bbox: tuple | None = None,
) -> Path:
    """Stack Landsat 8/9 SR bands into multi-band GeoTIFF.

    Band order: [B02(blue), B04(red), B05(NIR), B06(SWIR1), B07(SWIR2)]
    All bands are 30m — no resampling needed.
    """
    from rasterio.windows import from_bounds

    present = [b for b in LANDSAT_BAND_ORDER if b in band_paths]
    if not present:
        raise ValueError("No Landsat bands found to stack")

    # Open first band to get reference CRS/transform
    with rasterio.open(band_paths[present[0]]) as ref:
        profile = ref.profile.copy()
        if bbox:
            # Reproject bbox to raster CRS
            bounds = transform_bounds("EPSG:4326", ref.crs, *[bbox[0], bbox[1], bbox[2], bbox[3]])
            window = from_bounds(*bounds, transform=ref.transform)
            window = window.intersection(rasterio.windows.Window(0, 0, ref.width, ref.height))
            transform = ref.window_transform(window)
            width = math.ceil(window.width)
            height = math.ceil(window.height)
        else:
            window = None
            transform = ref.transform
            width = ref.width
            height = ref.height

    profile.update(
        count=len(present),
        driver="GTiff",
        dtype="float32",
        transform=transform,
        width=width,
        height=height,
        compress="deflate",
        tiled=True,
        blockxsize=256,
        blockysize=256,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", **profile) as dst:
        for band_idx, band_key in enumerate(present, start=1):
            with rasterio.open(band_paths[band_key]) as src:
                if window:
                    data = src.read(1, window=window).astype(np.float32)
                else:
                    data = src.read(1).astype(np.float32)
                dst.write(data, band_idx)
    return output_path
