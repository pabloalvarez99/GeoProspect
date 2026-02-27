"""Tests that sample_index_values samples rasters correctly."""
import numpy as np
import pytest
from pathlib import Path
import rasterio
from rasterio.transform import from_bounds
from rasterio.crs import CRS

from geoprospect.ranking.engine import sample_index_values


def make_tif(path: Path, data: np.ndarray, transform, crs) -> None:
    with rasterio.open(
        path, "w", driver="GTiff", count=1, dtype="float32",
        width=data.shape[1], height=data.shape[0],
        transform=transform, crs=crs,
    ) as ds:
        ds.write(data, 1)


def test_sample_index_values(tmp_path):
    """sample_index_values returns sampled values at given points."""
    crs = CRS.from_epsg(32719)
    transform = from_bounds(0, 0, 1000, 1000, 10, 10)

    iron_data = np.full((10, 10), 0.8, dtype=np.float32)
    clay_data = np.full((10, 10), 0.3, dtype=np.float32)
    iron_path = tmp_path / "iron_oxide.tif"
    clay_path = tmp_path / "clay_mineral.tif"
    make_tif(iron_path, iron_data, transform, crs)
    make_tif(clay_path, clay_data, transform, crs)

    points = [(500.0, 500.0)]  # centre of raster
    result = sample_index_values(
        {"iron_oxide": iron_path, "clay_mineral": clay_path},
        points,
        src_crs=crs,
    )

    assert "iron_oxide" in result
    assert "clay_mineral" in result
    assert abs(result["iron_oxide"][0] - 0.8) < 1e-4
    assert abs(result["clay_mineral"][0] - 0.3) < 1e-4


def test_sample_index_values_missing_file(tmp_path):
    """Missing raster files are skipped without error."""
    result = sample_index_values(
        {"iron_oxide": tmp_path / "nonexistent.tif"},
        [(0.0, 0.0)],
        src_crs=CRS.from_epsg(32719),
    )
    assert result == {}
