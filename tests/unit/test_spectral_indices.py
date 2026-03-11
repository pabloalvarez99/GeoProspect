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


# ---------------------------------------------------------------------------
# SpectralIndexStage — expected_outputs and cloud logging exception
# ---------------------------------------------------------------------------

def test_spectral_index_stage_expected_outputs(tmp_path):
    """SpectralIndexStage.expected_outputs lists the 3 index TIFs (line 29)."""
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    stage = SpectralIndexStage(
        output_dir=tmp_path / "out",
        band_stack_path=tmp_path / "stack.tif",
    )
    outputs = stage.expected_outputs()
    names = {p.name for p in outputs}
    assert "ndvi.tif" in names
    assert "iron_oxide.tif" in names
    assert "clay_mineral.tif" in names


def test_index_stage_cloud_logging_exception_caught(tmp_path):
    """Exception during cloud coverage logging is swallowed (lines 97-98)."""
    import rasterio as _rio
    from rasterio.transform import from_bounds
    from unittest.mock import patch
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage

    # Create a valid 5-band stack
    stack = tmp_path / "stack_exc.tif"
    transform = from_bounds(0, 0, 1, 1, 10, 10)
    with _rio.open(str(stack), "w", driver="GTiff", height=10, width=10, count=5,
                   dtype="uint16", crs="EPSG:4326", transform=transform) as dst:
        for i in range(1, 6):
            dst.write(np.full((10, 10), 1000, dtype=np.uint16), i)

    stage = SpectralIndexStage(output_dir=tmp_path / "out_exc", band_stack_path=stack)

    # Count read-only opens of the stack; raise on the 3rd (cloud coverage logging)
    original_open = _rio.open
    n = [0]

    def patched_open(path, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        if str(path) == str(stack) and mode == "r":
            n[0] += 1
            if n[0] == 3:
                raise RuntimeError("simulated cloud read failure")
        return original_open(path, *args, **kwargs)

    with patch("rasterio.open", side_effect=patched_open):
        result = stage.process()

    assert result.stage_name == "spectral_indices"


# ---------------------------------------------------------------------------
# SpectralIndexStage — Landsat path (lines 38, 115-144)
# ---------------------------------------------------------------------------

def _make_stack(path, n_bands, h=16, w=16, value=1000):
    """Write a synthetic n-band uint16 GeoTIFF."""
    import rasterio as _rio
    from rasterio.transform import from_bounds
    transform = from_bounds(0, 0, 1, 1, w, h)
    with _rio.open(str(path), "w", driver="GTiff", height=h, width=w,
                   count=n_bands, dtype="uint16", crs="EPSG:4326", transform=transform) as dst:
        for i in range(1, n_bands + 1):
            dst.write(np.full((h, w), value, dtype=np.uint16), i)


def test_spectral_index_stage_expected_outputs_with_landsat(tmp_path):
    """expected_outputs includes hydroxyl + ferrous when landsat_stack_path is set."""
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    stage = SpectralIndexStage(
        output_dir=tmp_path / "out",
        band_stack_path=tmp_path / "stack.tif",
        landsat_stack_path=tmp_path / "ls.tif",
    )
    names = {p.name for p in stage.expected_outputs()}
    assert "hydroxyl.tif" in names
    assert "ferrous.tif" in names
    assert len(names) == 5


def test_spectral_index_stage_runs_landsat_indices(tmp_path):
    """process() produces hydroxyl.tif and ferrous.tif when landsat_stack_path provided."""
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage

    s2_stack = tmp_path / "s2_stack.tif"
    ls_stack = tmp_path / "ls_stack.tif"
    out_dir = tmp_path / "indices"

    _make_stack(s2_stack, n_bands=5, value=1000)
    # Landsat 5-band stack: B02=1, B04=2, B05=3, B06=4, B07=5
    _make_stack(ls_stack, n_bands=5, value=800)

    stage = SpectralIndexStage(
        output_dir=out_dir,
        band_stack_path=s2_stack,
        landsat_stack_path=ls_stack,
    )
    result = stage.process()

    assert result.stage_name == "spectral_indices"
    assert (out_dir / "hydroxyl.tif").exists()
    assert (out_dir / "ferrous.tif").exists()
    assert (out_dir / "ndvi.tif").exists()
