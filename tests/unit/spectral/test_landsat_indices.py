"""Tests for Landsat-derived hydroxyl and ferrous iron spectral indices."""
import numpy as np
import pytest
from geoprospect.spectral_indices.hydroxyl import compute_hydroxyl
from geoprospect.spectral_indices.ferrous import compute_ferrous


class TestHydroxyl:
    def test_basic_ratio(self):
        swir1 = np.array([[1000.0, 2000.0]], dtype=np.float32)
        swir2 = np.array([[500.0,  1000.0]], dtype=np.float32)
        result = compute_hydroxyl(swir1, swir2)
        np.testing.assert_allclose(result, [[2.0, 2.0]], rtol=1e-5)

    def test_zero_denominator_returns_zero(self):
        swir1 = np.array([[1000.0]], dtype=np.float32)
        swir2 = np.array([[0.0]],   dtype=np.float32)
        result = compute_hydroxyl(swir1, swir2)
        assert result[0, 0] == 0.0

    def test_output_dtype_float32(self):
        swir1 = np.ones((4, 4), dtype=np.float64)
        swir2 = np.ones((4, 4), dtype=np.float64) * 2
        result = compute_hydroxyl(swir1, swir2)
        assert result.dtype == np.float32

    def test_all_zeros_input(self):
        swir1 = np.zeros((3, 3), dtype=np.float32)
        swir2 = np.zeros((3, 3), dtype=np.float32)
        result = compute_hydroxyl(swir1, swir2)
        assert (result == 0.0).all()


class TestFerrous:
    def test_basic_ratio(self):
        nir   = np.array([[3000.0]], dtype=np.float32)
        swir1 = np.array([[1500.0]], dtype=np.float32)
        result = compute_ferrous(nir, swir1)
        np.testing.assert_allclose(result, [[2.0]], rtol=1e-5)

    def test_zero_denominator_returns_zero(self):
        nir   = np.array([[500.0]], dtype=np.float32)
        swir1 = np.array([[0.0]],  dtype=np.float32)
        result = compute_ferrous(nir, swir1)
        assert result[0, 0] == 0.0

    def test_output_dtype_float32(self):
        nir   = np.ones((4, 4), dtype=np.float64)
        swir1 = np.ones((4, 4), dtype=np.float64) * 2
        result = compute_ferrous(nir, swir1)
        assert result.dtype == np.float32

    def test_large_array(self):
        rng = np.random.default_rng(0)
        nir   = rng.uniform(100, 5000, (100, 100)).astype(np.float32)
        swir1 = rng.uniform(100, 3000, (100, 100)).astype(np.float32)
        result = compute_ferrous(nir, swir1)
        assert result.shape == (100, 100)
        assert (result >= 0).all()
