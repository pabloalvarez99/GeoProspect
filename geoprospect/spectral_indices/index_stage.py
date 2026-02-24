from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.spectral_indices.ndvi import compute_ndvi
from geoprospect.spectral_indices.iron_oxide import compute_iron_oxide
from geoprospect.spectral_indices.clay_mineral import compute_clay_mineral

logger = logging.getLogger(__name__)

# Band indices in stack (1-based, rasterio convention): B02=1, B04=2, B08=3, B11=4, B12=5
BAND_IDX = {"B02": 1, "B04": 2, "B08": 3, "B11": 4, "B12": 5}


class SpectralIndexStage(BaseProcessor):
    """Computes NDVI, Iron Oxide Ratio, Clay Mineral Ratio from band stack."""

    stage_name = "spectral_indices"

    def __init__(self, output_dir: Path, band_stack_path: Path) -> None:
        super().__init__(output_dir)
        self.band_stack_path = band_stack_path

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "ndvi.tif",
            self.output_dir / "iron_oxide.tif",
            self.output_dir / "clay_mineral.tif",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.band_stack_path) as src:
            profile = src.profile.copy()
            profile.update(count=1, dtype=rasterio.float32, driver="GTiff")
            b02 = src.read(BAND_IDX["B02"]).astype(np.float32)
            b04 = src.read(BAND_IDX["B04"]).astype(np.float32)
            b08 = src.read(BAND_IDX["B08"]).astype(np.float32)
            b11 = src.read(BAND_IDX["B11"]).astype(np.float32)
            b12 = src.read(BAND_IDX["B12"]).astype(np.float32)

        indices = {
            "ndvi": compute_ndvi(nir=b08, red=b04),
            "iron_oxide": compute_iron_oxide(b04=b04, b02=b02),
            "clay_mineral": compute_clay_mineral(b11=b11, b12=b12),
        }

        output_paths: dict[str, Path] = {}
        for name, arr in indices.items():
            out_path = self.output_dir / f"{name}.tif"
            with rasterio.open(out_path, "w", **profile) as dst:
                dst.write(arr, 1)
            output_paths[name] = out_path
            logger.info(f"Saved {name} → {out_path}")

        return StageResult(stage_name=self.stage_name, output_paths=output_paths)
