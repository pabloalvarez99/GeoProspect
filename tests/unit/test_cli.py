"""Tests for the GeoProspect CLI (geoprospect/cli/main.py)."""
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from typer.testing import CliRunner

from geoprospect.cli.main import app

runner = CliRunner()

_MINIMAL_CONFIG_YAML = """\
project:
  name: test-project
aoi:
  bbox: [-71.0, -31.0, -70.0, -30.0]
sentinel2:
  tile: 19HBB
  date: "2023-01-01"
  cloud_cover_max: 15
dem:
  source: srtm
spectral_indices:
  ndvi_vegetation_threshold: 0.3
structural:
  hillshade_azimuths: [315]
  canny_sigma: 2.0
  canny_low_threshold: 0.1
  canny_high_threshold: 0.3
  kde_bandwidth: 500.0
prospectivity:
  weights:
    iron_oxide: 0.4
    clay_mineral: 0.35
    structural_density: 0.25
  score_threshold: 0.65
ranking:
  top_n: 10
  min_area_ha: 1.0
export:
  formats: [qgis]
  output_dir: data/outputs
reporting:
  include_maps: false
  logo_path: null
"""


@pytest.fixture
def cfg_file(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(_MINIMAL_CONFIG_YAML)
    return p


# ---------------------------------------------------------------------------
# status command (lines 170-192)
# ---------------------------------------------------------------------------

def test_status_shows_pipeline_status(cfg_file):
    """status command prints ✓/✗ for each pipeline output (lines 170-192)."""
    result = runner.invoke(app, ["status", "--config", str(cfg_file)])
    assert result.exit_code == 0
    assert "Pipeline Status" in result.output


# ---------------------------------------------------------------------------
# download command (lines 24-36)
# ---------------------------------------------------------------------------

def test_download_invokes_sentinel2_downloader(tmp_path):
    """download command calls Sentinel2Downloader with correct args (lines 24-36)."""
    mock_dl = MagicMock()
    mock_dl.download_all_bands.return_value = {"B02": tmp_path / "B02.tif"}
    mock_cls = MagicMock(return_value=mock_dl)

    with patch("geoprospect.ingestion.aws_sentinel.Sentinel2Downloader", mock_cls):
        result = runner.invoke(app, [
            "download",
            "--tile", "19HBB",
            "--date", "2023-01-01",
            "--output-dir", str(tmp_path),
        ])

    assert result.exit_code == 0
    mock_cls.assert_called_once()


# ---------------------------------------------------------------------------
# run command (lines 39-48)
# ---------------------------------------------------------------------------

def test_run_command_executes_pipeline(cfg_file):
    """run command loads config and calls _run_pipeline (lines 39-48)."""
    with patch("geoprospect.cli.main._run_pipeline") as mock_rp:
        result = runner.invoke(app, ["run", "--config", str(cfg_file)])
    assert result.exit_code == 0
    mock_rp.assert_called_once()


def test_run_command_with_from_stage(cfg_file):
    """run --from-stage passes the stage name to _run_pipeline (lines 39-48)."""
    with patch("geoprospect.cli.main._run_pipeline") as mock_rp:
        result = runner.invoke(app, [
            "run", "--config", str(cfg_file), "--from-stage", "prospectivity",
        ])
    assert result.exit_code == 0
    args = mock_rp.call_args
    assert "prospectivity" in str(args)


# ---------------------------------------------------------------------------
# _run_pipeline internals (lines 51-94) with mocked stages
# ---------------------------------------------------------------------------

def _make_stage_mock():
    m = MagicMock()
    m.is_cached.return_value = False
    return m


def test_run_pipeline_runs_all_stages(cfg_file):
    """_run_pipeline instantiates and runs all 4 stages (lines 51-94)."""
    from geoprospect.config.loader import load_config
    from geoprospect.cli.main import _run_pipeline

    cfg = load_config(cfg_file)
    mock_orch = MagicMock()

    with patch("geoprospect.core.orchestrator.Orchestrator", return_value=mock_orch), \
         patch("geoprospect.spectral_indices.index_stage.SpectralIndexStage", return_value=_make_stage_mock()), \
         patch("geoprospect.structural_analysis.structural_stage.StructuralAnalysisStage", return_value=_make_stage_mock()), \
         patch("geoprospect.prospectivity.model.ProspectivityStage", return_value=_make_stage_mock()), \
         patch("geoprospect.ranking.engine.RankingStage", return_value=_make_stage_mock()):
        _run_pipeline(cfg)

    assert mock_orch.run_stage.call_count == 4


def test_run_pipeline_skip_until_prospectivity(cfg_file):
    """_run_pipeline skips spectral/structural when from_stage='prospectivity' (lines 69-86)."""
    from geoprospect.config.loader import load_config
    from geoprospect.cli.main import _run_pipeline

    cfg = load_config(cfg_file)
    mock_orch = MagicMock()

    with patch("geoprospect.core.orchestrator.Orchestrator", return_value=mock_orch), \
         patch("geoprospect.spectral_indices.index_stage.SpectralIndexStage", return_value=_make_stage_mock()), \
         patch("geoprospect.structural_analysis.structural_stage.StructuralAnalysisStage", return_value=_make_stage_mock()), \
         patch("geoprospect.prospectivity.model.ProspectivityStage", return_value=_make_stage_mock()), \
         patch("geoprospect.ranking.engine.RankingStage", return_value=_make_stage_mock()):
        _run_pipeline(cfg, from_stage="prospectivity")

    # Only prospectivity and ranking run
    assert mock_orch.run_stage.call_count == 2


# ---------------------------------------------------------------------------
# export command (lines 97-142)
# ---------------------------------------------------------------------------

def test_export_exits_when_targets_missing(cfg_file):
    """export command exits with code 1 when targets.gpkg is missing (lines 117-119)."""
    result = runner.invoke(app, ["export", "--config", str(cfg_file)])
    assert result.exit_code == 1


def test_export_skips_unknown_format(tmp_path):
    """export command skips unknown formats with a warning (lines 133-135)."""
    import geopandas as gpd
    from shapely.geometry import box

    out = tmp_path / "outputs"
    out.mkdir(parents=True)
    gdf = gpd.GeoDataFrame(
        {"score_mean": [0.9], "rank": [1]},
        geometry=[box(0, 0, 1, 1)],
        crs="EPSG:4326",
    )
    gdf.to_file(out / "targets.gpkg", driver="GPKG")

    cfg_content = _MINIMAL_CONFIG_YAML.replace("data/outputs", str(out))
    cfg2 = tmp_path / "cfg2.yaml"
    cfg2.write_text(cfg_content)

    result = runner.invoke(app, [
        "export", "--config", str(cfg2), "--format", "unknown_fmt",
    ])
    assert result.exit_code == 0
    assert "Unknown format" in result.output


def test_export_runs_known_format(tmp_path):
    """export command calls the exporter for a known format (lines 136-142)."""
    import geopandas as gpd
    from shapely.geometry import box

    out = tmp_path / "outputs"
    out.mkdir(parents=True)
    gdf = gpd.GeoDataFrame(
        {"score_mean": [0.9], "rank": [1]},
        geometry=[box(0, 0, 1, 1)],
        crs="EPSG:4326",
    )
    gdf.to_file(out / "targets.gpkg", driver="GPKG")

    cfg_content = _MINIMAL_CONFIG_YAML.replace("data/outputs", str(out))
    cfg2 = tmp_path / "cfg2b.yaml"
    cfg2.write_text(cfg_content)

    mock_exporter_inst = MagicMock()
    mock_exporter_inst.export.return_value = [out / "test.gpkg"]
    mock_exporter_cls = MagicMock(return_value=mock_exporter_inst)

    with patch("geoprospect.export.qgis.QGISExporter", mock_exporter_cls):
        result = runner.invoke(app, [
            "export", "--config", str(cfg2), "--format", "qgis",
        ])

    assert result.exit_code == 0


# ---------------------------------------------------------------------------
# report command (lines 145-167)
# ---------------------------------------------------------------------------

def test_report_command_builds_pdf(tmp_path):
    """report command reads targets.gpkg and calls build_executive_report (lines 150-167)."""
    import geopandas as gpd
    from shapely.geometry import box

    out = tmp_path / "outputs"
    out.mkdir(parents=True)
    gdf = gpd.GeoDataFrame(
        {"score_mean": [0.8], "rank": [1]},
        geometry=[box(0, 0, 1, 1)],
        crs="EPSG:4326",
    )
    gdf.to_file(out / "targets.gpkg", driver="GPKG")

    cfg_content = _MINIMAL_CONFIG_YAML.replace("data/outputs", str(out))
    cfg2 = tmp_path / "cfg_report.yaml"
    cfg2.write_text(cfg_content)

    with patch("geoprospect.reporting.pdf_report.build_executive_report") as mock_build:
        result = runner.invoke(app, ["report", "--config", str(cfg2)])

    assert result.exit_code == 0
    mock_build.assert_called_once()


# ---------------------------------------------------------------------------
# __main__ guard (line 196)
# ---------------------------------------------------------------------------

def test_cli_main_guard():
    """cli/main.py __main__ guard calls app() (line 196)."""
    import runpy
    import sys
    import geoprospect.cli.main as cli_mod

    # Provide --help so Typer exits cleanly with SystemExit(0)
    with patch("sys.argv", ["geo-prospect", "--help"]):
        with pytest.raises(SystemExit) as exc_info:
            runpy.run_path(cli_mod.__file__, run_name="__main__")

    assert exc_info.value.code == 0
