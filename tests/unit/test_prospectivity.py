import numpy as np
import pytest
from geoprospect.prospectivity.model import compute_prospectivity, normalize_raster


def test_normalize_raster_range():
    arr = np.array([[1.0, 2.0, 3.0, 4.0, 5.0]])
    result = normalize_raster(arr)
    assert result.min() == pytest.approx(0.0, abs=1e-6)
    assert result.max() == pytest.approx(1.0, abs=1e-6)


def test_normalize_constant_array():
    arr = np.full((5, 5), 3.0)
    result = normalize_raster(arr)
    assert (result == 0.0).all()


def test_prospectivity_weighted_sum():
    # Varying inputs so normalization maps range to [0, 1]
    iron = np.arange(100, dtype=np.float32).reshape(10, 10)
    clay = np.arange(100, dtype=np.float32).reshape(10, 10)
    density = np.arange(100, dtype=np.float32).reshape(10, 10)
    ndvi = np.full((10, 10), 0.0, dtype=np.float32)  # no vegetation
    score = compute_prospectivity(
        iron_oxide=iron, clay_mineral=clay, structural_density=density,
        ndvi=ndvi, w_iron=0.4, w_clay=0.35, w_density=0.25,
        ndvi_threshold=0.3,
    )
    # Max cell has all inputs normalised to 1.0 → score = 0.4 + 0.35 + 0.25 = 1.0
    assert score.max() == pytest.approx(1.0, abs=1e-5)


def test_prospectivity_ndvi_mask():
    iron = np.full((10, 10), 1.0, dtype=np.float32)
    clay = np.full((10, 10), 1.0, dtype=np.float32)
    density = np.full((10, 10), 1.0, dtype=np.float32)
    ndvi = np.full((10, 10), 0.8, dtype=np.float32)  # all vegetation
    score = compute_prospectivity(
        iron_oxide=iron, clay_mineral=clay, structural_density=density,
        ndvi=ndvi, w_iron=0.4, w_clay=0.35, w_density=0.25,
        ndvi_threshold=0.3,
    )
    assert (score == 0.0).all()  # all masked out
