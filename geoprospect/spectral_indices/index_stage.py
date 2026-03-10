from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
import rasterio.windows
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.spectral_indices.ndvi import compute_ndvi
from geoprospect.spectral_indices.iron_oxide import compute_iron_oxide
from geoprospect.spectral_indices.clay_mineral import compute_clay_mineral
from geoprospect.spectral_indices.hydroxyl import compute_hydroxyl
from geoprospect.spectral_indices.ferrous import compute_ferrous

logger = logging.getLogger(__name__)

# Band indices in stack (1-based, rasterio convention): B02=1, B04=2, B08=3, B11=4, B12=5
BAND_IDX = {"B02": 1, "B04": 2, "B08": 3, "B11": 4, "B12": 5}
_CHUNK = 1024


class SpectralIndexStage(BaseProcessor):
    """Computes NDVI, Iron Oxide Ratio, Clay Mineral Ratio from band stack."""

    stage_name = "spectral_indices"

    def __init__(self, output_dir: Path, band_stack_path: Path, landsat_stack_path: Path | None = None) -> None:
        super().__init__(output_dir)
        self.band_stack_path = band_stack_path
        self.landsat_stack_path = landsat_stack_path

    def expected_outputs(self) -> list[Path]:
        outputs = [
            self.output_dir / "ndvi.tif",
            self.output_dir / "iron_oxide.tif",
            self.output_dir / "clay_mineral.tif",
        ]
        if self.landsat_stack_path is not None:
            outputs += [
                self.output_dir / "hydroxyl.tif",
                self.output_dir / "ferrous.tif",
            ]
        return outputs

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.band_stack_path) as src:
            profile = src.profile.copy()
            height, width = src.height, src.width

        profile.update(
            count=1, dtype=rasterio.float32, driver="GTiff",
            tiled=True, blockxsize=256, blockysize=256, compress="deflate",
        )

        output_paths = {
            "ndvi": self.output_dir / "ndvi.tif",
            "iron_oxide": self.output_dir / "iron_oxide.tif",
            "clay_mineral": self.output_dir / "clay_mineral.tif",
        }

        total_chunks = ((height + _CHUNK - 1) // _CHUNK) * ((width + _CHUNK - 1) // _CHUNK)
        logger.info(f"Spectral indices: {height}×{width} px, {total_chunks} chunks")

        # Pixels with blue reflectance > 40% (DN > 4000) are likely clouds/snow.
        # Mask them to 0 so they don't bias spectral index statistics.
        CLOUD_THRESHOLD_DN = 4000.0

        with rasterio.open(self.band_stack_path) as src, \
             rasterio.open(output_paths["ndvi"], "w", **profile) as dst_ndvi, \
             rasterio.open(output_paths["iron_oxide"], "w", **profile) as dst_iron, \
             rasterio.open(output_paths["clay_mineral"], "w", **profile) as dst_clay:

            for row_off in range(0, height, _CHUNK):
                chunk_h = min(_CHUNK, height - row_off)
                for col_off in range(0, width, _CHUNK):
                    chunk_w = min(_CHUNK, width - col_off)
                    win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)

                    b02 = src.read(BAND_IDX["B02"], window=win).astype(np.float32)
                    b04 = src.read(BAND_IDX["B04"], window=win).astype(np.float32)
                    b08 = src.read(BAND_IDX["B08"], window=win).astype(np.float32)
                    b11 = src.read(BAND_IDX["B11"], window=win).astype(np.float32)
                    b12 = src.read(BAND_IDX["B12"], window=win).astype(np.float32)

                    # Cloud mask: True where cloud/snow (B02 high reflectance)
                    cloud = b02 > CLOUD_THRESHOLD_DN

                    ndvi = compute_ndvi(nir=b08, red=b04)
                    iron = compute_iron_oxide(b04=b04, b02=b02)
                    clay = compute_clay_mineral(b11=b11, b12=b12)

                    # Zero out cloudy pixels
                    ndvi[cloud] = 0.0
                    iron[cloud] = 0.0
                    clay[cloud] = 0.0

                    dst_ndvi.write(ndvi, 1, window=win)
                    dst_iron.write(iron, 1, window=win)
                    dst_clay.write(clay, 1, window=win)

        # Log estimated cloud coverage
        try:
            with rasterio.open(self.band_stack_path) as src:
                b02_full = src.read(BAND_IDX["B02"], out_shape=(256, 256)).astype(np.float32)
                cloud_pct = float((b02_full > CLOUD_THRESHOLD_DN).mean() * 100)
                logger.info(f"Estimated cloud/snow coverage: {cloud_pct:.1f}%")
        except Exception:
            pass

        for name, path in output_paths.items():
            logger.info(f"Saved {name} → {path}")

        # Landsat-derived indices (optional)
        if self.landsat_stack_path is not None:
            # Band order in stack: B02=1, B04=2, B05=3, B06=4, B07=5
            LANDSAT_B06 = 4  # SWIR1
            LANDSAT_B07 = 5  # SWIR2
            LANDSAT_B05 = 3  # NIR
            landsat_outputs = {
                "hydroxyl": self.output_dir / "hydroxyl.tif",
                "ferrous": self.output_dir / "ferrous.tif",
            }
            with rasterio.open(self.landsat_stack_path) as ls_src:
                ls_profile = ls_src.profile.copy()
                ls_profile.update(
                    count=1, dtype=rasterio.float32, driver="GTiff",
                    tiled=True, blockxsize=256, blockysize=256, compress="deflate",
                )
                with rasterio.open(landsat_outputs["hydroxyl"], "w", **ls_profile) as dst_hyd, \
                     rasterio.open(landsat_outputs["ferrous"], "w", **ls_profile) as dst_fer:
                    for row_off in range(0, ls_src.height, _CHUNK):
                        chunk_h = min(_CHUNK, ls_src.height - row_off)
                        for col_off in range(0, ls_src.width, _CHUNK):
                            chunk_w = min(_CHUNK, ls_src.width - col_off)
                            win = rasterio.windows.Window(col_off, row_off, chunk_w, chunk_h)
                            b05 = ls_src.read(LANDSAT_B05, window=win).astype(np.float32)
                            b06 = ls_src.read(LANDSAT_B06, window=win).astype(np.float32)
                            b07 = ls_src.read(LANDSAT_B07, window=win).astype(np.float32)
                            hyd = compute_hydroxyl(swir1=b06, swir2=b07)
                            fer = compute_ferrous(nir=b05, swir1=b06)
                            dst_hyd.write(hyd, 1, window=win)
                            dst_fer.write(fer, 1, window=win)
            for name, path in landsat_outputs.items():
                logger.info(f"Saved {name} → {path}")
            output_paths.update(landsat_outputs)

        return StageResult(stage_name=self.stage_name, output_paths=output_paths)
