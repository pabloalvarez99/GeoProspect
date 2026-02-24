import pandas as pd
import geopandas as gpd
from pathlib import Path
from shapely.geometry import Polygon
from geoprospect.export.datamine import DatamineExporter
from geoprospect.export.vulcan import VulcanExporter
from geoprospect.export.excel import ExcelExporter


def make_targets_gdf():
    return gpd.GeoDataFrame({
        "rank": [1, 2],
        "score_mean": [0.85, 0.72],
        "score_max": [0.92, 0.80],
        "area_ha": [12.5, 8.3],
        "x_centroid": [700500.0, 702000.0],
        "y_centroid": [-3299500.0, -3298000.0],
        "geometry": [
            Polygon([(700400, -3299600), (700600, -3299600), (700600, -3299400), (700400, -3299400)]),
            Polygon([(701900, -3298100), (702100, -3298100), (702100, -3297900), (701900, -3297900)]),
        ],
    }, crs="EPSG:32719")


def test_datamine_export_creates_csv(tmp_path):
    exp = DatamineExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    assert len(files) == 1
    df = pd.read_csv(files[0])
    assert set(["ID", "X", "Y", "Score", "Area_ha"]).issubset(df.columns)
    assert len(df) == 2


def test_vulcan_export_creates_csv(tmp_path):
    exp = VulcanExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    csv_files = [f for f in files if f.suffix == ".csv"]
    assert len(csv_files) >= 1
    df = pd.read_csv(csv_files[0])
    assert "X" in df.columns and "Y" in df.columns


def test_excel_export_creates_csvs(tmp_path):
    exp = ExcelExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    assert len(files) == 2  # ranking_complete + top10
