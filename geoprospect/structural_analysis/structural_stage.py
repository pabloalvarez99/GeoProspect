from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.structural_analysis.hillshade import compute_multidirectional_hillshade
from geoprospect.structural_analysis.lineament import detect_lineaments_array, edges_to_geodataframe
from geoprospect.structural_analysis.density import compute_lineament_density

logger = logging.getLogger(__name__)


class StructuralAnalysisStage(BaseProcessor):
    """Generates hillshade, lineaments, and structural density from DEM."""

    stage_name = "structural_analysis"

    def __init__(self, output_dir: Path, dem_path: Path, config) -> None:
        super().__init__(output_dir)
        self.dem_path = dem_path
        self.config = config  # StructuralConfig

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "hillshade.tif",
            self.output_dir / "lineaments.gpkg",
            self.output_dir / "structural_density.tif",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.dem_path) as src:
            dem = src.read(1).astype(np.float32)
            transform = src.transform
            crs = src.crs.to_string()
            cell_size = abs(src.transform.a)
            profile = src.profile.copy()

        shade = compute_multidirectional_hillshade(
            dem, self.config.hillshade_azimuths, cell_size=cell_size
        )
        shade_path = self.output_dir / "hillshade.tif"
        profile.update(count=1, dtype=rasterio.float32, driver="GTiff")
        with rasterio.open(shade_path, "w", **profile) as dst:
            dst.write(shade, 1)

        edges = detect_lineaments_array(
            shade,
            sigma=self.config.canny_sigma,
            low_threshold=self.config.canny_low_threshold,
            high_threshold=self.config.canny_high_threshold,
        )
        lines_gdf = edges_to_geodataframe(edges, transform, crs)
        lines_path = self.output_dir / "lineaments.gpkg"
        lines_gdf.to_file(lines_path, driver="GPKG")

        bandwidth_px = self.config.kde_bandwidth / cell_size
        density = compute_lineament_density(edges, bandwidth_px=bandwidth_px)
        density_path = self.output_dir / "structural_density.tif"
        with rasterio.open(density_path, "w", **profile) as dst:
            dst.write(density, 1)

        logger.info(f"Structural analysis complete: {len(lines_gdf)} lineaments detected")
        return StageResult(
            stage_name=self.stage_name,
            output_paths={
                "hillshade": shade_path,
                "lineaments": lines_path,
                "structural_density": density_path,
            },
            metadata={"lineament_count": len(lines_gdf)},
        )
