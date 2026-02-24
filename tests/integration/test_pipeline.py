"""
Integration test using synthetic 100x100 rasters.
Does NOT download real data — tests the full processing chain.
"""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
import geopandas as gpd
from pathlib import Path


def write_synthetic_band(path: Path, value: float, shape=(100, 100)):
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=1,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        arr = np.full(shape, value, dtype=np.float32)
        arr[30:45, 30:45] = value * 2.5
        dst.write(arr, 1)


def write_dem(path: Path, shape=(100, 100)):
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    dem = np.random.rand(*shape).astype(np.float32) * 500 + 1000
    dem[40:60, :] += 200
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=1,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(dem, 1)


def write_band_stack(path: Path, shape=(100, 100)):
    """Write synthetic 5-band stack: B02, B04, B08, B11, B12.

    Band order: B02=1, B04=2, B08=3, B11=4, B12=5
    Anomaly patch (30:45, 30:45) has high iron ratio and clay ratio,
    and low NDVI (bare rock) to avoid masking.
    """
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    # Base: low iron ratio (B04/B02=0.5), low clay ratio (B11/B12=0.86), moderate NDVI (0.1)
    b02 = np.full(shape, 2000.0, dtype=np.float32)
    b04 = np.full(shape, 1000.0, dtype=np.float32)
    b08 = np.full(shape, 2200.0, dtype=np.float32)
    b11 = np.full(shape, 3000.0, dtype=np.float32)
    b12 = np.full(shape, 3500.0, dtype=np.float32)
    # Anomaly: high iron (B04/B02=4.0), high clay (B11/B12=3.0), low NDVI (-0.1)
    b02[30:45, 30:45] = 1000.0
    b04[30:45, 30:45] = 4000.0
    b08[30:45, 30:45] = 1800.0   # NDVI = (1800-4000)/(1800+4000) ≈ -0.38 → not masked
    b11[30:45, 30:45] = 6000.0
    b12[30:45, 30:45] = 2000.0
    stacked = np.stack([b02, b04, b08, b11, b12])
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=5,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(stacked)


def test_spectral_index_stage(tmp_path):
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    stack_path = tmp_path / "stack.tif"
    write_band_stack(stack_path)
    stage = SpectralIndexStage(output_dir=tmp_path / "indices", band_stack_path=stack_path)
    stage.process()
    assert (tmp_path / "indices" / "ndvi.tif").exists()
    assert (tmp_path / "indices" / "iron_oxide.tif").exists()
    assert (tmp_path / "indices" / "clay_mineral.tif").exists()


def test_structural_stage(tmp_path):
    from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
    from geoprospect.config.schema import StructuralConfig
    dem_path = tmp_path / "dem.tif"
    write_dem(dem_path)
    cfg = StructuralConfig()
    stage = StructuralAnalysisStage(output_dir=tmp_path / "structural", dem_path=dem_path, config=cfg)
    stage.process()
    assert (tmp_path / "structural" / "hillshade.tif").exists()
    assert (tmp_path / "structural" / "lineaments.gpkg").exists()
    assert (tmp_path / "structural" / "structural_density.tif").exists()


def test_full_pipeline_produces_ranking(tmp_path):
    """Test spectral → prospectivity → ranking chain with synthetic data."""
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    from geoprospect.prospectivity.model import ProspectivityStage
    from geoprospect.ranking.engine import RankingStage
    from geoprospect.config.schema import (
        AppConfig, ProjectConfig, AOIConfig, Sentinel2Config, DEMConfig,
        SpectralIndicesConfig, StructuralConfig, WeightsConfig, ProspectivityConfig,
        RankingConfig, ExportConfig, ReportingConfig,
    )

    structural_dir = tmp_path / "structural"
    structural_dir.mkdir()
    # Varying density: background 0.1, anomaly patch 0.9
    write_synthetic_band(structural_dir / "structural_density.tif", 0.1)

    interim = tmp_path / "interim"
    interim.mkdir()
    stack_path = interim / "stack.tif"
    write_band_stack(stack_path)

    indices_dir = tmp_path / "indices"
    SpectralIndexStage(output_dir=indices_dir, band_stack_path=stack_path).process()

    cfg = AppConfig(
        project=ProjectConfig(name="test", crs="EPSG:32719"),
        aoi=AOIConfig(),
        sentinel2=Sentinel2Config(tile="19JCH", date="2023-10-15"),
        dem=DEMConfig(),
        spectral_indices=SpectralIndicesConfig(ndvi_vegetation_threshold=0.3),
        structural=StructuralConfig(),
        prospectivity=ProspectivityConfig(
            weights=WeightsConfig(iron_oxide=0.4, clay_mineral=0.35, structural_density=0.25),
            score_threshold=0.65,
        ),
        ranking=RankingConfig(top_n=5, min_area_ha=0.001),
        export=ExportConfig(formats=["qgis"], output_dir=str(tmp_path / "outputs")),
        reporting=ReportingConfig(),
    )

    prospect_dir = tmp_path / "outputs"
    ProspectivityStage(
        output_dir=prospect_dir, indices_dir=indices_dir,
        structural_dir=structural_dir, config=cfg,
    ).process()

    RankingStage(
        output_dir=prospect_dir,
        prospectivity_path=prospect_dir / "prospectivity.tif",
        config=cfg,
    ).process()

    assert (prospect_dir / "targets.gpkg").exists()
    gdf = gpd.read_file(prospect_dir / "targets.gpkg")
    assert len(gdf) >= 1
    assert "score_mean" in gdf.columns
    assert "rank" in gdf.columns
