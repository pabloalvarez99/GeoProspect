from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator


class ProjectConfig(BaseModel):
    name: str
    crs: str = "EPSG:32719"


class AOIConfig(BaseModel):
    shapefile: Optional[Path] = None
    bbox: Optional[list[float]] = None


class Sentinel2Config(BaseModel):
    tile: str
    date: str  # YYYY-MM-DD
    cloud_cover_max: int = 15


class DEMConfig(BaseModel):
    source: str = "copdem"


class SpectralIndicesConfig(BaseModel):
    ndvi_vegetation_threshold: float = 0.3


class StructuralConfig(BaseModel):
    hillshade_azimuths: list[int] = [315, 45, 135, 225]
    canny_sigma: float = 2.0
    canny_low_threshold: float = 0.1
    canny_high_threshold: float = 0.3
    kde_bandwidth: float = 500.0


class WeightsConfig(BaseModel):
    iron_oxide: float
    clay_mineral: float
    structural_density: float

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "WeightsConfig":
        total = self.iron_oxide + self.clay_mineral + self.structural_density
        if abs(total - 1.0) > 1e-4:
            raise ValueError(f"Weights must sum to 1.0, got {total:.4f}")
        return self


class ProspectivityConfig(BaseModel):
    weights: WeightsConfig
    score_threshold: float = 0.65

    @field_validator("score_threshold")
    @classmethod
    def threshold_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("score_threshold must be between 0.0 and 1.0")
        return v


class RankingConfig(BaseModel):
    top_n: int = 10
    min_area_ha: float = 1.0


class ExportConfig(BaseModel):
    formats: list[str] = ["qgis"]
    output_dir: Path = Path("data/outputs")


class ReportingConfig(BaseModel):
    include_maps: bool = True
    logo_path: Optional[Path] = None


class AppConfig(BaseModel):
    project: ProjectConfig
    aoi: AOIConfig
    sentinel2: Sentinel2Config
    dem: DEMConfig
    spectral_indices: SpectralIndicesConfig
    structural: StructuralConfig
    prospectivity: ProspectivityConfig
    ranking: RankingConfig
    export: ExportConfig
    reporting: ReportingConfig
