from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult

logger = logging.getLogger(__name__)


def normalize_raster(arr: np.ndarray) -> np.ndarray:
    """Min-max normalize to [0, 1]. Constant arrays return all zeros."""
    arr = arr.astype(np.float32)
    min_val, max_val = arr.min(), arr.max()
    if max_val - min_val < 1e-10:
        return np.zeros_like(arr)
    return ((arr - min_val) / (max_val - min_val)).astype(np.float32)


def compute_prospectivity(
    iron_oxide: np.ndarray,
    clay_mineral: np.ndarray,
    structural_density: np.ndarray,
    ndvi: np.ndarray,
    w_iron: float,
    w_clay: float,
    w_density: float,
    ndvi_threshold: float = 0.3,
) -> np.ndarray:
    """
    Weighted overlay prospectivity model.
    Pixels with NDVI > threshold (vegetation) are masked to 0.
    Returns float32 score in [0, 1].
    """
    iron_n = normalize_raster(iron_oxide)
    clay_n = normalize_raster(clay_mineral)
    density_n = normalize_raster(structural_density)

    score = w_iron * iron_n + w_clay * clay_n + w_density * density_n
    score = np.clip(score, 0.0, 1.0).astype(np.float32)

    # Mask vegetation
    vegetation_mask = ndvi > ndvi_threshold
    score[vegetation_mask] = 0.0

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
        def read_tif(path: Path) -> tuple[np.ndarray, dict]:
            with rasterio.open(path) as src:
                return src.read(1).astype(np.float32), src.profile.copy()

        iron, profile = read_tif(self.indices_dir / "iron_oxide.tif")
        clay, _ = read_tif(self.indices_dir / "clay_mineral.tif")
        density, _ = read_tif(self.structural_dir / "structural_density.tif")
        ndvi, _ = read_tif(self.indices_dir / "ndvi.tif")

        w = self.config.prospectivity.weights
        score = compute_prospectivity(
            iron_oxide=iron,
            clay_mineral=clay,
            structural_density=density,
            ndvi=ndvi,
            w_iron=w.iron_oxide,
            w_clay=w.clay_mineral,
            w_density=w.structural_density,
            ndvi_threshold=self.config.spectral_indices.ndvi_vegetation_threshold,
        )

        out_path = self.output_dir / "prospectivity.tif"
        profile.update(count=1, dtype=rasterio.float32, driver="GTiff")
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(score, 1)

        stats = {"mean": float(score.mean()), "max": float(score.max()), "min": float(score.min())}
        logger.info(f"Prospectivity: mean={stats['mean']:.3f}, max={stats['max']:.3f}")
        return StageResult(stage_name=self.stage_name, output_paths={"prospectivity": out_path}, metadata=stats)
