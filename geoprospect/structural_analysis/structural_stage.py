from __future__ import annotations
import gc
import logging
import math
from pathlib import Path
import numpy as np
import rasterio
import rasterio.windows
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_bounds as transform_from_bounds
from rasterio.warp import transform_bounds
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.structural_analysis.hillshade import compute_multidirectional_hillshade
from geoprospect.structural_analysis.lineament import detect_lineaments_array
from geoprospect.structural_analysis.density import compute_lineament_density
from geoprospect.structural_analysis.sar_structural import sar_to_structural_density, fuse_density_rasters

logger = logging.getLogger(__name__)

_WGS84 = CRS.from_epsg(4326)
_MAX_PX = 1500  # cap DEM at 1500×1500 to bound peak RAM during hillshade (~54 MB vs ~400 MB)


class StructuralAnalysisStage(BaseProcessor):
    """Generates hillshade, lineaments, and structural density from DEM."""

    stage_name = "structural_analysis"

    def __init__(self, output_dir: Path, dem_path: Path, config, bbox=None, sar_paths: dict | None = None) -> None:
        super().__init__(output_dir)
        self.dem_path = dem_path
        self.config = config  # StructuralConfig
        self.bbox = bbox  # (lon_min, lat_min, lon_max, lat_max) in WGS84
        self.sar_paths = sar_paths  # {"VV": Path, "VH": Path} or None

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "hillshade.tif",
            self.output_dir / "structural_density.tif",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.dem_path) as src:
            profile = src.profile.copy()
            is_geographic = bool(src.crs and src.crs.is_geographic)

            # Compute crop window from AOI bbox if provided
            win = None
            if self.bbox:
                if is_geographic:
                    bbox_native = self.bbox
                else:
                    bbox_native = transform_bounds(_WGS84, src.crs, *self.bbox)
                raw_win = rasterio.windows.from_bounds(*bbox_native, transform=src.transform)
                col = max(0, int(raw_win.col_off))
                row = max(0, int(raw_win.row_off))
                right = min(int(raw_win.col_off + raw_win.width), src.width)
                bottom = min(int(raw_win.row_off + raw_win.height), src.height)
                if right > col and bottom > row:
                    win = rasterio.windows.Window(col, row, right - col, bottom - row)

            crop_h = int(win.height) if win else src.height
            crop_w = int(win.width) if win else src.width

            # Cap to _MAX_PX to bound peak RAM during hillshade (6+ simultaneous arrays)
            if crop_h > _MAX_PX or crop_w > _MAX_PX:
                scale = min(_MAX_PX / crop_h, _MAX_PX / crop_w)
                out_h = max(1, int(crop_h * scale))
                out_w = max(1, int(crop_w * scale))
                logger.info(f"DEM downsampled from {crop_h}×{crop_w} to {out_h}×{out_w}")
            else:
                out_h, out_w = crop_h, crop_w

            dem = src.read(
                1, window=win,
                out_shape=(out_h, out_w),
                resampling=Resampling.bilinear,
            ).astype(np.float32)

            # Build output geotransform from crop bounds
            if win:
                b = rasterio.windows.bounds(win, src.transform)
            else:
                b = (src.bounds.left, src.bounds.bottom, src.bounds.right, src.bounds.top)
            out_transform = transform_from_bounds(b[0], b[1], b[2], b[3], out_w, out_h)
            cell_size_raw = abs(out_transform.a)

            # Convert cell size to metres for KDE bandwidth and hillshade slope
            if is_geographic:
                center_lat = (src.bounds.top + src.bounds.bottom) / 2.0
                cell_size_m = cell_size_raw * 111_320 * math.cos(math.radians(abs(center_lat)))
            else:
                cell_size_m = cell_size_raw

            profile.update(
                count=1, dtype=rasterio.float32, driver="GTiff",
                height=out_h, width=out_w, transform=out_transform,
                nodata=None,  # clear SRTM int16 nodata; hillshade/density have no nodata
                tiled=True, blockxsize=256, blockysize=256, compress="deflate",
            )

        shade = compute_multidirectional_hillshade(
            dem, self.config.hillshade_azimuths, cell_size=cell_size_m
        )
        del dem; gc.collect()  # free DEM before hillshade write + edge detection

        shade_path = self.output_dir / "hillshade.tif"
        with rasterio.open(shade_path, "w", **profile) as dst:
            dst.write(shade, 1)

        edges = detect_lineaments_array(
            shade,
            sigma=self.config.canny_sigma,
            low_threshold=self.config.canny_low_threshold,
            high_threshold=self.config.canny_high_threshold,
        )
        del shade; gc.collect()  # free hillshade before KDE

        bandwidth_px = self.config.kde_bandwidth / cell_size_m
        density = compute_lineament_density(edges, bandwidth_px=bandwidth_px)
        del edges; gc.collect()  # free edge mask before density write

        dem_density_path = self.output_dir / "structural_density_dem.tif"
        with rasterio.open(dem_density_path, "w", **profile) as dst:
            dst.write(density, 1)

        # Optionally fuse with SAR-derived structural density
        if self.sar_paths and "VV" in self.sar_paths and "VH" in self.sar_paths:
            sar_density_path = self.output_dir / "structural_density_sar.tif"
            sar_to_structural_density(
                self.sar_paths["VV"],
                self.sar_paths["VH"],
                sar_density_path,
            )
            density_path = self.output_dir / "structural_density.tif"
            fuse_density_rasters(dem_density_path, sar_density_path, density_path)
            logger.info("SAR + DEM structural density fused")
        else:
            density_path = self.output_dir / "structural_density.tif"
            dem_density_path.rename(density_path)

        logger.info("Structural analysis complete")
        return StageResult(
            stage_name=self.stage_name,
            output_paths={
                "hillshade": shade_path,
                "structural_density": density_path,
            },
        )
