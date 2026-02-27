import numpy as np
import pytest
import geopandas as gpd
from rasterio.transform import from_bounds
from geoprospect.ranking.engine import rank_targets, cluster_high_score_pixels


def test_clustering_finds_blobs():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9  # blob 1
    score[70:85, 70:85] = 0.8  # blob 2
    clusters = cluster_high_score_pixels(score, threshold=0.7)
    assert clusters.max() >= 2  # at least 2 clusters found


def test_ranking_returns_geodataframe():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9
    score[70:85, 70:85] = 0.75
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    gdf = rank_targets(
        score=score, transform=transform, crs="EPSG:32719",
        top_n=5, min_area_ha=0.01,
    )
    assert isinstance(gdf, gpd.GeoDataFrame)
    assert "score_mean" in gdf.columns
    assert "score_max" in gdf.columns
    assert "area_ha" in gdf.columns
    assert "rank" in gdf.columns
    assert len(gdf) >= 2


def test_ranking_sorted_by_score():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9
    score[70:85, 70:85] = 0.75
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    gdf = rank_targets(score=score, transform=transform, crs="EPSG:32719", top_n=10, min_area_ha=0.001)
    assert gdf.iloc[0]["rank"] == 1
    assert gdf.iloc[0]["score_mean"] >= gdf.iloc[-1]["score_mean"]


def test_ranking_threshold_excludes_low_score_regions():
    """Clusters below the threshold should not appear in results."""
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9   # above threshold
    score[70:85, 70:85] = 0.55  # below threshold=0.65
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    gdf = rank_targets(
        score=score, transform=transform, crs="EPSG:32719",
        top_n=10, min_area_ha=0.001, threshold=0.65,
    )
    # Only the high-score blob should appear
    assert len(gdf) == 1
    assert gdf.iloc[0]["score_mean"] >= 0.65


def test_ranking_empty_when_nothing_above_threshold():
    """No pixels above threshold → empty GeoDataFrame."""
    score = np.full((50, 50), 0.3, dtype=np.float32)
    transform = from_bounds(700000, -3300000, 700500, -3299500, 50, 50)
    gdf = rank_targets(
        score=score, transform=transform, crs="EPSG:32719",
        top_n=5, min_area_ha=0.001, threshold=0.65,
    )
    assert isinstance(gdf, gpd.GeoDataFrame)
    assert len(gdf) == 0


def test_ranking_top_n_limits_results():
    """top_n parameter limits the number of returned targets."""
    score = np.zeros((200, 200), dtype=np.float32)
    for i in range(10):  # 10 blobs
        score[i * 18: i * 18 + 8, 10:18] = 0.9
    transform = from_bounds(700000, -3302000, 702000, -3300000, 200, 200)
    gdf = rank_targets(
        score=score, transform=transform, crs="EPSG:32719",
        top_n=3, min_area_ha=0.001, threshold=0.5,
    )
    assert len(gdf) <= 3
