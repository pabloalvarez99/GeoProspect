"""Tests for SAR-based structural density computation."""
import numpy as np
import pytest
import rasterio
from pathlib import Path
from rasterio.transform import from_bounds

from geoprospect.structural_analysis.sar_structural import (
    compute_sar_ratio,
    sar_to_structural_density,
    fuse_density_rasters,
)


def _write_float32_tif(path: Path, data: np.ndarray) -> None:
    """Helper: write a single-band float32 GeoTIFF."""
    h, w = data.shape
    transform = from_bounds(-71.5, -31.0, -70.5, -30.0, w, h)
    with rasterio.open(
        path, "w", driver="GTiff", height=h, width=w,
        count=1, dtype="float32",
        crs="EPSG:4326", transform=transform,
        compress="deflate",
    ) as dst:
        dst.write(data.astype(np.float32), 1)


class TestComputeSarRatio:
    def test_basic(self):
        vv = np.array([[100.0, 200.0]], dtype=np.float32)
        vh = np.array([[50.0,  100.0]], dtype=np.float32)
        result = compute_sar_ratio(vv, vh)
        np.testing.assert_allclose(result, [[2.0, 2.0]], rtol=1e-5)

    def test_zero_vh_returns_zero(self):
        vv = np.array([[100.0]], dtype=np.float32)
        vh = np.array([[0.0]],  dtype=np.float32)
        result = compute_sar_ratio(vv, vh)
        assert result[0, 0] == 0.0

    def test_clipped_to_ten(self):
        vv = np.array([[1000.0]], dtype=np.float32)
        vh = np.array([[1.0]],   dtype=np.float32)
        result = compute_sar_ratio(vv, vh)
        assert result[0, 0] == pytest.approx(10.0)

    def test_output_dtype(self):
        vv = np.ones((4, 4), dtype=np.float64)
        vh = np.ones((4, 4), dtype=np.float64)
        assert compute_sar_ratio(vv, vh).dtype == np.float32


class TestSarToStructuralDensity:
    def test_produces_output_file(self, tmp_path):
        data = np.random.default_rng(42).uniform(0.1, 1.0, (32, 32)).astype(np.float32)
        vv_path = tmp_path / "VV.tif"
        vh_path = tmp_path / "VH.tif"
        out_path = tmp_path / "density.tif"
        _write_float32_tif(vv_path, data)
        _write_float32_tif(vh_path, data * 0.5)

        result = sar_to_structural_density(vv_path, vh_path, out_path, kde_bandwidth_px=3)

        assert result == out_path
        assert out_path.exists()

    def test_output_values_normalized(self, tmp_path):
        data = np.random.default_rng(7).uniform(0.1, 1.0, (32, 32)).astype(np.float32)
        vv_path = tmp_path / "VV.tif"
        vh_path = tmp_path / "VH.tif"
        out_path = tmp_path / "density.tif"
        _write_float32_tif(vv_path, data)
        _write_float32_tif(vh_path, data * 0.6)

        sar_to_structural_density(vv_path, vh_path, out_path, kde_bandwidth_px=3)

        with rasterio.open(out_path) as src:
            arr = src.read(1)
        assert arr.min() >= 0.0
        assert arr.max() <= 1.0 + 1e-6

    def test_all_zero_vh(self, tmp_path):
        """Zero VH → zero ratio → no edges → zero density (no crash)."""
        ones = np.ones((16, 16), dtype=np.float32)
        zeros = np.zeros((16, 16), dtype=np.float32)
        vv_path = tmp_path / "VV.tif"
        vh_path = tmp_path / "VH.tif"
        out_path = tmp_path / "density.tif"
        _write_float32_tif(vv_path, ones)
        _write_float32_tif(vh_path, zeros)

        sar_to_structural_density(vv_path, vh_path, out_path, kde_bandwidth_px=2)
        assert out_path.exists()


class TestFuseDensityRasters:
    def test_fusion_average(self, tmp_path):
        a = np.full((16, 16), 0.8, dtype=np.float32)
        b = np.full((16, 16), 0.4, dtype=np.float32)
        pa = tmp_path / "a.tif"
        pb = tmp_path / "b.tif"
        po = tmp_path / "fused.tif"
        _write_float32_tif(pa, a)
        _write_float32_tif(pb, b)

        fuse_density_rasters(pa, pb, po, weight_a=0.5)

        with rasterio.open(po) as src:
            result = src.read(1)
        np.testing.assert_allclose(result, 0.6, atol=1e-5)

    def test_output_clipped(self, tmp_path):
        a = np.full((16, 16), 1.0, dtype=np.float32)
        b = np.full((16, 16), 1.0, dtype=np.float32)
        pa = tmp_path / "a.tif"
        pb = tmp_path / "b.tif"
        po = tmp_path / "fused.tif"
        _write_float32_tif(pa, a)
        _write_float32_tif(pb, b)

        fuse_density_rasters(pa, pb, po)

        with rasterio.open(po) as src:
            result = src.read(1)
        assert result.max() <= 1.0 + 1e-6
