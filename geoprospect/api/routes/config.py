from fastapi import APIRouter

router = APIRouter()


@router.get("/api/config")
def get_config():
    return {
        "default_bbox": [-71.5, -31.5, -70.0, -29.5],
        "default_tile": "19JCH",
        "default_date": "2023-10-15",
        "default_cloud_cover_max": 15,
        "weight_constraints": {"min": 0.0, "max": 1.0, "must_sum_to": 1.0},
        "default_weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
        "default_score_threshold": 0.65,
        "default_top_n": 10,
    }
