"""Coverage for leapfrog, vulcan exporters and spectral base_index."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from pathlib import Path
import geopandas as gpd
from shapely.geometry import Point

from geoprospect.export.leapfrog import LeapfrogExporter
from geoprospect.export.vulcan import VulcanExporter
from geoprospect.spectral_indices.base_index import BaseIndex


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_targets(n: int = 3) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "rank": list(range(1, n + 1)),
            "score_mean": [0.9, 0.8, 0.7][:n],
            "x_centroid": [-70.0, -70.1, -70.2][:n],
            "y_centroid": [-30.0, -30.1, -30.2][:n],
            "area_ha": [5.0, 3.0, 1.0][:n],
            "geometry": [Point(0, 0)] * n,
        },
        crs="EPSG:4326",
    )


def _make_tif(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(0, 0, 1, 1, 10, 10)
    data = (np.random.rand(10, 10) * 0.8 + 0.1).astype("float32")
    with rasterio.open(
        path, "w", driver="GTiff", height=10, width=10,
        count=1, dtype="float32", crs="EPSG:4326", transform=transform,
    ) as dst:
        dst.write(data, 1)


# ---------------------------------------------------------------------------
# LeapfrogExporter
# ---------------------------------------------------------------------------

def test_leapfrog_creates_shp_and_csv(tmp_path):
    exp = LeapfrogExporter(output_dir=tmp_path)
    result = exp.export(_make_targets())
    assert (tmp_path / "targets.shp").exists()
    assert (tmp_path / "targets_xyz.csv").exists()
    assert len(result) == 2


def test_leapfrog_csv_has_xyz_columns(tmp_path):
    import pandas as pd
    exp = LeapfrogExporter(output_dir=tmp_path)
    exp.export(_make_targets())
    df = pd.read_csv(tmp_path / "targets_xyz.csv")
    assert {"X", "Y", "Z", "Score"}.issubset(df.columns)


# ---------------------------------------------------------------------------
# VulcanExporter
# ---------------------------------------------------------------------------

def test_vulcan_creates_csv(tmp_path):
    exp = VulcanExporter(output_dir=tmp_path)
    result = exp.export(_make_targets())
    assert (tmp_path / "targets_vulcan.csv").exists()


def test_vulcan_csv_has_required_columns(tmp_path):
    import pandas as pd
    exp = VulcanExporter(output_dir=tmp_path)
    exp.export(_make_targets())
    df = pd.read_csv(tmp_path / "targets_vulcan.csv")
    assert {"ID", "X", "Y", "Score", "Type"}.issubset(df.columns)


def test_vulcan_exports_prospectivity_grid(tmp_path):
    tif = tmp_path / "prosp.tif"
    _make_tif(tif)
    out = tmp_path / "out"
    out.mkdir()
    exp = VulcanExporter(output_dir=out)
    result = exp.export(_make_targets(), prospectivity_path=tif)
    assert (out / "prospectivity_grid.csv").exists()
    assert len(result) == 2


# ---------------------------------------------------------------------------
# BaseIndex — abstract class via concrete subclass
# ---------------------------------------------------------------------------

def test_base_index_subclass_contract():
    class MyIndex(BaseIndex):
        @property
        def name(self) -> str:
            return "my_index"

        def compute(self, **bands):
            return bands["b1"]

    idx = MyIndex()
    arr = np.ones((5, 5))
    result = idx.compute(b1=arr)
    assert result.shape == (5, 5)
    assert idx.name == "my_index"
