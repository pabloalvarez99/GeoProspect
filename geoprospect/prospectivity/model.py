from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
import rasterio.windows
from geoprospect.core.base import BaseProcessor, StageResult

logger = logging.getLogger(__name__)

_CHUNK = 1024


def _stretch_inplace(path: Path) -> None:
    """Stretch non-zero values to 2nd-98th percentile range → [0, 1]."""
    with rasterio.open(path, "r+") as ds:
        data = ds.read(1)
        mask = data > 0
        if mask.sum() < 10:
            return
        vals = data[mask]
        p2, p98 = float(np.percentile(vals, 2)), float(np.percentile(vals, 98))
        if p98 <= p2:
            return
        stretched = np.where(mask, np.clip((data - p2) / (p98 - p2), 0.0, 1.0), 0.0)
        ds.write(stretched.astype(np.float32), 1)


def normalize_raster(arr: np.ndarray) -> np.ndarray:
    """Min-max normalize to [0, 1]. Constant arrays return all zeros."""
    arr = arr.astype(np.float32)
    lo, hi = arr.min(), arr.max()
    if hi - lo < 1e-10:
        return np.zeros_like(arr)
    return ((arr - lo) / (hi - lo)).astype(np.float32)


def _global_minmax(path: Path) -> tuple[float, float]:
    """Single-pass min/max scan without loading the full array."""
    gmin, gmax = np.inf, -np.inf
    with rasterio.open(path) as src:
        h, w = src.height, src.width
        for row_off in range(0, h, _CHUNK):
            chunk_h = min(_CHUNK, h - row_off)
            for col_off in range(0, w, _CHUNK):
                chunk_w = min(_CHUNK, w - col_off)
                win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)
                data = src.read(1, window=win).astype(np.float32)
                gmin = min(gmin, float(data.min()))
                gmax = max(gmax, float(data.max()))
    return gmin, gmax


def compute_prospectivity(
    iron_oxide: np.ndarray,
    clay_mineral: np.ndarray,
    structural_density: np.ndarray,
    ndvi: np.ndarray,
    w_iron: float,
    w_clay: float,
    w_density: float,
    ndvi_threshold: float = 0.3,
    *,
    iron_range: tuple[float, float] | None = None,
    clay_range: tuple[float, float] | None = None,
    density_range: tuple[float, float] | None = None,
) -> np.ndarray:
    """
    Weighted overlay prospectivity model (chunk-friendly).
    Pixels with NDVI > threshold (vegetation) are masked to 0.
    Returns float32 score in [0, 1].
    Pre-computed ranges are used when provided (windowed mode).
    """
    def _norm(arr: np.ndarray, rng: tuple[float, float] | None) -> np.ndarray:
        lo, hi = rng if rng else (arr.min(), arr.max())
        span = hi - lo
        if span < 1e-10:
            return np.zeros_like(arr, dtype=np.float32)
        return np.clip((arr.astype(np.float32) - lo) / span, 0.0, 1.0)

    score = (
        w_iron * _norm(iron_oxide, iron_range)
        + w_clay * _norm(clay_mineral, clay_range)
        + w_density * _norm(structural_density, density_range)
    )
    score = np.clip(score, 0.0, 1.0).astype(np.float32)
    score[ndvi > ndvi_threshold] = 0.0
    return score


class ProspectivityStage(BaseProcessor):
    """Computes weighted overlay prospectivity score."""

    stage_name = "prospectivity"

    def __init__(self, output_dir: Path, indices_dir: Path, structural_dir: Path, config) -> None:
        super().__init__(output_dir)
        self.indices_dir = indices_dir
        self.structural_dir = structural_dir
        self.config = config  # AppConfig

    def expected_outputs(self) -> list[Path]:
        return [self.output_dir / "prospectivity.tif"]

    def process(self, **kwargs) -> StageResult:
        iron_path = self.indices_dir / "iron_oxide.tif"
        clay_path = self.indices_dir / "clay_mineral.tif"
        ndvi_path = self.indices_dir / "ndvi.tif"
        density_path = self.structural_dir / "structural_density.tif"

        # Pass 1: global min/max for stable normalisation across windows
        iron_range = _global_minmax(iron_path)
        clay_range = _global_minmax(clay_path)
        density_range = _global_minmax(density_path)

        w = self.config.prospectivity.weights

        with rasterio.open(iron_path) as ref:
            profile = ref.profile.copy()
            height, width = ref.height, ref.width

        profile.update(
            count=1, dtype=rasterio.float32, driver="GTiff",
            tiled=True, blockxsize=256, blockysize=256, compress="deflate",
        )
        out_path = self.output_dir / "prospectivity.tif"

        score_mean = score_max = score_min = None

        # Pass 2: windowed prospectivity scoring
        with rasterio.open(iron_path) as src_iron, \
             rasterio.open(clay_path) as src_clay, \
             rasterio.open(ndvi_path) as src_ndvi, \
             rasterio.open(density_path) as src_density, \
             rasterio.open(out_path, "w", **profile) as dst:

            for row_off in range(0, height, _CHUNK):
                chunk_h = min(_CHUNK, height - row_off)
                for col_off in range(0, width, _CHUNK):
                    chunk_w = min(_CHUNK, width - col_off)
                    win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)

                    # structural_density may be lower resolution — resample on read
                    def _read(src, win):
                        if src.height == height and src.width == width:
                            return src.read(1, window=win).astype(np.float32)
                        scale_y = height / src.height
                        scale_x = width / src.width
                        src_win = rasterio.windows.Window(
                            col_off / scale_x, row_off / scale_y,
                            chunk_w / scale_x, chunk_h / scale_y,
                        )
                        return src.read(
                            1, window=src_win,
                            out_shape=(chunk_h, chunk_w),
                            resampling=rasterio.enums.Resampling.bilinear,
                        ).astype(np.float32)

                    chunk = compute_prospectivity(
                        iron_oxide=src_iron.read(1, window=win).astype(np.float32),
                        clay_mineral=src_clay.read(1, window=win).astype(np.float32),
                        structural_density=_read(src_density, win),
                        ndvi=src_ndvi.read(1, window=win).astype(np.float32),
                        w_iron=w.iron_oxide,
                        w_clay=w.clay_mineral,
                        w_density=w.structural_density,
                        ndvi_threshold=self.config.spectral_indices.ndvi_vegetation_threshold,
                        iron_range=iron_range,
                        clay_range=clay_range,
                        density_range=density_range,
                    )
                    dst.write(chunk, 1, window=win)

                    cm, cx, cn = chunk.mean(), chunk.max(), chunk.min()
                    score_mean = cm if score_mean is None else (score_mean + cm) / 2
                    score_max = cx if score_max is None else max(score_max, cx)
                    score_min = cn if score_min is None else min(score_min, cn)

        stats = {"mean": float(score_mean), "max": float(score_max), "min": float(score_min)}
        logger.info(f"Prospectivity: mean={stats['mean']:.3f}, max={stats['max']:.3f}")

        # Pass 3: stretch output to full [0,1] range for discriminating scores
        _stretch_inplace(out_path)

        return StageResult(stage_name=self.stage_name, output_paths={"prospectivity": out_path}, metadata=stats)
