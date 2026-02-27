import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from pathlib import Path
from geoprospect.preprocessing.band_stack import stack_bands, _reproject_bbox, _WGS84
from rasterio.crs import CRS


def make_test_tif(path: Path, data: np.ndarray, crs: str = "EPSG:32719") -> None:
    transform = from_bounds(0, 0, 100, 100, data.shape[1], data.shape[0])
    with rasterio.open(
        path, "w", driver="GTiff",
        height=data.shape[0], width=data.shape[1],
        count=1, dtype=data.dtype, crs=crs, transform=transform,
    ) as dst:
        dst.write(data, 1)


def test_stack_bands_produces_correct_shape(tmp_path):
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.random.randint(0, 10000, (100, 100), dtype=np.uint16))
        bands[name] = p
    out = tmp_path / "stack.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(100, 100))
    with rasterio.open(out) as src:
        assert src.count == 5
        assert src.height == 100
        assert src.width == 100


def test_stack_bands_values_preserved(tmp_path):
    arr = np.full((100, 100), 5000, dtype=np.uint16)
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, arr)
        bands[name] = p
    out = tmp_path / "stack.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(100, 100))
    with rasterio.open(out) as src:
        data = src.read(1)
        assert data.mean() == pytest.approx(5000.0, rel=1e-2)


def test_stack_bands_bbox_crops_output(tmp_path):
    """bbox in WGS84 with geographic CRS raster (no-op reproject) crops output."""
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.ones((100, 100), dtype=np.uint16), crs="EPSG:4326")
        bands[name] = p
    out = tmp_path / "stack_bbox.tif"
    # raster has bounds (0,0,100,100); bbox covers middle ~50%
    bbox = (25.0, 25.0, 75.0, 75.0)
    stack_bands(band_paths=bands, output_path=out, bbox=bbox)
    with rasterio.open(out) as src:
        assert src.count == 5
        assert src.height < 100
        assert src.width < 100


def test_scl_cloud_masking_zeroes_cloud_pixels(tmp_path):
    """SCL values 8/9/10 (cloud) are zeroed in all band channels."""
    # All bands filled with 5000
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.full((10, 10), 5000, dtype=np.uint16))
        bands[name] = p

    # SCL: left 5 columns = 8 (cloud), right 5 columns = 4 (vegetation/clear)
    scl_data = np.full((10, 10), 4, dtype=np.uint8)
    scl_data[:, :5] = 8
    scl_path = tmp_path / "SCL.tif"
    make_test_tif(scl_path, scl_data)

    out = tmp_path / "stack_scl.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(10, 10), scl_path=scl_path)

    with rasterio.open(out) as src:
        data = src.read(1)
        assert data[:, :5].max() == pytest.approx(0.0)       # cloud pixels zeroed
        assert data[:, 5:].mean() == pytest.approx(5000.0, rel=1e-2)  # clear pixels kept


def test_scl_clear_pixels_preserved(tmp_path):
    """When all SCL pixels are clear (value 4), no masking occurs."""
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.full((10, 10), 3000, dtype=np.uint16))
        bands[name] = p

    scl_data = np.full((10, 10), 4, dtype=np.uint8)  # all clear
    scl_path = tmp_path / "SCL.tif"
    make_test_tif(scl_path, scl_data)

    out = tmp_path / "stack_clear.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(10, 10), scl_path=scl_path)

    with rasterio.open(out) as src:
        data = src.read(1)
        assert data.mean() == pytest.approx(3000.0, rel=1e-2)


def test_scl_missing_file_does_not_crash(tmp_path):
    """If scl_path does not exist, stack_bands proceeds without masking."""
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.full((10, 10), 2000, dtype=np.uint16))
        bands[name] = p

    out = tmp_path / "stack_no_scl.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(10, 10),
                scl_path=tmp_path / "nonexistent_SCL.tif")

    with rasterio.open(out) as src:
        assert src.read(1).mean() == pytest.approx(2000.0, rel=1e-2)


def test_reproject_bbox_no_op_for_wgs84():
    bbox = (10.0, -20.0, 15.0, -15.0)
    assert _reproject_bbox(bbox, _WGS84) == bbox


def test_reproject_bbox_reprojects_to_utm():
    bbox = (-76.0, -14.0, -75.0, -13.0)  # WGS84 degrees
    utm_crs = CRS.from_epsg(32718)
    result = _reproject_bbox(bbox, utm_crs)
    # Result should be in metres — all values >> 1
    assert all(abs(v) > 100 for v in result)
