"""Tests for geoprospect.export.qgis."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
import geopandas as gpd
from shapely.geometry import Point
from pathlib import Path
from geoprospect.export.qgis import QGISExporter


def _make_targets(n: int = 3) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"rank": range(1, n + 1), "score": [0.9, 0.8, 0.7], "geometry": [Point(0, 0)] * n},
        crs="EPSG:4326",
    )


def _make_tif(path: Path) -> None:
    transform = from_bounds(0, 0, 1, 1, 10, 10)
    with rasterio.open(
        path, "w", driver="GTiff", height=10, width=10,
        count=1, dtype="float32", crs="EPSG:4326", transform=transform,
    ) as dst:
        dst.write(np.ones((1, 10, 10), dtype="float32"))


def test_qgis_export_creates_gpkg(tmp_path):
    exporter = QGISExporter(output_dir=tmp_path)
    result = exporter.export(_make_targets())
    gpkg = tmp_path / "targets.gpkg"
    assert gpkg in result
    assert gpkg.exists()


def test_qgis_export_copies_prospectivity_tif(tmp_path):
    src_tif = tmp_path / "prosp.tif"
    _make_tif(src_tif)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    exporter = QGISExporter(output_dir=out_dir)
    result = exporter.export(_make_targets(), prospectivity_path=src_tif)
    assert (out_dir / "prospectivity.tif").exists()


def test_qgis_export_skips_missing_prospectivity(tmp_path):
    exporter = QGISExporter(output_dir=tmp_path)
    result = exporter.export(_make_targets(), prospectivity_path=tmp_path / "missing.tif")
    # targets.gpkg always created; prospectivity.tif skipped if missing
    assert (tmp_path / "targets.gpkg").exists()
    assert not (tmp_path / "prospectivity.tif").exists()


def test_qgis_export_includes_lineaments(tmp_path):
    from shapely.geometry import LineString
    lines = gpd.GeoDataFrame(
        {"id": [0], "geometry": [LineString([(0, 0), (1, 1), (2, 0)])]},
        crs="EPSG:4326",
    )
    lines_path = tmp_path / "lineaments.gpkg"
    lines.to_file(lines_path, driver="GPKG")

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    exporter = QGISExporter(output_dir=out_dir)
    result = exporter.export(_make_targets(), lineaments_path=lines_path)
    assert any("lineaments" in str(p) for p in result)
