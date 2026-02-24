from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter


class DatamineExporter(BaseExporter):
    format_name = "datamine"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        csv = self.output_dir / "targets_datamine.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean", "area_ha"]].copy()
        df.rename(columns={
            "rank": "ID",
            "x_centroid": "X",
            "y_centroid": "Y",
            "score_mean": "Score",
            "area_ha": "Area_ha",
        }, inplace=True)
        df.to_csv(csv, index=False)
        return [csv]
