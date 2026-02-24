import numpy as np
import pytest
from geoprospect.structural_analysis.hillshade import compute_hillshade
from geoprospect.structural_analysis.lineament import detect_lineaments_array


def test_hillshade_output_shape():
    dem = np.random.rand(50, 50).astype(np.float32) * 1000
    result = compute_hillshade(dem=dem, azimuth=315.0, altitude=45.0, cell_size=30.0)
    assert result.shape == (50, 50)
    assert result.dtype == np.float32


def test_hillshade_values_in_range():
    dem = np.ones((50, 50), dtype=np.float32) * 1000  # flat terrain
    result = compute_hillshade(dem=dem, azimuth=315.0, altitude=45.0, cell_size=30.0)
    assert result.min() >= 0.0
    assert result.max() <= 255.0


def test_lineament_detection_returns_binary():
    # Synthetic image with a clear vertical edge transition
    img = np.zeros((100, 100), dtype=np.float32)
    img[:, 50:] = 255.0  # step edge at column 50
    edges = detect_lineaments_array(img, sigma=1.0, low_threshold=0.05, high_threshold=0.2)
    assert edges.dtype == bool
    assert edges.shape == (100, 100)
    # Canny detects the transition boundary — check a band around col 50
    assert edges[:, 48:53].any(axis=1).sum() > 50  # most rows have an edge near col 50
