"""Tests for StructuralAnalysisStage covering bbox, CRS, and downsampling paths."""
import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_bounds
from pathlib import Path

from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
from geoprospect.config.schema import StructuralConfig


# Minimal config — small kde_bandwidth so test stays fast
_CFG = StructuralConfig(
    hillshade_azimuths=[315],
    canny_sigma=1.0,
    canny_low_threshold=0.1,
    canny_high_threshold=0.3,
    kde_bandwidth=30.0,  # pixels, not metres, at 1-pixel resolution
)


def _make_dem(path: Path, size: int = 40, crs: str = "EPSG:4326",
              bounds=(0.0, 0.0, 1.0, 1.0)) -> None:
    """Write a small synthetic DEM GeoTIFF."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.random.rand(size, size) * 500).astype(np.float32)
    t = from_bounds(*bounds, size, size)
    with rasterio.open(
        path, "w", driver="GTiff",
        height=size, width=size,
        count=1, dtype=np.float32,
        crs=crs, transform=t,
    ) as dst:
        dst.write(data, 1)


# ── expected_outputs ─────────────────────────────────────────────────────────

def test_expected_outputs(tmp_path):
    dem_path = tmp_path / "dem.tif"
    _make_dem(dem_path)
    stage = StructuralAnalysisStage(
        output_dir=tmp_path / "out", dem_path=dem_path, config=_CFG,
    )
    outputs = stage.expected_outputs()
    assert any("hillshade" in str(p) for p in outputs)
    assert any("structural_density" in str(p) for p in outputs)


# ── process — geographic CRS, no bbox ─────────────────────────────────────────

def test_process_geographic_no_bbox(tmp_path):
    """Geographic DEM without bbox — covers cell_size_m geographic branch."""
    dem_path = tmp_path / "dem.tif"
    _make_dem(dem_path, size=40, crs="EPSG:4326", bounds=(-71.0, -31.0, -70.0, -30.0))
    stage = StructuralAnalysisStage(
        output_dir=tmp_path / "out", dem_path=dem_path, config=_CFG,
    )
    result = stage.process()
    assert (tmp_path / "out" / "hillshade.tif").exists()
    assert (tmp_path / "out" / "structural_density.tif").exists()
    assert result.stage_name == "structural_analysis"


# ── process — geographic CRS WITH bbox ────────────────────────────────────────

def test_process_geographic_with_bbox(tmp_path):
    """Geographic DEM with bbox covers win-path for geographic CRS (line 81)."""
    dem_path = tmp_path / "dem.tif"
    # DEM covers (0,0)→(2,2) in degrees; bbox selects middle quarter
    _make_dem(dem_path, size=60, crs="EPSG:4326", bounds=(0.0, 0.0, 2.0, 2.0))
    bbox = (0.5, 0.5, 1.5, 1.5)  # WGS84, inside the DEM
    stage = StructuralAnalysisStage(
        output_dir=tmp_path / "out", dem_path=dem_path, config=_CFG, bbox=bbox,
    )
    result = stage.process()
    assert (tmp_path / "out" / "hillshade.tif").exists()
    # Cropped output should be smaller than the full 60×60 DEM
    with rasterio.open(tmp_path / "out" / "hillshade.tif") as src:
        assert src.height < 60
        assert src.width < 60


# ── process — projected (UTM) CRS WITH bbox ───────────────────────────────────

def test_process_projected_with_bbox(tmp_path):
    """Projected DEM with WGS84 bbox — covers transform_bounds reproject path (line 52)."""
    dem_path = tmp_path / "dem.tif"
    # UTM Zone 19S covers roughly -76 to -70 lon, -56 to 0 lat
    # Synthetic bounds in metres (easting, northing) around Santiago
    bounds_utm = (300_000.0, 6_600_000.0, 400_000.0, 6_700_000.0)
    _make_dem(dem_path, size=50, crs="EPSG:32719", bounds=bounds_utm)
    # bbox in WGS84 that should intersect the UTM tile
    bbox_wgs84 = (-71.5, -31.5, -70.5, -30.5)
    stage = StructuralAnalysisStage(
        output_dir=tmp_path / "out", dem_path=dem_path, config=_CFG, bbox=bbox_wgs84,
    )
    result = stage.process()
    assert (tmp_path / "out" / "hillshade.tif").exists()


# ── process — downsampling when DEM > _MAX_PX ────────────────────────────────

def test_process_downsamples_large_dem(tmp_path, monkeypatch):
    """Patch _MAX_PX to a small value so a modest DEM triggers the downsampling branch."""
    import geoprospect.structural_analysis.structural_stage as ss_module
    monkeypatch.setattr(ss_module, "_MAX_PX", 20)

    dem_path = tmp_path / "dem.tif"
    _make_dem(dem_path, size=40, crs="EPSG:4326", bounds=(-71.0, -31.0, -70.0, -30.0))
    stage = StructuralAnalysisStage(
        output_dir=tmp_path / "out", dem_path=dem_path, config=_CFG,
    )
    result = stage.process()
    # Output should be capped at _MAX_PX=20
    with rasterio.open(tmp_path / "out" / "hillshade.tif") as src:
        assert src.height <= 20
        assert src.width <= 20
