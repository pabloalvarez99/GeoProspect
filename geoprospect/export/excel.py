from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter


class ExcelExporter(BaseExporter):
    format_name = "excel"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        df = targets.drop(columns=["geometry"], errors="ignore")
        complete = self.output_dir / "ranking_complete.csv"
        df.to_csv(complete, index=False)
        top10 = self.output_dir / "top10_targets.csv"
        df.head(10).to_csv(top10, index=False)
        return [complete, top10]
