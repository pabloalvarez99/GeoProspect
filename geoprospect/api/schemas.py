from __future__ import annotations
import re
from datetime import datetime, date as _date
from typing import Optional, Annotated, Literal

from pydantic import BaseModel, field_validator, model_validator

DataSource = Literal["sentinel2", "landsat", "sentinel1", "aster", "emit", "alos"]


class JobCreate(BaseModel):
    name: str
    tile: str
    date: str              # YYYY-MM-DD
    bbox: list[float]      # [lon_min, lat_min, lon_max, lat_max]
    data_sources: list[DataSource] = ["sentinel2"]
    ndvi_threshold: float = 0.3
    weight_iron: float = 0.4
    weight_clay: float = 0.35
    weight_density: float = 0.25
    score_threshold: float = 0.65
    top_n: int = 10
    min_area_ha: float = 1.0

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v

    @field_validator("tile")
    @classmethod
    def tile_format(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^\d{2}[A-Z]{3}$", v):
            raise ValueError(
                "tile must be a 5-character MGRS code (e.g. '19JCH'): "
                "2 digits + 3 uppercase letters"
            )
        return v

    @field_validator("date")
    @classmethod
    def date_format(cls, v: str) -> str:
        try:
            d = _date.fromisoformat(v)
        except ValueError:
            raise ValueError("date must be in YYYY-MM-DD format")
        if d < _date(2015, 6, 23):
            raise ValueError("Sentinel-2 data is available from 2015-06-23 onwards")
        if d > _date.today():
            raise ValueError("date cannot be in the future")
        return v

    @field_validator("bbox")
    @classmethod
    def bbox_valid(cls, v: list[float]) -> list[float]:
        if len(v) != 4:
            raise ValueError("bbox must have exactly 4 values: [lon_min, lat_min, lon_max, lat_max]")
        lon_min, lat_min, lon_max, lat_max = v
        if not (-180 <= lon_min < lon_max <= 180):
            raise ValueError("bbox lon values must satisfy -180 ≤ lon_min < lon_max ≤ 180")
        if not (-90 <= lat_min < lat_max <= 90):
            raise ValueError("bbox lat values must satisfy -90 ≤ lat_min < lat_max ≤ 90")
        if (lon_max - lon_min) > 5 or (lat_max - lat_min) > 5:
            raise ValueError("bbox must be ≤ 5° per side to keep processing manageable")
        return v

    @field_validator("ndvi_threshold", "score_threshold")
    @classmethod
    def fraction_range(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError("must be between 0 and 1")
        return v

    @field_validator("top_n")
    @classmethod
    def top_n_positive(cls, v: int) -> int:
        if v < 1 or v > 100:
            raise ValueError("top_n must be between 1 and 100")
        return v

    @field_validator("min_area_ha")
    @classmethod
    def min_area_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("min_area_ha must be positive")
        return v

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "JobCreate":
        total = self.weight_iron + self.weight_clay + self.weight_density
        if abs(total - 1.0) > 0.05:
            raise ValueError(
                f"Weights must sum to 1.0 (got {total:.3f}). "
                "Adjust iron, clay, or density weight."
            )
        return self


class JobResponse(BaseModel):
    id: str
    name: str
    status: str
    error: Optional[str]
    data_dir: str
    created_at: datetime
    completed_at: Optional[datetime]
    bbox: Optional[list[float]] = None
    tile: Optional[str] = None
    date: Optional[str] = None

    model_config = {"from_attributes": True}
