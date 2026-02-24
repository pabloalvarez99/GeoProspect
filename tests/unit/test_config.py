import pytest
from pydantic import ValidationError
from geoprospect.config.schema import AppConfig, WeightsConfig, ProspectivityConfig


def test_weights_must_sum_to_one():
    with pytest.raises(ValidationError):
        WeightsConfig(iron_oxide=0.5, clay_mineral=0.5, structural_density=0.5)


def test_weights_valid():
    w = WeightsConfig(iron_oxide=0.40, clay_mineral=0.35, structural_density=0.25)
    assert abs(w.iron_oxide + w.clay_mineral + w.structural_density - 1.0) < 1e-6


def test_score_threshold_range():
    with pytest.raises(ValidationError):
        ProspectivityConfig(
            weights=WeightsConfig(iron_oxide=0.4, clay_mineral=0.35, structural_density=0.25),
            score_threshold=1.5,
        )


def test_full_config_loads():
    config = AppConfig.model_validate({
        "project": {"name": "test", "crs": "EPSG:32719"},
        "aoi": {"shapefile": None, "bbox": None},
        "sentinel2": {"tile": "19JCH", "date": "2023-10-15", "cloud_cover_max": 15},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
        "structural": {
            "hillshade_azimuths": [315, 45],
            "canny_sigma": 2.0,
            "canny_low_threshold": 0.1,
            "canny_high_threshold": 0.3,
            "kde_bandwidth": 500,
        },
        "prospectivity": {
            "weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
            "score_threshold": 0.65,
        },
        "ranking": {"top_n": 10, "min_area_ha": 1.0},
        "export": {"formats": ["qgis"], "output_dir": "data/outputs"},
        "reporting": {"include_maps": True, "logo_path": None},
    })
    assert config.project.name == "test"
    assert config.prospectivity.weights.iron_oxide == 0.4
