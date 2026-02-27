import numpy as np
import pytest
import geopandas as gpd
import rasterio
from rasterio.transform import from_bounds
from rasterio.crs import CRS
from rasterio.warp import transform as warp_transform
from geoprospect.ranking.engine import rank_targets, cluster_high_score_pixels, sample_index_values, RankingStage


def _make_tif(path, data, crs, transform):
    h, w = data.shape
    with rasterio.open(str(path), "w", driver="GTiff", height=h, width=w,
                       count=1, dtype="float32", crs=crs, transform=transform) as dst:
        dst.write(data.astype(np.float32), 1)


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


def test_ranking_min_area_filters_small_clusters():
    """Clusters below min_area_ha are excluded (line 50)."""
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9   # 10×10 = 100 px — large blob
    score[50:52, 50:52] = 0.9   # 2×2   = 4 px  — tiny blob
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    # Each pixel = 10 m × 10 m = 100 m² = 0.01 ha
    # Tiny blob = 4 × 0.01 = 0.04 ha → excluded by min_area_ha=0.1
    gdf = rank_targets(score=score, transform=transform, crs="EPSG:32719",
                       top_n=10, min_area_ha=0.1, threshold=0.8)
    assert len(gdf) == 1
    assert gdf.iloc[0]["area_ha"] >= 0.1


# ---------------------------------------------------------------------------
# sample_index_values
# ---------------------------------------------------------------------------

def test_sample_index_values_same_crs(tmp_path):
    """Returns sampled values when raster and points share the same CRS."""
    crs = CRS.from_epsg(32719)
    transform = from_bounds(700000, -3300000, 701000, -3299000, 10, 10)
    path = tmp_path / "iron_oxide.tif"
    _make_tif(path, np.full((10, 10), 0.75), crs, transform)

    points = [(700500.0, -3299500.0)]
    result = sample_index_values({"iron_oxide": path}, points, src_crs=crs)
    assert "iron_oxide" in result
    assert abs(result["iron_oxide"][0] - 0.75) < 0.02


def test_sample_index_values_crs_reproject(tmp_path):
    """Reprojects points when raster CRS differs from src_crs (lines 98-101)."""
    raster_crs = CRS.from_epsg(32719)
    point_crs = CRS.from_epsg(4326)
    transform = from_bounds(700000, -3300000, 701000, -3299000, 10, 10)
    path = tmp_path / "clay.tif"
    _make_tif(path, np.full((10, 10), 0.5), raster_crs, transform)

    # Convert the centre UTM point to WGS84 for the query
    lon, lat = warp_transform("EPSG:32719", "EPSG:4326", [700500.0], [-3299500.0])
    points = list(zip(lon, lat))
    result = sample_index_values({"clay": path}, points, src_crs=point_crs)
    assert "clay" in result


def test_sample_index_values_corrupt_file_skipped(tmp_path):
    """A corrupt file that fails rasterio.open() is silently skipped (lines 106-107)."""
    bad = tmp_path / "bad.tif"
    bad.write_bytes(b"not a valid geotiff")
    result = sample_index_values({"bad_layer": bad}, [(700500.0, -3299500.0)],
                                  src_crs=CRS.from_epsg(32719))
    assert result == {}


def test_sample_index_values_missing_file(tmp_path):
    """A path that does not exist is silently skipped."""
    result = sample_index_values({"missing": tmp_path / "nope.tif"},
                                  [(700500.0, -3299500.0)],
                                  src_crs=CRS.from_epsg(32719))
    assert result == {}


# ---------------------------------------------------------------------------
# RankingStage
# ---------------------------------------------------------------------------

def test_ranking_stage_expected_outputs(tmp_path):
    """expected_outputs() returns targets.gpkg and ranking.csv (line 131)."""
    stage = RankingStage(tmp_path, tmp_path / "score.tif", config=None)
    outputs = stage.expected_outputs()
    names = [p.name for p in outputs]
    assert "targets.gpkg" in names
    assert "ranking.csv" in names


def test_ranking_stage_process_with_indices(tmp_path):
    """RankingStage.process() enriches targets with per-index values (lines 153-165)."""
    from geoprospect.config.schema import AppConfig

    crs = CRS.from_epsg(32719)
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)

    # Prospectivity raster with a clear high-score blob
    score = np.zeros((100, 100), dtype=np.float32)
    score[30:50, 30:50] = 0.9
    score_path = tmp_path / "score.tif"
    _make_tif(score_path, score, crs, transform)

    # Index rasters
    indices_dir = tmp_path / "indices"
    indices_dir.mkdir()
    for name in ("iron_oxide", "clay_mineral", "ndvi"):
        _make_tif(indices_dir / f"{name}.tif", np.full((100, 100), 0.6), crs, transform)

    structural_dir = tmp_path / "structural"
    structural_dir.mkdir()
    _make_tif(structural_dir / "structural_density.tif", np.full((100, 100), 0.4), crs, transform)

    config = AppConfig(**{
        "project": {"name": "test", "crs": "EPSG:32719"},
        "aoi": {"bbox": [-71.0, -30.0, -70.0, -29.0]},
        "sentinel2": {"tile": "19JCH", "date": "2023-10-15", "cloud_cover_max": 15},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
        "structural": {"hillshade_azimuths": [315, 45], "canny_sigma": 2.0,
                       "canny_low_threshold": 0.1, "canny_high_threshold": 0.3,
                       "kde_bandwidth": 500.0},
        "prospectivity": {"weights": {"iron_oxide": 0.4, "clay_mineral": 0.35,
                                      "structural_density": 0.25}, "score_threshold": 0.5},
        "ranking": {"top_n": 5, "min_area_ha": 0.001},
        "export": {"formats": ["qgis"], "output_dir": "outputs"},
        "reporting": {"include_maps": True, "logo_path": None},
    })

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    stage = RankingStage(out_dir, score_path, config=config,
                         indices_dir=indices_dir, structural_dir=structural_dir)
    result = stage.process()

    assert (out_dir / "targets.gpkg").exists()
    assert (out_dir / "ranking.csv").exists()
    assert result.metadata["target_count"] >= 1


# ---------------------------------------------------------------------------
# rank_targets: cluster with no shapes is skipped (line 56)
# ---------------------------------------------------------------------------

def test_rank_targets_skips_cluster_with_no_shapes():
    """If features.shapes returns empty for a cluster, it is skipped (line 56)."""
    from unittest.mock import patch
    import geoprospect.ranking.engine as _eng_mod

    score = np.full((10, 10), 0.8, dtype=np.float32)
    transform = from_bounds(0, 0, 1000, 1000, 10, 10)

    with patch.object(_eng_mod, "features") as mock_features:
        mock_features.shapes.return_value = iter([])  # no shapes for any cluster
        result = _eng_mod.rank_targets(
            score=score, transform=transform, crs="EPSG:32719",
            top_n=10, min_area_ha=0.0, threshold=0.5,
        )

    assert len(result) == 0  # all clusters skipped → empty GeoDataFrame
