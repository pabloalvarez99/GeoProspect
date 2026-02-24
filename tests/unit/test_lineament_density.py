"""Coverage for lineament edge cases and density edge case."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from geoprospect.structural_analysis.lineament import detect_lineaments_array, edges_to_geodataframe
from geoprospect.structural_analysis.density import compute_lineament_density


def test_edges_to_geodataframe_filters_short_segments():
    """Regions shorter than min_length_px are excluded."""
    # Create a 20x20 edge array with only 2 edge pixels (too short for min=5)
    edges = np.zeros((20, 20), dtype=bool)
    edges[5, 5] = True
    edges[5, 6] = True
    transform = from_bounds(0, 0, 20, 20, 20, 20)
    gdf = edges_to_geodataframe(edges, transform, "EPSG:32719", min_length_px=5)
    assert len(gdf) == 0


def test_edges_to_geodataframe_includes_long_segments():
    """Regions >= min_length_px are included."""
    edges = np.zeros((30, 30), dtype=bool)
    # Draw a diagonal line of 10 connected pixels
    for i in range(10):
        edges[5 + i, 5 + i] = True
    transform = from_bounds(0, 0, 30, 30, 30, 30)
    gdf = edges_to_geodataframe(edges, transform, "EPSG:32719", min_length_px=3)
    assert len(gdf) > 0


def test_edges_to_geodataframe_returns_geodataframe():
    import geopandas as gpd
    edges = np.zeros((20, 20), dtype=bool)
    transform = from_bounds(0, 0, 20, 20, 20, 20)
    gdf = edges_to_geodataframe(edges, transform, "EPSG:32719")
    assert isinstance(gdf, gpd.GeoDataFrame)


def test_density_zero_array_stays_zero():
    """If max_val is 0 (all zeros), density stays all zeros — covers the else branch."""
    edges = np.zeros((10, 10), dtype=bool)
    density = compute_lineament_density(edges, bandwidth_px=2.0)
    assert density.max() == 0.0
    assert density.dtype == np.float32
