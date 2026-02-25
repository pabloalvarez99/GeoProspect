from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class JobCreate(BaseModel):
    name: str
    tile: str
    date: str              # YYYY-MM-DD
    bbox: list[float]      # [lon_min, lat_min, lon_max, lat_max]
    ndvi_threshold: float = 0.3
    weight_iron: float = 0.4
    weight_clay: float = 0.35
    weight_density: float = 0.25
    score_threshold: float = 0.65
    top_n: int = 10
    min_area_ha: float = 1.0


class JobResponse(BaseModel):
    id: str
    name: str
    status: str
    error: Optional[str]
    data_dir: str
    created_at: datetime
    completed_at: Optional[datetime]
    bbox: Optional[list[float]] = None

    model_config = {"from_attributes": True}
