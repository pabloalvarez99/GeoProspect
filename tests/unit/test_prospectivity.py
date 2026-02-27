import numpy as np
import pytest
import rasterio
from pathlib import Path
from rasterio.transform import from_bounds
from geoprospect.prospectivity.model import (
    compute_prospectivity, normalize_raster, _stretch_inplace, ProspectivityStage,
)
from geoprospect.config.schema import (
    AppConfig, ProjectConfig, AOIConfig, Sentinel2Config, DEMConfig,
    SpectralIndicesConfig, StructuralConfig, ProspectivityConfig,
    WeightsConfig, RankingConfig, ExportConfig, ReportingConfig,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_tif(path: Path, data: np.ndarray, crs: str = "EPSG:4326") -> None:
    h, w = data.shape
    transform = from_bounds(0, 0, 1, 1, w, h)
    with rasterio.open(str(path), "w", driver="GTiff", height=h, width=w,
                       count=1, dtype="float32", crs=crs, transform=transform) as dst:
        dst.write(data.astype(np.float32), 1)


def _make_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        project=ProjectConfig(name="test", crs="EPSG:4326"),
        aoi=AOIConfig(bbox=[-71.0, -31.0, -70.0, -30.0]),
        sentinel2=Sentinel2Config(tile="19HBB", date="2023-01-01"),
        dem=DEMConfig(source="srtm"),
        spectral_indices=SpectralIndicesConfig(ndvi_vegetation_threshold=0.3),
        structural=StructuralConfig(),
        prospectivity=ProspectivityConfig(
            weights=WeightsConfig(iron_oxide=0.4, clay_mineral=0.35, structural_density=0.25)
        ),
        ranking=RankingConfig(),
        export=ExportConfig(output_dir=tmp_path / "export"),
        reporting=ReportingConfig(),
    )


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


# ---------------------------------------------------------------------------
# _stretch_inplace edge cases
# ---------------------------------------------------------------------------

def test_stretch_inplace_skips_when_fewer_than_10_nonzero(tmp_path):
    """_stretch_inplace returns early when < 10 non-zero pixels (line 20)."""
    tif = tmp_path / "sparse.tif"
    data = np.zeros((10, 10), dtype=np.float32)
    data[0, 0] = 5.0  # only 1 non-zero pixel
    _write_tif(tif, data)
    _stretch_inplace(tif)  # must not raise
    with rasterio.open(str(tif)) as src:
        out = src.read(1)
    assert out[0, 0] == pytest.approx(5.0)  # unchanged


def test_stretch_inplace_stretches_nonuniform_data(tmp_path):
    """_stretch_inplace writes stretched values when p98 > p2 (lines 25-26)."""
    tif = tmp_path / "dense.tif"
    data = np.linspace(1.0, 100.0, 100, dtype=np.float32).reshape(10, 10)
    _write_tif(tif, data)
    _stretch_inplace(tif)
    with rasterio.open(str(tif)) as src:
        out = src.read(1)
    # After stretching non-zero values map to [0, 1]
    assert out.max() <= 1.0 + 1e-5
    assert out.min() >= 0.0 - 1e-5


# ---------------------------------------------------------------------------
# ProspectivityStage.expected_outputs (line 103)
# ---------------------------------------------------------------------------

def test_prospectivity_stage_expected_outputs(tmp_path):
    """expected_outputs returns a list with prospectivity.tif (line 103)."""
    config = _make_config(tmp_path)
    stage = ProspectivityStage(
        output_dir=tmp_path / "out",
        indices_dir=tmp_path / "idx",
        structural_dir=tmp_path / "str",
        config=config,
    )
    outputs = stage.expected_outputs()
    assert len(outputs) == 1
    assert outputs[0].name == "prospectivity.tif"


# ---------------------------------------------------------------------------
# is_cached() from BaseProcessor (base.py line 46)
# ---------------------------------------------------------------------------

def test_is_cached_returns_false_when_outputs_missing(tmp_path):
    """is_cached() returns False when prospectivity.tif doesn't exist."""
    config = _make_config(tmp_path)
    stage = ProspectivityStage(
        output_dir=tmp_path / "cache_out",
        indices_dir=tmp_path / "idx2",
        structural_dir=tmp_path / "str2",
        config=config,
    )
    assert stage.is_cached() is False


def test_is_cached_returns_true_when_outputs_exist(tmp_path):
    """is_cached() returns True when all expected outputs exist (base.py line 46)."""
    config = _make_config(tmp_path)
    stage = ProspectivityStage(
        output_dir=tmp_path / "cache_out2",
        indices_dir=tmp_path / "idx3",
        structural_dir=tmp_path / "str3",
        config=config,
    )
    for p in stage.expected_outputs():
        p.touch()
    assert stage.is_cached() is True


# ---------------------------------------------------------------------------
# ProspectivityStage.process — density at different resolution (lines 147-153)
# ---------------------------------------------------------------------------

def test_prospectivity_stage_density_different_resolution(tmp_path):
    """_read branch for density at coarser resolution is exercised (lines 147-153)."""
    config = _make_config(tmp_path)
    indices_dir = tmp_path / "indices"
    structural_dir = tmp_path / "structural"
    output_dir = tmp_path / "out2"
    for d in (indices_dir, structural_dir, output_dir):
        d.mkdir()

    # 10m bands at 10×10
    arr10 = np.random.rand(10, 10).astype(np.float32) * 0.5
    _write_tif(indices_dir / "iron_oxide.tif", arr10)
    _write_tif(indices_dir / "clay_mineral.tif", arr10)
    _write_tif(indices_dir / "ndvi.tif", np.zeros((10, 10), dtype=np.float32))
    # density at 5×5 (different resolution — triggers the else branch)
    arr5 = np.random.rand(5, 5).astype(np.float32) * 0.5
    _write_tif(structural_dir / "structural_density.tif", arr5)

    stage = ProspectivityStage(
        output_dir=output_dir,
        indices_dir=indices_dir,
        structural_dir=structural_dir,
        config=config,
    )
    result = stage.process()
    assert (output_dir / "prospectivity.tif").exists()
    assert result.stage_name == "prospectivity"
