"""Tests for geoprospect.config.loader."""
import pytest
import yaml
from pathlib import Path
from geoprospect.config.loader import load_config


VALID_CONFIG = {
    "project": {"name": "test", "crs": "EPSG:32719"},
    "aoi": {"bbox": [-71.5, -31.5, -70.0, -29.5]},
    "sentinel2": {"tile": "19HBB", "date": "2023-01-01", "cloud_cover_max": 20},
    "dem": {"source": "srtm"},
    "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
    "structural": {
        "hillshade_azimuths": [315],
        "canny_sigma": 2.0,
        "canny_low_threshold": 0.1,
        "canny_high_threshold": 0.3,
        "kde_bandwidth": 500.0,
    },
    "prospectivity": {
        "weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
        "score_threshold": 0.65,
    },
    "ranking": {"top_n": 5, "min_area_ha": 1.0},
    "export": {"formats": ["excel"], "output_dir": "outputs"},
    "reporting": {"include_maps": False, "logo_path": None},
}


def test_load_config_valid(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.dump(VALID_CONFIG))
    cfg = load_config(cfg_path)
    assert cfg.project.name == "test"
    assert cfg.sentinel2.tile == "19HBB"


def test_load_config_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError, match="Config file not found"):
        load_config(tmp_path / "nonexistent.yaml")


def test_load_config_returns_appconfig(tmp_path):
    from geoprospect.config.schema import AppConfig
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.dump(VALID_CONFIG))
    cfg = load_config(cfg_path)
    assert isinstance(cfg, AppConfig)
