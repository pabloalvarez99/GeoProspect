from __future__ import annotations
import shutil
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter


class QGISExporter(BaseExporter):
    format_name = "qgis"

    def export(
        self,
        targets: gpd.GeoDataFrame,
        prospectivity_path: Path | None = None,
        lineaments_path: Path | None = None,
        **kwargs,
    ) -> list[Path]:
        out = self.output_dir
        created = []
        if prospectivity_path and Path(prospectivity_path).exists():
            dst = out / "prospectivity.tif"
            shutil.copy2(prospectivity_path, dst)
            created.append(dst)
        gpkg_path = out / "targets.gpkg"
        targets.to_file(gpkg_path, driver="GPKG")
        created.append(gpkg_path)
        if lineaments_path and Path(lineaments_path).exists():
            shp_path = out / "lineaments.shp"
            gdf = gpd.read_file(lineaments_path)
            gdf.to_file(shp_path)
            created.append(shp_path)
        return created
