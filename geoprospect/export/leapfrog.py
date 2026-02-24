from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter


class LeapfrogExporter(BaseExporter):
    format_name = "leapfrog"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        out = self.output_dir
        created = []
        shp = out / "targets.shp"
        targets.to_file(shp)
        created.append(shp)
        csv = out / "targets_xyz.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean"]].copy()
        df.rename(columns={"x_centroid": "X", "y_centroid": "Y", "score_mean": "Score"}, inplace=True)
        df["Z"] = 0.0
        df.to_csv(csv, index=False)
        created.append(csv)
        return created
