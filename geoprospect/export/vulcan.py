from __future__ import annotations
from pathlib import Path
import numpy as np
import geopandas as gpd
from geoprospect.core.base import BaseExporter


class VulcanExporter(BaseExporter):
    format_name = "vulcan"

    def export(
        self,
        targets: gpd.GeoDataFrame,
        prospectivity_path: Path | None = None,
        **kwargs,
    ) -> list[Path]:
        created = []
        csv = self.output_dir / "targets_vulcan.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean", "area_ha"]].copy()
        df.rename(columns={
            "rank": "ID",
            "x_centroid": "X",
            "y_centroid": "Y",
            "score_mean": "Score",
        }, inplace=True)
        df["Type"] = "POINT"
        df.to_csv(csv, index=False)
        created.append(csv)
        if prospectivity_path and Path(prospectivity_path).exists():
            import rasterio
            import pandas as pd
            grid_csv = self.output_dir / "prospectivity_grid.csv"
            with rasterio.open(prospectivity_path) as src:
                data = src.read(1)
                rows, cols = np.where(data > 0)
                xs, ys = rasterio.transform.xy(src.transform, rows, cols)
            pd.DataFrame({"X": xs, "Y": ys, "Score": data[rows, cols]}).to_csv(grid_csv, index=False)
            created.append(grid_csv)
        return created
