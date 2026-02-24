"""Tests for geoprospect.preprocessing.resampler and band_stack resampling path."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from pathlib import Path
from geoprospect.preprocessing.resampler import resample_to_shape
from geoprospect.preprocessing.band_stack import stack_bands


def _make_tif(path: Path, height: int, width: int, dtype="uint16") -> None:
    transform = from_bounds(0, 0, 100, 100, width, height)
    data = np.random.randint(0, 10000, (height, width)).astype(dtype)
    with rasterio.open(
        path, "w", driver="GTiff",
        height=height, width=width, count=1,
        dtype=dtype, crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(data, 1)


def test_resample_to_shape_changes_size(tmp_path):
    src = tmp_path / "src.tif"
    _make_tif(src, height=50, width=50)
    out = tmp_path / "resampled.tif"
    result = resample_to_shape(src, target_shape=(100, 100), output_path=out)
    assert result == out
    with rasterio.open(out) as r:
        assert r.height == 100
        assert r.width == 100


def test_resample_creates_output_file(tmp_path):
    src = tmp_path / "src.tif"
    _make_tif(src, height=20, width=20)
    out = tmp_path / "subdir" / "out.tif"
    resample_to_shape(src, target_shape=(10, 10), output_path=out)
    assert out.exists()


def test_resample_uses_gtiff_driver(tmp_path):
    src = tmp_path / "src.tif"
    _make_tif(src, height=50, width=50)
    out = tmp_path / "out.tif"
    resample_to_shape(src, target_shape=(100, 100), output_path=out)
    with rasterio.open(out) as r:
        assert r.driver == "GTiff"


def test_stack_bands_resampling_path(tmp_path):
    """Covers the resampling branch in band_stack when bands have different sizes."""
    bands = {}
    # 10m bands at 100x100
    for name in ["B02", "B04", "B08"]:
        p = tmp_path / f"{name}.tif"
        _make_tif(p, height=100, width=100)
        bands[name] = p
    # 20m bands at 50x50 — will be resampled to 100x100
    for name in ["B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        _make_tif(p, height=50, width=50)
        bands[name] = p

    out = tmp_path / "stack.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(100, 100))

    with rasterio.open(out) as src:
        assert src.count == 5
        assert src.height == 100
        assert src.width == 100
        assert src.driver == "GTiff"
        assert src.dtypes[0] == "float32"
