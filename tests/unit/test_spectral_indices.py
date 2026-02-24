import numpy as np
import pytest
from geoprospect.spectral_indices.ndvi import compute_ndvi
from geoprospect.spectral_indices.iron_oxide import compute_iron_oxide
from geoprospect.spectral_indices.clay_mineral import compute_clay_mineral


def test_ndvi_known_values():
    nir = np.array([[8000.0, 6000.0]])
    red = np.array([[2000.0, 6000.0]])
    result = compute_ndvi(nir=nir, red=red)
    assert result[0, 0] == pytest.approx(0.6, rel=1e-3)   # (8000-2000)/(8000+2000)
    assert result[0, 1] == pytest.approx(0.0, abs=1e-6)    # (6000-6000)/(6000+6000)


def test_ndvi_avoids_division_by_zero():
    nir = np.array([[0.0]])
    red = np.array([[0.0]])
    result = compute_ndvi(nir=nir, red=red)
    assert np.isfinite(result[0, 0])


def test_iron_oxide_ratio():
    b04 = np.array([[3000.0]])
    b02 = np.array([[1000.0]])
    result = compute_iron_oxide(b04=b04, b02=b02)
    assert result[0, 0] == pytest.approx(3.0, rel=1e-3)


def test_iron_oxide_avoids_division_by_zero():
    result = compute_iron_oxide(b04=np.array([[1.0]]), b02=np.array([[0.0]]))
    assert np.isfinite(result[0, 0])


def test_clay_mineral_ratio():
    b11 = np.array([[4000.0]])
    b12 = np.array([[2000.0]])
    result = compute_clay_mineral(b11=b11, b12=b12)
    assert result[0, 0] == pytest.approx(2.0, rel=1e-3)


def test_all_indices_return_float32():
    a = np.ones((10, 10), dtype=np.float32) * 3000
    assert compute_ndvi(a, a).dtype == np.float32
    assert compute_iron_oxide(a, a).dtype == np.float32
    assert compute_clay_mineral(a, a).dtype == np.float32
