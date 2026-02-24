# GeoProspect Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a production-grade geospatial CLI tool for mining exploration prospectivity mapping in Coquimbo, Chile.

**Architecture:** Modular pipeline with independent processors (BaseProcessor ABC), orchestrator with stage caching, Pydantic config validation. Each stage persists GeoTIFF/GPKG to disk; orchestrator skips stages whose outputs already exist.

**Tech Stack:** Python 3.11+, rasterio, geopandas, numpy, scikit-image, scipy, shapely, typer, rich, reportlab, pydantic v2, pytest

---

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `geoprospect/__init__.py`
- Create: `geoprospect/core/__init__.py`
- Create: `geoprospect/config/__init__.py`
- Create: `geoprospect/ingestion/__init__.py`
- Create: `geoprospect/preprocessing/__init__.py`
- Create: `geoprospect/spectral_indices/__init__.py`
- Create: `geoprospect/structural_analysis/__init__.py`
- Create: `geoprospect/prospectivity/__init__.py`
- Create: `geoprospect/ranking/__init__.py`
- Create: `geoprospect/export/__init__.py`
- Create: `geoprospect/reporting/__init__.py`
- Create: `geoprospect/cli/__init__.py`
- Create: `config/default.yaml`
- Create: `.gitignore`

**Step 1: Create pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.backends.legacy:build"

[project]
name = "geoprospect"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "rasterio>=1.3",
    "geopandas>=0.14",
    "numpy>=1.26",
    "scikit-learn>=1.3",
    "scikit-image>=0.22",
    "shapely>=2.0",
    "fiona>=1.9",
    "typer>=0.9",
    "rich>=13.0",
    "reportlab>=4.0",
    "pydantic>=2.0",
    "requests>=2.31",
    "scipy>=1.11",
    "PyYAML>=6.0",
]

[project.scripts]
geo-prospect = "geoprospect.cli.main:app"

[project.optional-dependencies]
dev = ["pytest>=7.4", "pytest-cov>=4.1"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

**Step 2: Create all `__init__.py` files (all empty)**

Run: `mkdir -p geoprospect/{core,config,ingestion,preprocessing,spectral_indices,structural_analysis,prospectivity,ranking,export,reporting,cli} tests/{unit,integration} data/{raw,outputs} config`

**Step 3: Create config/default.yaml**

```yaml
project:
  name: "GeoProspect_Coquimbo_2024"
  crs: "EPSG:32719"

aoi:
  shapefile: null
  bbox: null  # [x_min, y_min, x_max, y_max]

sentinel2:
  tile: "19JCH"
  date: "2023-10-15"
  cloud_cover_max: 15

dem:
  source: "srtm"

spectral_indices:
  ndvi_vegetation_threshold: 0.3

structural:
  hillshade_azimuths: [315, 45, 135, 225]
  canny_sigma: 2.0
  canny_low_threshold: 0.1
  canny_high_threshold: 0.3
  kde_bandwidth: 500

prospectivity:
  weights:
    iron_oxide: 0.40
    clay_mineral: 0.35
    structural_density: 0.25
  score_threshold: 0.65

ranking:
  top_n: 10
  min_area_ha: 1.0

export:
  formats: ["qgis", "leapfrog", "datamine", "vulcan", "excel"]
  output_dir: "data/outputs"

reporting:
  include_maps: true
  logo_path: null
```

**Step 4: Create .gitignore**

```
data/raw/
data/outputs/
__pycache__/
*.pyc
.pytest_cache/
*.egg-info/
dist/
.coverage
```

**Step 5: Install in dev mode**

Run: `pip install -e ".[dev]"`

**Step 6: Commit**

```bash
git init
git add pyproject.toml config/ geoprospect/ tests/ .gitignore
git commit -m "feat: project scaffolding and pyproject.toml"
```

---

### Task 2: Config Schema (Pydantic)

**Files:**
- Create: `geoprospect/config/schema.py`
- Create: `tests/unit/test_config.py`

**Step 1: Write failing tests**

```python
# tests/unit/test_config.py
import pytest
from pydantic import ValidationError
from geoprospect.config.schema import AppConfig, WeightsConfig

def test_weights_must_sum_to_one():
    with pytest.raises(ValidationError):
        WeightsConfig(iron_oxide=0.5, clay_mineral=0.5, structural_density=0.5)

def test_weights_valid():
    w = WeightsConfig(iron_oxide=0.40, clay_mineral=0.35, structural_density=0.25)
    assert abs(w.iron_oxide + w.clay_mineral + w.structural_density - 1.0) < 1e-6

def test_score_threshold_range():
    with pytest.raises(ValidationError):
        from geoprospect.config.schema import ProspectivityConfig
        ProspectivityConfig(weights=WeightsConfig(iron_oxide=0.4, clay_mineral=0.35, structural_density=0.25), score_threshold=1.5)

def test_full_config_loads():
    config = AppConfig.model_validate({
        "project": {"name": "test", "crs": "EPSG:32719"},
        "aoi": {"shapefile": None, "bbox": None},
        "sentinel2": {"tile": "19JCH", "date": "2023-10-15", "cloud_cover_max": 15},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
        "structural": {"hillshade_azimuths": [315, 45], "canny_sigma": 2.0, "canny_low_threshold": 0.1, "canny_high_threshold": 0.3, "kde_bandwidth": 500},
        "prospectivity": {"weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25}, "score_threshold": 0.65},
        "ranking": {"top_n": 10, "min_area_ha": 1.0},
        "export": {"formats": ["qgis"], "output_dir": "data/outputs"},
        "reporting": {"include_maps": True, "logo_path": None},
    })
    assert config.project.name == "test"
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_config.py -v`
Expected: ImportError (module doesn't exist yet)

**Step 3: Implement schema.py**

```python
# geoprospect/config/schema.py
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

    @model_validator(mode="after")
    def at_least_one(self) -> "AOIConfig":
        # Both None is ok - means process full tile
        return self


class Sentinel2Config(BaseModel):
    tile: str
    date: str  # YYYY-MM-DD
    cloud_cover_max: int = 15


class DEMConfig(BaseModel):
    source: str = "srtm"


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
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_config.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/config/schema.py tests/unit/test_config.py
git commit -m "feat: pydantic config schema with validation"
```

---

### Task 3: Config Loader

**Files:**
- Create: `geoprospect/config/loader.py`

**Step 1: Implement**

```python
# geoprospect/config/loader.py
from pathlib import Path
import yaml
from geoprospect.config.schema import AppConfig


def load_config(path: str | Path) -> AppConfig:
    """Load and validate config from YAML file."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return AppConfig.model_validate(raw)
```

**Step 2: Test manually**

Run: `python -c "from geoprospect.config.loader import load_config; c = load_config('config/default.yaml'); print(c.project.name)"`
Expected: `GeoProspect_Coquimbo_2024`

**Step 3: Commit**

```bash
git add geoprospect/config/loader.py
git commit -m "feat: yaml config loader"
```

---

### Task 4: Core Base Classes and Exceptions

**Files:**
- Create: `geoprospect/core/exceptions.py`
- Create: `geoprospect/core/base.py`

**Step 1: Create exceptions.py**

```python
# geoprospect/core/exceptions.py

class GeoProspectError(Exception):
    """Base exception for GeoProspect."""

class IngestError(GeoProspectError):
    """Raised when data ingestion fails."""

class PreprocessError(GeoProspectError):
    """Raised during preprocessing."""

class IndexCalculationError(GeoProspectError):
    """Raised during spectral index calculation."""

class StructuralAnalysisError(GeoProspectError):
    """Raised during structural analysis."""

class ProspectivityError(GeoProspectError):
    """Raised during prospectivity modeling."""

class ExportError(GeoProspectError):
    """Raised during export."""

class ReportError(GeoProspectError):
    """Raised during report generation."""
```

**Step 2: Create base.py**

```python
# geoprospect/core/base.py
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import logging

logger = logging.getLogger(__name__)


@dataclass
class StageResult:
    """Result produced by a pipeline stage."""
    stage_name: str
    output_paths: dict[str, Path] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    skipped: bool = False


class BaseProcessor(ABC):
    """Abstract base for all pipeline stages."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def stage_name(self) -> str:
        """Unique identifier for this stage."""
        ...

    @abstractmethod
    def expected_outputs(self) -> list[Path]:
        """List of files this stage produces."""
        ...

    @abstractmethod
    def process(self, **kwargs: Any) -> StageResult:
        """Execute this stage and return result."""
        ...

    def is_cached(self) -> bool:
        """Return True if all expected outputs exist."""
        return all(p.exists() for p in self.expected_outputs())


class BaseExporter(ABC):
    """Abstract base for all exporters."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def format_name(self) -> str:
        """Exporter identifier (e.g. 'qgis', 'datamine')."""
        ...

    @abstractmethod
    def export(self, **kwargs: Any) -> list[Path]:
        """Run export and return list of created files."""
        ...
```

**Step 3: Commit**

```bash
git add geoprospect/core/exceptions.py geoprospect/core/base.py
git commit -m "feat: core base classes and exception hierarchy"
```

---

### Task 5: Orchestrator

**Files:**
- Create: `geoprospect/core/orchestrator.py`
- Create: `tests/unit/test_orchestrator.py`

**Step 1: Write failing test**

```python
# tests/unit/test_orchestrator.py
from pathlib import Path
from unittest.mock import MagicMock
from geoprospect.core.orchestrator import Orchestrator
from geoprospect.core.base import StageResult


def test_orchestrator_skips_cached_stage(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=False)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = True
    result = orch.run_stage(mock_stage)
    assert result.skipped is True
    mock_stage.process.assert_not_called()


def test_orchestrator_runs_uncached_stage(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=False)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = False
    mock_stage.process.return_value = StageResult(stage_name="test_stage")
    result = orch.run_stage(mock_stage)
    assert result.skipped is False
    mock_stage.process.assert_called_once()


def test_orchestrator_force_reruns_cached(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=True)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = True
    mock_stage.process.return_value = StageResult(stage_name="test_stage")
    result = orch.run_stage(mock_stage)
    assert result.skipped is False
    mock_stage.process.assert_called_once()
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_orchestrator.py -v`
Expected: ImportError

**Step 3: Implement orchestrator.py**

```python
# geoprospect/core/orchestrator.py
from __future__ import annotations
import logging
from pathlib import Path
from typing import Any
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from geoprospect.core.base import BaseProcessor, StageResult

console = Console()
logger = logging.getLogger(__name__)


class Orchestrator:
    """Runs pipeline stages with caching support."""

    def __init__(self, output_dir: Path, force: bool = False) -> None:
        self.output_dir = output_dir
        self.force = force
        self.results: dict[str, StageResult] = {}

    def run_stage(self, stage: BaseProcessor, **kwargs: Any) -> StageResult:
        """Run a stage, skipping if cached and force=False."""
        if not self.force and stage.is_cached():
            logger.info(f"[SKIP] {stage.stage_name} — cached outputs found")
            console.print(f"  [dim]↩ {stage.stage_name} (cached)[/dim]")
            result = StageResult(stage_name=stage.stage_name, skipped=True)
            self.results[stage.stage_name] = result
            return result

        console.print(f"  [bold cyan]▶ {stage.stage_name}[/bold cyan]")
        result = stage.process(**kwargs)
        self.results[stage.stage_name] = result
        console.print(f"  [green]✓ {stage.stage_name}[/green]")
        return result

    def get_result(self, stage_name: str) -> StageResult | None:
        return self.results.get(stage_name)
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_orchestrator.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/core/orchestrator.py tests/unit/test_orchestrator.py
git commit -m "feat: orchestrator with stage caching"
```

---

### Task 6: AWS Sentinel-2 Ingestion

**Files:**
- Create: `geoprospect/ingestion/aws_sentinel.py`
- Create: `tests/unit/test_aws_sentinel.py`

**Step 1: Write failing test**

```python
# tests/unit/test_aws_sentinel.py
from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader, build_band_url

def test_build_band_url_b04():
    url = build_band_url(tile="19JCH", date="2023-10-15", band="B04", resolution="R10m")
    assert "19/J/CH" in url
    assert "2023/10/15" in url
    assert "B04.jp2" in url

def test_build_band_url_b11():
    url = build_band_url(tile="19JCH", date="2023-10-15", band="B11", resolution="R20m")
    assert "R20m/B11.jp2" in url

def test_tile_parsing():
    dl = Sentinel2Downloader(output_dir="/tmp", tile="19JCH", date="2023-10-15")
    assert dl.zone == "19"
    assert dl.lat_band == "J"
    assert dl.grid_square == "CH"
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_aws_sentinel.py -v`
Expected: ImportError

**Step 3: Implement aws_sentinel.py**

```python
# geoprospect/ingestion/aws_sentinel.py
from __future__ import annotations
import logging
from pathlib import Path
import requests
from geoprospect.core.exceptions import IngestError

logger = logging.getLogger(__name__)

BASE_URL = "https://sentinel-s2-l2a.s3.amazonaws.com/tiles"

# Bands needed and their native resolution
REQUIRED_BANDS: dict[str, str] = {
    "B02": "R10m",
    "B04": "R10m",
    "B08": "R10m",
    "B11": "R20m",
    "B12": "R20m",
}


def build_band_url(tile: str, date: str, band: str, resolution: str) -> str:
    """Build public AWS S3 URL for a Sentinel-2 L2A band."""
    zone = tile[:2]
    lat_band = tile[2]
    grid_sq = tile[3:]
    year, month, day = date.split("-")
    return f"{BASE_URL}/{zone}/{lat_band}/{grid_sq}/{year}/{int(month)}/{int(day)}/0/{resolution}/{band}.jp2"


class Sentinel2Downloader:
    """Downloads required Sentinel-2 L2A bands from AWS Open Data."""

    def __init__(self, output_dir: str | Path, tile: str, date: str) -> None:
        self.output_dir = Path(output_dir)
        self.tile = tile
        self.date = date
        self.zone = tile[:2]
        self.lat_band = tile[2]
        self.grid_square = tile[3:]

    def download_all_bands(self) -> dict[str, Path]:
        """Download all required bands. Returns dict band→local_path."""
        tile_dir = self.output_dir / "sentinel" / self.tile / self.date
        tile_dir.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for band, resolution in REQUIRED_BANDS.items():
            local_path = tile_dir / f"{band}.jp2"
            if local_path.exists():
                logger.info(f"Band {band} already downloaded, skipping")
                paths[band] = local_path
                continue
            url = build_band_url(self.tile, self.date, band, resolution)
            logger.info(f"Downloading {band} from {url}")
            self._download_file(url, local_path)
            paths[band] = local_path
        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        try:
            response = requests.get(url, stream=True, timeout=60)
            response.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            logger.info(f"Saved {dest}")
        except requests.RequestException as e:
            raise IngestError(f"Failed to download {url}: {e}") from e
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_aws_sentinel.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/ingestion/aws_sentinel.py tests/unit/test_aws_sentinel.py
git commit -m "feat: sentinel-2 downloader via AWS open data"
```

---

### Task 7: DEM Fetcher (SRTM via USGS/EarthData)

**Files:**
- Create: `geoprospect/ingestion/dem_fetcher.py`

**Step 1: Implement**

```python
# geoprospect/ingestion/dem_fetcher.py
"""
Downloads SRTM 1-arc-second DEM tiles from USGS.
Tiles are named by their SW corner: N30W071, S30W071, etc.
For Coquimbo (approx 29-32°S, 70-72°W) typical tiles: S30W071, S31W071, etc.
Download uses the public OpenTopography / AWS SRTM endpoint.
"""
from __future__ import annotations
import logging
import math
from pathlib import Path
import requests
from geoprospect.core.exceptions import IngestError

logger = logging.getLogger(__name__)

SRTM_AWS_BASE = "https://s3.amazonaws.com/elevation-tiles-prod/skadi"


def latlon_to_srtm_tile(lat: float, lon: float) -> str:
    """Convert lat/lon to SRTM tile name, e.g. S30W071."""
    lat_floor = math.floor(lat)
    lon_floor = math.floor(lon)
    lat_hem = "N" if lat_floor >= 0 else "S"
    lon_hem = "E" if lon_floor >= 0 else "W"
    lat_str = f"{abs(lat_floor):02d}"
    lon_str = f"{abs(lon_floor):03d}"
    return f"{lat_hem}{lat_str}{lon_hem}{lon_str}"


class DEMFetcher:
    """Downloads SRTM/NASADEM elevation data."""

    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir) / "dem"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def download_for_bbox(self, bbox: tuple[float, float, float, float]) -> list[Path]:
        """
        Download all SRTM tiles covering the bbox.
        bbox: (lon_min, lat_min, lon_max, lat_max) in WGS84 degrees.
        Returns list of local .hgt paths.
        """
        lon_min, lat_min, lon_max, lat_max = bbox
        paths: list[Path] = []
        lat = math.floor(lat_min)
        while lat <= math.floor(lat_max):
            lon = math.floor(lon_min)
            while lon <= math.floor(lon_max):
                tile_name = latlon_to_srtm_tile(lat, lon)
                local_path = self.output_dir / f"{tile_name}.hgt.gz"
                if not local_path.exists():
                    url = f"{SRTM_AWS_BASE}/{tile_name[0:3]}/{tile_name}.hgt.gz"
                    logger.info(f"Downloading DEM tile {tile_name}")
                    self._download_file(url, local_path)
                paths.append(local_path)
                lon += 1
            lat += 1
        return paths

    def _download_file(self, url: str, dest: Path) -> None:
        try:
            r = requests.get(url, stream=True, timeout=60)
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(8192):
                    f.write(chunk)
        except requests.RequestException as e:
            raise IngestError(f"DEM download failed: {e}") from e
```

**Step 2: Commit**

```bash
git add geoprospect/ingestion/dem_fetcher.py
git commit -m "feat: srtm dem fetcher"
```

---

### Task 8: Band Stack Preprocessor

**Files:**
- Create: `geoprospect/preprocessing/resampler.py`
- Create: `geoprospect/preprocessing/band_stack.py`
- Create: `tests/unit/test_band_stack.py`

**Step 1: Write failing test**

```python
# tests/unit/test_band_stack.py
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from pathlib import Path
from geoprospect.preprocessing.band_stack import stack_bands


def make_test_tif(path: Path, data: np.ndarray, crs: str = "EPSG:32719") -> None:
    transform = from_bounds(0, 0, 100, 100, data.shape[1], data.shape[0])
    with rasterio.open(
        path, "w", driver="GTiff",
        height=data.shape[0], width=data.shape[1],
        count=1, dtype=data.dtype, crs=crs, transform=transform,
    ) as dst:
        dst.write(data, 1)


def test_stack_bands_produces_correct_shape(tmp_path):
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, np.random.randint(0, 10000, (100, 100), dtype=np.uint16))
        bands[name] = p
    out = tmp_path / "stack.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(100, 100))
    with rasterio.open(out) as src:
        assert src.count == 5
        assert src.height == 100
        assert src.width == 100


def test_stack_bands_values_preserved(tmp_path):
    arr = np.full((100, 100), 5000, dtype=np.uint16)
    bands = {}
    for name in ["B02", "B04", "B08", "B11", "B12"]:
        p = tmp_path / f"{name}.tif"
        make_test_tif(p, arr)
        bands[name] = p
    out = tmp_path / "stack.tif"
    stack_bands(band_paths=bands, output_path=out, target_shape=(100, 100))
    with rasterio.open(out) as src:
        data = src.read(1)
        assert data.mean() == pytest.approx(5000.0, rel=1e-2)
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_band_stack.py -v`
Expected: ImportError

**Step 3: Implement resampler.py**

```python
# geoprospect/preprocessing/resampler.py
import numpy as np
import rasterio
from rasterio.enums import Resampling
from pathlib import Path


def resample_to_shape(
    src_path: Path,
    target_shape: tuple[int, int],
    output_path: Path,
) -> Path:
    """Resample raster to target (height, width) using bilinear interpolation."""
    with rasterio.open(src_path) as src:
        data = src.read(
            out_shape=(src.count, target_shape[0], target_shape[1]),
            resampling=Resampling.bilinear,
        )
        scale_y = target_shape[0] / src.height
        scale_x = target_shape[1] / src.width
        transform = src.transform * src.transform.scale(1 / scale_x, 1 / scale_y)
        profile = src.profile.copy()
        profile.update(height=target_shape[0], width=target_shape[1], transform=transform)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(data)
    return output_path
```

**Step 4: Implement band_stack.py**

```python
# geoprospect/preprocessing/band_stack.py
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.preprocessing.resampler import resample_to_shape

logger = logging.getLogger(__name__)

BAND_ORDER = ["B02", "B04", "B08", "B11", "B12"]


def stack_bands(
    band_paths: dict[str, Path],
    output_path: Path,
    target_shape: tuple[int, int],
) -> Path:
    """
    Stack 5 Sentinel-2 bands into a single multi-band GeoTIFF.
    Resamples 20m bands (B11, B12) to target_shape if needed.
    target_shape: (height, width) of 10m bands.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    arrays: list[np.ndarray] = []
    profile = None

    for band_name in BAND_ORDER:
        path = band_paths[band_name]
        with rasterio.open(path) as src:
            if (src.height, src.width) != target_shape:
                logger.info(f"Resampling {band_name} from {src.height}x{src.width} to {target_shape}")
                tmp = output_path.parent / f"_tmp_{band_name}.tif"
                resample_to_shape(path, target_shape, tmp)
                with rasterio.open(tmp) as r:
                    arrays.append(r.read(1))
                    if profile is None:
                        profile = r.profile.copy()
                tmp.unlink(missing_ok=True)
            else:
                arrays.append(src.read(1))
                if profile is None:
                    profile = src.profile.copy()

    profile.update(count=len(BAND_ORDER), dtype=rasterio.float32)
    stacked = np.stack(arrays).astype(np.float32)

    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(stacked)

    logger.info(f"Band stack saved to {output_path}")
    return output_path
```

**Step 5: Run tests**

Run: `pytest tests/unit/test_band_stack.py -v`
Expected: All PASS

**Step 6: Commit**

```bash
git add geoprospect/preprocessing/ tests/unit/test_band_stack.py
git commit -m "feat: band stacking and resampler"
```

---

### Task 9: Spectral Indices

**Files:**
- Create: `geoprospect/spectral_indices/base_index.py`
- Create: `geoprospect/spectral_indices/ndvi.py`
- Create: `geoprospect/spectral_indices/iron_oxide.py`
- Create: `geoprospect/spectral_indices/clay_mineral.py`
- Create: `tests/unit/test_spectral_indices.py`

**Step 1: Write failing tests**

```python
# tests/unit/test_spectral_indices.py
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
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_spectral_indices.py -v`
Expected: ImportError

**Step 3: Implement base_index.py**

```python
# geoprospect/spectral_indices/base_index.py
from abc import ABC, abstractmethod
from pathlib import Path
import numpy as np


class BaseIndex(ABC):
    """Abstract base for spectral index calculators."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def compute(self, **bands: np.ndarray) -> np.ndarray: ...
```

**Step 4: Implement ndvi.py**

```python
# geoprospect/spectral_indices/ndvi.py
import numpy as np


def compute_ndvi(nir: np.ndarray, red: np.ndarray) -> np.ndarray:
    """NDVI = (NIR - Red) / (NIR + Red). Returns Float32 in [-1, 1]."""
    nir = nir.astype(np.float32)
    red = red.astype(np.float32)
    denom = nir + red
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(denom == 0, 0.0, (nir - red) / denom)
    return result.astype(np.float32)
```

**Step 5: Implement iron_oxide.py**

```python
# geoprospect/spectral_indices/iron_oxide.py
import numpy as np


def compute_iron_oxide(b04: np.ndarray, b02: np.ndarray) -> np.ndarray:
    """Iron Oxide Ratio = B04 / B02. Higher = more iron oxides."""
    b04 = b04.astype(np.float32)
    b02 = b02.astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(b02 == 0, 0.0, b04 / b02)
    return result.astype(np.float32)
```

**Step 6: Implement clay_mineral.py**

```python
# geoprospect/spectral_indices/clay_mineral.py
import numpy as np


def compute_clay_mineral(b11: np.ndarray, b12: np.ndarray) -> np.ndarray:
    """Clay Mineral Ratio = B11 / B12 (SWIR1/SWIR2). Higher = more clay/alunite."""
    b11 = b11.astype(np.float32)
    b12 = b12.astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(b12 == 0, 0.0, b11 / b12)
    return result.astype(np.float32)
```

**Step 7: Run tests**

Run: `pytest tests/unit/test_spectral_indices.py -v`
Expected: All PASS

**Step 8: Commit**

```bash
git add geoprospect/spectral_indices/ tests/unit/test_spectral_indices.py
git commit -m "feat: spectral indices (NDVI, iron oxide, clay mineral)"
```

---

### Task 10: Index Stage Processor (Writes GeoTIFFs)

**Files:**
- Create: `geoprospect/spectral_indices/index_stage.py`

**Step 1: Implement**

```python
# geoprospect/spectral_indices/index_stage.py
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.spectral_indices.ndvi import compute_ndvi
from geoprospect.spectral_indices.iron_oxide import compute_iron_oxide
from geoprospect.spectral_indices.clay_mineral import compute_clay_mineral

logger = logging.getLogger(__name__)

# Band indices in stack (0-based): B02=0, B04=1, B08=2, B11=3, B12=4
BAND_IDX = {"B02": 1, "B04": 2, "B08": 3, "B11": 4, "B12": 5}  # rasterio is 1-based


class SpectralIndexStage(BaseProcessor):
    """Computes NDVI, Iron Oxide Ratio, Clay Mineral Ratio from band stack."""

    stage_name = "spectral_indices"

    def __init__(self, output_dir: Path, band_stack_path: Path) -> None:
        super().__init__(output_dir)
        self.band_stack_path = band_stack_path

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "ndvi.tif",
            self.output_dir / "iron_oxide.tif",
            self.output_dir / "clay_mineral.tif",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.band_stack_path) as src:
            profile = src.profile.copy()
            profile.update(count=1, dtype=rasterio.float32)
            b02 = src.read(BAND_IDX["B02"]).astype(np.float32)
            b04 = src.read(BAND_IDX["B04"]).astype(np.float32)
            b08 = src.read(BAND_IDX["B08"]).astype(np.float32)
            b11 = src.read(BAND_IDX["B11"]).astype(np.float32)
            b12 = src.read(BAND_IDX["B12"]).astype(np.float32)

        indices = {
            "ndvi": compute_ndvi(nir=b08, red=b04),
            "iron_oxide": compute_iron_oxide(b04=b04, b02=b02),
            "clay_mineral": compute_clay_mineral(b11=b11, b12=b12),
        }

        output_paths: dict[str, Path] = {}
        for name, arr in indices.items():
            out_path = self.output_dir / f"{name}.tif"
            with rasterio.open(out_path, "w", **profile) as dst:
                dst.write(arr, 1)
            output_paths[name] = out_path
            logger.info(f"Saved {name} → {out_path}")

        return StageResult(stage_name=self.stage_name, output_paths=output_paths)
```

**Step 2: Commit**

```bash
git add geoprospect/spectral_indices/index_stage.py
git commit -m "feat: spectral index stage processor"
```

---

### Task 11: Structural Analysis

**Files:**
- Create: `geoprospect/structural_analysis/hillshade.py`
- Create: `geoprospect/structural_analysis/lineament.py`
- Create: `geoprospect/structural_analysis/density.py`
- Create: `geoprospect/structural_analysis/structural_stage.py`
- Create: `tests/unit/test_structural.py`

**Step 1: Write failing test**

```python
# tests/unit/test_structural.py
import numpy as np
import pytest
from geoprospect.structural_analysis.hillshade import compute_hillshade
from geoprospect.structural_analysis.lineament import detect_lineaments_array


def test_hillshade_output_shape():
    dem = np.random.rand(50, 50).astype(np.float32) * 1000
    result = compute_hillshade(dem=dem, azimuth=315.0, altitude=45.0, cell_size=30.0)
    assert result.shape == (50, 50)
    assert result.dtype == np.float32


def test_hillshade_values_in_range():
    dem = np.ones((50, 50), dtype=np.float32) * 1000  # flat terrain
    result = compute_hillshade(dem=dem, azimuth=315.0, altitude=45.0, cell_size=30.0)
    assert result.min() >= 0.0
    assert result.max() <= 255.0


def test_lineament_detection_returns_binary():
    # Synthetic image with a clear edge
    img = np.zeros((100, 100), dtype=np.float32)
    img[:, 50] = 255.0  # vertical line
    edges = detect_lineaments_array(img, sigma=1.0, low_threshold=0.05, high_threshold=0.2)
    assert edges.dtype == bool
    assert edges.shape == (100, 100)
    assert edges[:, 50].sum() > 50  # most of the line detected
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_structural.py -v`
Expected: ImportError

**Step 3: Implement hillshade.py**

```python
# geoprospect/structural_analysis/hillshade.py
import numpy as np


def compute_hillshade(
    dem: np.ndarray,
    azimuth: float = 315.0,
    altitude: float = 45.0,
    cell_size: float = 30.0,
) -> np.ndarray:
    """
    Compute hillshade from DEM array.
    azimuth: sun azimuth in degrees (0=N, 90=E)
    altitude: sun elevation angle in degrees
    cell_size: pixel size in metres
    Returns float32 array [0, 255].
    """
    dem = dem.astype(np.float64)
    az_rad = np.radians(360.0 - azimuth + 90.0)
    alt_rad = np.radians(altitude)

    dy, dx = np.gradient(dem, cell_size, cell_size)
    slope = np.arctan(np.sqrt(dx**2 + dy**2))
    aspect = np.arctan2(-dy, dx)

    shade = (
        np.cos(alt_rad) * np.cos(slope) +
        np.sin(alt_rad) * np.sin(slope) * np.cos(az_rad - aspect)
    )
    shade = np.clip(shade * 255.0, 0.0, 255.0)
    return shade.astype(np.float32)


def compute_multidirectional_hillshade(
    dem: np.ndarray,
    azimuths: list[float],
    altitude: float = 45.0,
    cell_size: float = 30.0,
) -> np.ndarray:
    """Average hillshade from multiple azimuths to enhance lineament visibility."""
    shades = [compute_hillshade(dem, az, altitude, cell_size) for az in azimuths]
    return np.mean(shades, axis=0).astype(np.float32)
```

**Step 4: Implement lineament.py**

```python
# geoprospect/structural_analysis/lineament.py
from __future__ import annotations
import numpy as np
from skimage.feature import canny
from skimage.morphology import skeletonize
import geopandas as gpd
from shapely.geometry import LineString
import rasterio
from rasterio.transform import AffineTransformer


def detect_lineaments_array(
    image: np.ndarray,
    sigma: float = 2.0,
    low_threshold: float = 0.1,
    high_threshold: float = 0.3,
) -> np.ndarray:
    """Run Canny edge detection on a 2D array. Returns bool edge mask."""
    normalized = (image - image.min()) / (image.ptp() + 1e-10)
    edges = canny(
        normalized.astype(np.float64),
        sigma=sigma,
        low_threshold=low_threshold,
        high_threshold=high_threshold,
    )
    return edges


def edges_to_geodataframe(
    edges: np.ndarray,
    transform: rasterio.transform.Affine,
    crs: str,
    min_length_px: int = 5,
) -> gpd.GeoDataFrame:
    """
    Convert edge pixels to LineString GeoDataFrame.
    Groups connected edge pixels into line segments.
    """
    from skimage.measure import label, regionprops

    skeleton = skeletonize(edges)
    labeled = label(skeleton)
    lines = []
    transformer = AffineTransformer(transform)

    for region in regionprops(labeled):
        coords = region.coords  # (row, col)
        if len(coords) < min_length_px:
            continue
        # Convert pixel coords to geographic coords
        xy = [transformer.xy(r, c) for r, c in coords]
        if len(xy) >= 2:
            lines.append(LineString(xy))

    return gpd.GeoDataFrame(
        {"id": range(len(lines)), "geometry": lines},
        crs=crs,
    )
```

**Step 5: Implement density.py**

```python
# geoprospect/structural_analysis/density.py
import numpy as np
from scipy.ndimage import gaussian_filter


def compute_lineament_density(
    edge_mask: np.ndarray,
    bandwidth_px: float = 15.0,
) -> np.ndarray:
    """
    Estimate structural density via Gaussian KDE on edge pixels.
    bandwidth_px: sigma in pixels (convert metres / cell_size externally).
    Returns float32 density raster normalised to [0, 1].
    """
    edge_float = edge_mask.astype(np.float32)
    density = gaussian_filter(edge_float, sigma=bandwidth_px)
    max_val = density.max()
    if max_val > 0:
        density = density / max_val
    return density.astype(np.float32)
```

**Step 6: Implement structural_stage.py**

```python
# geoprospect/structural_analysis/structural_stage.py
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult
from geoprospect.structural_analysis.hillshade import compute_multidirectional_hillshade
from geoprospect.structural_analysis.lineament import detect_lineaments_array, edges_to_geodataframe
from geoprospect.structural_analysis.density import compute_lineament_density

logger = logging.getLogger(__name__)


class StructuralAnalysisStage(BaseProcessor):
    """Generates hillshade, lineaments, and structural density from DEM."""

    stage_name = "structural_analysis"

    def __init__(self, output_dir: Path, dem_path: Path, config) -> None:
        super().__init__(output_dir)
        self.dem_path = dem_path
        self.config = config  # StructuralConfig

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "hillshade.tif",
            self.output_dir / "lineaments.gpkg",
            self.output_dir / "structural_density.tif",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.dem_path) as src:
            dem = src.read(1).astype(np.float32)
            transform = src.transform
            crs = src.crs.to_string()
            cell_size = abs(src.transform.a)
            profile = src.profile.copy()

        # Hillshade
        shade = compute_multidirectional_hillshade(
            dem, self.config.hillshade_azimuths, cell_size=cell_size
        )
        shade_path = self.output_dir / "hillshade.tif"
        profile.update(count=1, dtype=rasterio.float32)
        with rasterio.open(shade_path, "w", **profile) as dst:
            dst.write(shade, 1)

        # Lineaments
        edges = detect_lineaments_array(
            shade,
            sigma=self.config.canny_sigma,
            low_threshold=self.config.canny_low_threshold,
            high_threshold=self.config.canny_high_threshold,
        )
        lines_gdf = edges_to_geodataframe(edges, transform, crs)
        lines_path = self.output_dir / "lineaments.gpkg"
        lines_gdf.to_file(lines_path, driver="GPKG")

        # Density
        bandwidth_px = self.config.kde_bandwidth / cell_size
        density = compute_lineament_density(edges, bandwidth_px=bandwidth_px)
        density_path = self.output_dir / "structural_density.tif"
        with rasterio.open(density_path, "w", **profile) as dst:
            dst.write(density, 1)

        logger.info(f"Structural analysis complete: {len(lines_gdf)} lineaments detected")
        return StageResult(
            stage_name=self.stage_name,
            output_paths={
                "hillshade": shade_path,
                "lineaments": lines_path,
                "structural_density": density_path,
            },
            metadata={"lineament_count": len(lines_gdf)},
        )
```

**Step 7: Run tests**

Run: `pytest tests/unit/test_structural.py -v`
Expected: All PASS

**Step 8: Commit**

```bash
git add geoprospect/structural_analysis/ tests/unit/test_structural.py
git commit -m "feat: structural analysis (hillshade, lineaments, density)"
```

---

### Task 12: Prospectivity Model

**Files:**
- Create: `geoprospect/prospectivity/model.py`
- Create: `tests/unit/test_prospectivity.py`

**Step 1: Write failing tests**

```python
# tests/unit/test_prospectivity.py
import numpy as np
import pytest
from geoprospect.prospectivity.model import compute_prospectivity, normalize_raster


def test_normalize_raster_range():
    arr = np.array([[1.0, 2.0, 3.0, 4.0, 5.0]])
    result = normalize_raster(arr)
    assert result.min() == pytest.approx(0.0, abs=1e-6)
    assert result.max() == pytest.approx(1.0, abs=1e-6)


def test_normalize_constant_array():
    arr = np.full((5, 5), 3.0)
    result = normalize_raster(arr)
    # All values equal → normalize to 0.0
    assert (result == 0.0).all()


def test_prospectivity_weighted_sum():
    iron = np.full((10, 10), 1.0, dtype=np.float32)
    clay = np.full((10, 10), 1.0, dtype=np.float32)
    density = np.full((10, 10), 1.0, dtype=np.float32)
    ndvi = np.full((10, 10), 0.0, dtype=np.float32)  # no vegetation
    score = compute_prospectivity(
        iron_oxide=iron, clay_mineral=clay, structural_density=density,
        ndvi=ndvi, w_iron=0.4, w_clay=0.35, w_density=0.25,
        ndvi_threshold=0.3,
    )
    # All inputs at max after normalisation → score should be 1.0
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
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_prospectivity.py -v`
Expected: ImportError

**Step 3: Implement model.py**

```python
# geoprospect/prospectivity/model.py
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import rasterio
from geoprospect.core.base import BaseProcessor, StageResult

logger = logging.getLogger(__name__)


def normalize_raster(arr: np.ndarray) -> np.ndarray:
    """Min-max normalize to [0, 1]. Constant arrays return all zeros."""
    arr = arr.astype(np.float32)
    min_val, max_val = arr.min(), arr.max()
    if max_val - min_val < 1e-10:
        return np.zeros_like(arr)
    return ((arr - min_val) / (max_val - min_val)).astype(np.float32)


def compute_prospectivity(
    iron_oxide: np.ndarray,
    clay_mineral: np.ndarray,
    structural_density: np.ndarray,
    ndvi: np.ndarray,
    w_iron: float,
    w_clay: float,
    w_density: float,
    ndvi_threshold: float = 0.3,
) -> np.ndarray:
    """
    Weighted overlay prospectivity model.
    Pixels with NDVI > threshold (vegetation) are masked to 0.
    Returns float32 score in [0, 1].
    """
    iron_n = normalize_raster(iron_oxide)
    clay_n = normalize_raster(clay_mineral)
    density_n = normalize_raster(structural_density)

    score = w_iron * iron_n + w_clay * clay_n + w_density * density_n
    score = np.clip(score, 0.0, 1.0).astype(np.float32)

    # Mask vegetation
    vegetation_mask = ndvi > ndvi_threshold
    score[vegetation_mask] = 0.0

    return score


class ProspectivityStage(BaseProcessor):
    """Computes weighted overlay prospectivity score."""

    stage_name = "prospectivity"

    def __init__(self, output_dir: Path, indices_dir: Path, structural_dir: Path, config) -> None:
        super().__init__(output_dir)
        self.indices_dir = indices_dir
        self.structural_dir = structural_dir
        self.config = config  # ProspectivityConfig + SpectralIndicesConfig

    def expected_outputs(self) -> list[Path]:
        return [self.output_dir / "prospectivity.tif"]

    def process(self, **kwargs) -> StageResult:
        def read_tif(path: Path) -> tuple[np.ndarray, dict]:
            with rasterio.open(path) as src:
                return src.read(1).astype(np.float32), src.profile.copy()

        iron, profile = read_tif(self.indices_dir / "iron_oxide.tif")
        clay, _ = read_tif(self.indices_dir / "clay_mineral.tif")
        density, _ = read_tif(self.structural_dir / "structural_density.tif")
        ndvi, _ = read_tif(self.indices_dir / "ndvi.tif")

        w = self.config.prospectivity.weights
        score = compute_prospectivity(
            iron_oxide=iron,
            clay_mineral=clay,
            structural_density=density,
            ndvi=ndvi,
            w_iron=w.iron_oxide,
            w_clay=w.clay_mineral,
            w_density=w.structural_density,
            ndvi_threshold=self.config.spectral_indices.ndvi_vegetation_threshold,
        )

        out_path = self.output_dir / "prospectivity.tif"
        profile.update(count=1, dtype=rasterio.float32)
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(score, 1)

        stats = {"mean": float(score.mean()), "max": float(score.max()), "min": float(score.min())}
        logger.info(f"Prospectivity: mean={stats['mean']:.3f}, max={stats['max']:.3f}")
        return StageResult(stage_name=self.stage_name, output_paths={"prospectivity": out_path}, metadata=stats)
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_prospectivity.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/prospectivity/model.py tests/unit/test_prospectivity.py
git commit -m "feat: prospectivity weighted overlay model"
```

---

### Task 13: Ranking Engine

**Files:**
- Create: `geoprospect/ranking/engine.py`
- Create: `tests/unit/test_ranking.py`

**Step 1: Write failing tests**

```python
# tests/unit/test_ranking.py
import numpy as np
import pytest
import geopandas as gpd
from geoprospect.ranking.engine import rank_targets, cluster_high_score_pixels


def test_clustering_finds_blobs():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9  # blob 1
    score[70:85, 70:85] = 0.8  # blob 2
    clusters = cluster_high_score_pixels(score, threshold=0.7)
    assert clusters.max() >= 2  # at least 2 clusters found


def test_ranking_returns_geodataframe():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9
    score[70:85, 70:85] = 0.75
    from rasterio.transform import from_bounds
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    gdf = rank_targets(
        score=score, transform=transform, crs="EPSG:32719",
        top_n=5, min_area_ha=0.01,
    )
    assert isinstance(gdf, gpd.GeoDataFrame)
    assert "score_mean" in gdf.columns
    assert "score_max" in gdf.columns
    assert "area_ha" in gdf.columns
    assert "rank" in gdf.columns
    assert len(gdf) >= 2


def test_ranking_sorted_by_score():
    score = np.zeros((100, 100), dtype=np.float32)
    score[10:20, 10:20] = 0.9
    score[70:85, 70:85] = 0.75
    from rasterio.transform import from_bounds
    transform = from_bounds(700000, -3300000, 701000, -3299000, 100, 100)
    gdf = rank_targets(score=score, transform=transform, crs="EPSG:32719", top_n=10, min_area_ha=0.001)
    assert gdf.iloc[0]["rank"] == 1
    assert gdf.iloc[0]["score_mean"] >= gdf.iloc[-1]["score_mean"]
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_ranking.py -v`
Expected: ImportError

**Step 3: Implement engine.py**

```python
# geoprospect/ranking/engine.py
from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import geopandas as gpd
from shapely.geometry import shape
from rasterio import features
from rasterio.transform import Affine
from scipy.ndimage import label
from geoprospect.core.base import BaseProcessor, StageResult

logger = logging.getLogger(__name__)


def cluster_high_score_pixels(
    score: np.ndarray,
    threshold: float,
) -> np.ndarray:
    """Label contiguous regions above threshold. Returns integer label array."""
    binary = score >= threshold
    labeled, _ = label(binary)
    return labeled


def rank_targets(
    score: np.ndarray,
    transform: Affine,
    crs: str,
    top_n: int,
    min_area_ha: float,
) -> gpd.GeoDataFrame:
    """
    Find, score and rank exploration targets.
    Returns GeoDataFrame sorted by score_mean descending.
    """
    threshold = score[score > 0].mean() if (score > 0).any() else 0.5
    labeled = cluster_high_score_pixels(score, threshold=threshold)
    pixel_area_m2 = abs(transform.a * transform.e)
    pixel_area_ha = pixel_area_m2 / 10_000.0

    records = []
    for cluster_id in range(1, labeled.max() + 1):
        mask = labeled == cluster_id
        n_pixels = mask.sum()
        area_ha = n_pixels * pixel_area_ha
        if area_ha < min_area_ha:
            continue
        cluster_scores = score[mask]
        # Get polygon geometry from rasterio features
        shapes = list(features.shapes(
            mask.astype(np.uint8), mask=mask, transform=transform
        ))
        if not shapes:
            continue
        geom = shape(shapes[0][0])
        centroid = geom.centroid
        records.append({
            "cluster_id": cluster_id,
            "score_mean": float(cluster_scores.mean()),
            "score_max": float(cluster_scores.max()),
            "area_ha": float(area_ha),
            "n_pixels": int(n_pixels),
            "x_centroid": centroid.x,
            "y_centroid": centroid.y,
            "geometry": geom,
        })

    if not records:
        return gpd.GeoDataFrame(columns=["rank", "score_mean", "score_max", "area_ha", "geometry"], crs=crs)

    gdf = gpd.GeoDataFrame(records, crs=crs)
    gdf = gdf.sort_values("score_mean", ascending=False).head(top_n).reset_index(drop=True)
    gdf["rank"] = gdf.index + 1
    return gdf


class RankingStage(BaseProcessor):
    """Clusters prospectivity raster and produces ranked target polygons."""

    stage_name = "ranking"

    def __init__(self, output_dir: Path, prospectivity_path: Path, config) -> None:
        super().__init__(output_dir)
        self.prospectivity_path = prospectivity_path
        self.config = config  # RankingConfig + ProspectivityConfig

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "targets.gpkg",
            self.output_dir / "ranking.csv",
        ]

    def process(self, **kwargs) -> StageResult:
        import rasterio
        with rasterio.open(self.prospectivity_path) as src:
            score = src.read(1).astype(np.float32)
            transform = src.transform
            crs = src.crs.to_string()

        gdf = rank_targets(
            score=score,
            transform=transform,
            crs=crs,
            top_n=self.config.ranking.top_n,
            min_area_ha=self.config.ranking.min_area_ha,
        )

        targets_path = self.output_dir / "targets.gpkg"
        gdf.to_file(targets_path, driver="GPKG")

        csv_path = self.output_dir / "ranking.csv"
        gdf.drop(columns=["geometry"]).to_csv(csv_path, index=False)

        logger.info(f"Ranking complete: {len(gdf)} targets identified")
        return StageResult(
            stage_name=self.stage_name,
            output_paths={"targets": targets_path, "ranking_csv": csv_path},
            metadata={"target_count": len(gdf)},
        )
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_ranking.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/ranking/engine.py tests/unit/test_ranking.py
git commit -m "feat: ranking engine with spatial clustering"
```

---

### Task 14: Exporters

**Files:**
- Create: `geoprospect/export/base_exporter.py` (already in base.py — use that)
- Create: `geoprospect/export/qgis.py`
- Create: `geoprospect/export/leapfrog.py`
- Create: `geoprospect/export/datamine.py`
- Create: `geoprospect/export/vulcan.py`
- Create: `geoprospect/export/excel.py`
- Create: `tests/unit/test_exporters.py`

**Step 1: Write failing tests**

```python
# tests/unit/test_exporters.py
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from pathlib import Path
from shapely.geometry import Point, Polygon
from geoprospect.export.datamine import DatamineExporter
from geoprospect.export.vulcan import VulcanExporter
from geoprospect.export.excel import ExcelExporter


def make_targets_gdf():
    return gpd.GeoDataFrame({
        "rank": [1, 2],
        "score_mean": [0.85, 0.72],
        "score_max": [0.92, 0.80],
        "area_ha": [12.5, 8.3],
        "x_centroid": [700500.0, 702000.0],
        "y_centroid": [-3299500.0, -3298000.0],
        "geometry": [
            Polygon([(700400, -3299600), (700600, -3299600), (700600, -3299400), (700400, -3299400)]),
            Polygon([(701900, -3298100), (702100, -3298100), (702100, -3297900), (701900, -3297900)]),
        ],
    }, crs="EPSG:32719")


def test_datamine_export_creates_csv(tmp_path):
    exp = DatamineExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    assert len(files) == 1
    df = pd.read_csv(files[0])
    assert set(["ID", "X", "Y", "Score", "Area_ha"]).issubset(df.columns)
    assert len(df) == 2


def test_vulcan_export_creates_csv(tmp_path):
    exp = VulcanExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    csv_files = [f for f in files if f.suffix == ".csv"]
    assert len(csv_files) >= 1
    df = pd.read_csv(csv_files[0])
    assert "X" in df.columns and "Y" in df.columns


def test_excel_export_creates_csvs(tmp_path):
    exp = ExcelExporter(output_dir=tmp_path)
    gdf = make_targets_gdf()
    files = exp.export(targets=gdf)
    assert len(files) == 2  # ranking_complete + top10
```

**Step 2: Run to verify failure**

Run: `pytest tests/unit/test_exporters.py -v`
Expected: ImportError

**Step 3: Implement exporters**

```python
# geoprospect/export/qgis.py
from __future__ import annotations
import shutil
from pathlib import Path
import geopandas as gpd
import rasterio
from geoprospect.core.base import BaseExporter

class QGISExporter(BaseExporter):
    format_name = "qgis"

    def export(self, targets: gpd.GeoDataFrame, prospectivity_path: Path,
               lineaments_path: Path, **kwargs) -> list[Path]:
        out = self.output_dir
        created = []
        # GeoTIFF
        dst = out / "prospectivity.tif"
        shutil.copy2(prospectivity_path, dst)
        created.append(dst)
        # GeoPackage
        gpkg_path = out / "targets.gpkg"
        targets.to_file(gpkg_path, driver="GPKG")
        created.append(gpkg_path)
        # Shapefile
        shp_path = out / "lineaments.shp"
        if lineaments_path.exists():
            gdf = gpd.read_file(lineaments_path)
            gdf.to_file(shp_path)
            created.append(shp_path)
        return created
```

```python
# geoprospect/export/leapfrog.py
from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter

class LeapfrogExporter(BaseExporter):
    format_name = "leapfrog"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        out = self.output_dir
        created = []
        # Shapefile
        shp = out / "targets.shp"
        targets.to_file(shp)
        created.append(shp)
        # CSV XYZ
        csv = out / "targets_xyz.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean"]].copy()
        df.rename(columns={"x_centroid": "X", "y_centroid": "Y", "score_mean": "Score"}, inplace=True)
        df["Z"] = 0.0
        df.to_csv(csv, index=False)
        created.append(csv)
        return created
```

```python
# geoprospect/export/datamine.py
from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter

class DatamineExporter(BaseExporter):
    format_name = "datamine"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        csv = self.output_dir / "targets_datamine.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean", "area_ha"]].copy()
        df.rename(columns={
            "rank": "ID",
            "x_centroid": "X",
            "y_centroid": "Y",
            "score_mean": "Score",
            "area_ha": "Area_ha",
        }, inplace=True)
        df.to_csv(csv, index=False)
        return [csv]
```

```python
# geoprospect/export/vulcan.py
from __future__ import annotations
from pathlib import Path
import numpy as np
import geopandas as gpd
import rasterio
from geoprospect.core.base import BaseExporter

class VulcanExporter(BaseExporter):
    format_name = "vulcan"

    def export(self, targets: gpd.GeoDataFrame,
               prospectivity_path: Path | None = None, **kwargs) -> list[Path]:
        created = []
        # Points CSV
        csv = self.output_dir / "targets_vulcan.csv"
        df = targets[["rank", "x_centroid", "y_centroid", "score_mean", "area_ha"]].copy()
        df.rename(columns={"rank": "ID", "x_centroid": "X", "y_centroid": "Y",
                           "score_mean": "Score"}, inplace=True)
        df["Type"] = "POINT"
        df.to_csv(csv, index=False)
        created.append(csv)
        # Grid CSV (sample prospectivity raster)
        if prospectivity_path and prospectivity_path.exists():
            grid_csv = self.output_dir / "prospectivity_grid.csv"
            with rasterio.open(prospectivity_path) as src:
                data = src.read(1)
                rows, cols = np.where(data > 0)
                xs, ys = rasterio.transform.xy(src.transform, rows, cols)
            import pandas as pd
            pd.DataFrame({"X": xs, "Y": ys, "Score": data[rows, cols]}).to_csv(grid_csv, index=False)
            created.append(grid_csv)
        return created
```

```python
# geoprospect/export/excel.py
from __future__ import annotations
from pathlib import Path
import geopandas as gpd
from geoprospect.core.base import BaseExporter

class ExcelExporter(BaseExporter):
    format_name = "excel"

    def export(self, targets: gpd.GeoDataFrame, **kwargs) -> list[Path]:
        df = targets.drop(columns=["geometry"], errors="ignore")
        complete = self.output_dir / "ranking_complete.csv"
        df.to_csv(complete, index=False)
        top10 = self.output_dir / "top10_targets.csv"
        df.head(10).to_csv(top10, index=False)
        return [complete, top10]
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_exporters.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/export/ tests/unit/test_exporters.py
git commit -m "feat: exporters for QGIS, Leapfrog, Datamine, Vulcan, Excel"
```

---

### Task 15: PDF Report Generator

**Files:**
- Create: `geoprospect/reporting/pdf_report.py`

**Step 1: Implement**

```python
# geoprospect/reporting/pdf_report.py
from __future__ import annotations
import logging
from datetime import datetime
from pathlib import Path
import geopandas as gpd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

logger = logging.getLogger(__name__)

PAGE_W, PAGE_H = A4


def build_executive_report(
    output_path: Path,
    project_name: str,
    targets: gpd.GeoDataFrame,
    stats: dict,
    logo_path: Path | None = None,
) -> Path:
    """Generate executive PDF report with rankings and statistics."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2.5*cm, bottomMargin=2*cm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=20,
                                  textColor=colors.HexColor("#1a3a5c"), alignment=TA_CENTER)
    h1_style = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=14,
                               textColor=colors.HexColor("#1a3a5c"), spaceAfter=6)
    body_style = ParagraphStyle("body", parent=styles["Normal"], fontSize=10, leading=14)
    small_style = ParagraphStyle("small", parent=styles["Normal"], fontSize=8, textColor=colors.grey)

    story = []

    # Header
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("GeoProspect", title_style))
    story.append(Paragraph("Industrial Exploration Intelligence Report", styles["Heading2"]))
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#1a3a5c")))
    story.append(Spacer(1, 0.3*cm))

    # Metadata
    story.append(Paragraph(f"<b>Project:</b> {project_name}", body_style))
    story.append(Paragraph(f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}", body_style))
    story.append(Paragraph(f"<b>Region:</b> Coquimbo, Chile", body_style))
    story.append(Paragraph(f"<b>CRS:</b> UTM WGS84 Zone 19S (EPSG:32719)", body_style))
    story.append(Spacer(1, 0.5*cm))

    # Statistics
    story.append(Paragraph("1. Model Statistics", h1_style))
    stat_data = [["Parameter", "Value"]]
    for k, v in stats.items():
        stat_data.append([str(k), f"{v:.4f}" if isinstance(v, float) else str(v)])
    stat_table = Table(stat_data, colWidths=[8*cm, 8*cm])
    stat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f4f8")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(stat_table)
    story.append(Spacer(1, 0.5*cm))

    # Ranking table
    story.append(Paragraph("2. Exploration Target Ranking", h1_style))
    if len(targets) > 0:
        df = targets.drop(columns=["geometry"], errors="ignore")
        col_map = {
            "rank": "Rank", "score_mean": "Score Mean", "score_max": "Score Max",
            "area_ha": "Area (ha)", "x_centroid": "X (m)", "y_centroid": "Y (m)",
        }
        display_cols = [c for c in col_map if c in df.columns]
        headers = [col_map[c] for c in display_cols]
        table_data = [headers]
        for _, row in df.head(10).iterrows():
            row_vals = []
            for c in display_cols:
                v = row[c]
                row_vals.append(f"{v:.2f}" if isinstance(v, float) else str(v))
            table_data.append(row_vals)
        col_width = 16*cm / len(display_cols)
        rank_table = Table(table_data, colWidths=[col_width]*len(display_cols))
        rank_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e7d32")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8f5e9")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(rank_table)
    story.append(Spacer(1, 0.5*cm))

    # Interpretation
    story.append(Paragraph("3. Technical Interpretation", h1_style))
    if len(targets) > 0:
        top = targets.iloc[0]
        interp = (
            f"The model identified <b>{len(targets)} exploration targets</b> above the prospectivity threshold. "
            f"The highest-ranked target (Target #1) exhibits a mean prospectivity score of "
            f"<b>{top['score_mean']:.3f}</b> covering approximately <b>{top['area_ha']:.1f} ha</b>, "
            f"centred at coordinates X={top['x_centroid']:.0f} m, Y={top['y_centroid']:.0f} m (UTM 19S). "
            f"High scores reflect elevated iron oxide alteration, clay mineral anomalies, and structural "
            f"density consistent with hydrothermal or porphyry-type mineralisation indicators. "
            f"Zones with NDVI above threshold were automatically excluded to remove vegetation cover bias."
        )
        story.append(Paragraph(interp, body_style))
    story.append(Spacer(1, 0.3*cm))

    # Recommendation
    story.append(Paragraph("4. Recommendation", h1_style))
    if len(targets) >= 1:
        top_targets = targets.head(3)
        rec_lines = ["Priority targets recommended for follow-up field verification:"]
        for _, t in top_targets.iterrows():
            rec_lines.append(
                f"• <b>Target #{int(t['rank'])}</b>: Score={t['score_mean']:.3f}, "
                f"Area={t['area_ha']:.1f} ha — X={t['x_centroid']:.0f}, Y={t['y_centroid']:.0f}"
            )
        rec_lines.append("")
        rec_lines.append("Recommended next steps: (1) Ground-truth spectral anomalies with field mapping. "
                          "(2) Collect rock chip samples at centroid locations. "
                          "(3) Consider IP survey over top-ranked targets.")
        for line in rec_lines:
            story.append(Paragraph(line, body_style))

    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
    story.append(Paragraph("Generated by GeoProspect v0.1.0 — Confidential", small_style))

    doc.build(story)
    logger.info(f"PDF report saved to {output_path}")
    return output_path
```

**Step 2: Commit**

```bash
git add geoprospect/reporting/pdf_report.py
git commit -m "feat: executive PDF report generator"
```

---

### Task 16: CLI Entry Point

**Files:**
- Create: `geoprospect/cli/main.py`

**Step 1: Implement**

```python
# geoprospect/cli/main.py
from __future__ import annotations
import logging
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.logging import RichHandler

app = typer.Typer(name="geo-prospect", help="GeoProspect – Industrial Exploration Intelligence Tool")
console = Console()

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)


def _load_cfg(config: Path):
    from geoprospect.config.loader import load_config
    return load_config(config)


@app.command()
def download(
    tile: str = typer.Option(..., help="Sentinel-2 tile ID, e.g. 19JCH"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD"),
    output_dir: Path = typer.Option(Path("data/raw"), help="Output directory"),
):
    """Download Sentinel-2 bands and DEM for a tile/date."""
    from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader
    console.print(f"[bold]Downloading Sentinel-2 tile {tile} for {date}[/bold]")
    dl = Sentinel2Downloader(output_dir=output_dir, tile=tile, date=date)
    paths = dl.download_all_bands()
    for band, path in paths.items():
        console.print(f"  [green]✓[/green] {band} → {path}")


@app.command()
def run(
    config: Path = typer.Option(Path("config/default.yaml"), help="Path to config.yaml"),
    from_stage: Optional[str] = typer.Option(None, help="Resume from this stage"),
    force: bool = typer.Option(False, help="Force re-run all stages"),
):
    """Run the full prospectivity pipeline."""
    cfg = _load_cfg(config)
    console.print(f"[bold cyan]GeoProspect Pipeline — {cfg.project.name}[/bold cyan]")
    _run_pipeline(cfg, from_stage=from_stage, force=force)


def _run_pipeline(cfg, from_stage: str | None = None, force: bool = False):
    from pathlib import Path as P
    from geoprospect.core.orchestrator import Orchestrator
    from geoprospect.preprocessing.band_stack import stack_bands
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
    from geoprospect.prospectivity.model import ProspectivityStage
    from geoprospect.ranking.engine import RankingStage
    import rasterio

    out = P(cfg.export.output_dir)
    orch = Orchestrator(output_dir=out, force=force)

    stages_order = ["spectral_indices", "structural_analysis", "prospectivity", "ranking"]
    skip_until = from_stage
    skipping = skip_until is not None

    # Paths
    raw_dir = P("data/raw")
    interim_dir = P("data/interim")
    interim_dir.mkdir(parents=True, exist_ok=True)
    band_stack_path = interim_dir / "bands_stack.tif"
    dem_path = raw_dir / "dem" / "dem_merged.tif"
    indices_dir = out / "indices"
    structural_dir = out / "structural"

    # Stage: spectral indices
    if not skipping or skip_until == "spectral_indices":
        skipping = False
        stage = SpectralIndexStage(output_dir=indices_dir, band_stack_path=band_stack_path)
        orch.run_stage(stage)

    # Stage: structural analysis
    if not skipping or skip_until == "structural_analysis":
        skipping = False
        stage = StructuralAnalysisStage(output_dir=structural_dir, dem_path=dem_path, config=cfg.structural)
        orch.run_stage(stage)

    # Stage: prospectivity
    if not skipping or skip_until == "prospectivity":
        skipping = False
        stage = ProspectivityStage(output_dir=out, indices_dir=indices_dir, structural_dir=structural_dir, config=cfg)
        orch.run_stage(stage)

    # Stage: ranking
    if not skipping or skip_until == "ranking":
        skipping = False
        stage = RankingStage(output_dir=out, prospectivity_path=out / "prospectivity.tif", config=cfg)
        orch.run_stage(stage)

    console.print("\n[bold green]Pipeline complete.[/bold green]")


@app.command()
def export(
    config: Path = typer.Option(Path("config/default.yaml")),
    format: list[str] = typer.Option(["qgis", "datamine"], help="Export formats"),
):
    """Export results to specified formats."""
    cfg = _load_cfg(config)
    _run_exports(cfg, formats=format)


def _run_exports(cfg, formats: list[str]):
    import geopandas as gpd
    from geoprospect.export.qgis import QGISExporter
    from geoprospect.export.leapfrog import LeapfrogExporter
    from geoprospect.export.datamine import DatamineExporter
    from geoprospect.export.vulcan import VulcanExporter
    from geoprospect.export.excel import ExcelExporter
    from pathlib import Path as P

    out = P(cfg.export.output_dir)
    targets_path = out / "targets.gpkg"
    if not targets_path.exists():
        console.print("[red]targets.gpkg not found. Run pipeline first.[/red]")
        raise typer.Exit(1)

    targets = gpd.read_file(targets_path)
    export_base = out / "export"

    exporter_map = {
        "qgis": QGISExporter,
        "leapfrog": LeapfrogExporter,
        "datamine": DatamineExporter,
        "vulcan": VulcanExporter,
        "excel": ExcelExporter,
    }

    for fmt in formats:
        if fmt not in exporter_map:
            console.print(f"[yellow]Unknown format: {fmt}[/yellow]")
            continue
        exp = exporter_map[fmt](output_dir=export_base / fmt)
        files = exp.export(
            targets=targets,
            prospectivity_path=out / "prospectivity.tif",
            lineaments_path=out / "structural" / "lineaments.gpkg",
        )
        console.print(f"[green]✓ {fmt}[/green]: {len(files)} files exported")


@app.command()
def report(
    config: Path = typer.Option(Path("config/default.yaml")),
):
    """Generate executive PDF report."""
    cfg = _load_cfg(config)
    import geopandas as gpd
    from geoprospect.reporting.pdf_report import build_executive_report
    from pathlib import Path as P

    out = P(cfg.export.output_dir)
    targets = gpd.read_file(out / "targets.gpkg")
    report_path = out / "report" / f"{cfg.project.name}_Report.pdf"
    build_executive_report(
        output_path=report_path,
        project_name=cfg.project.name,
        targets=targets,
        stats={"targets_found": len(targets), "top_score": float(targets["score_mean"].max()) if len(targets) else 0},
        logo_path=cfg.reporting.logo_path,
    )
    console.print(f"[bold green]Report saved to {report_path}[/bold green]")


@app.command()
def status(
    config: Path = typer.Option(Path("config/default.yaml")),
):
    """Show which pipeline stages have completed outputs."""
    cfg = _load_cfg(config)
    out = Path(cfg.export.output_dir)
    checks = {
        "Band stack": Path("data/interim/bands_stack.tif"),
        "NDVI": out / "indices/ndvi.tif",
        "Iron Oxide": out / "indices/iron_oxide.tif",
        "Clay Mineral": out / "indices/clay_mineral.tif",
        "Hillshade": out / "structural/hillshade.tif",
        "Lineaments": out / "structural/lineaments.gpkg",
        "Struct. Density": out / "structural/structural_density.tif",
        "Prospectivity": out / "prospectivity.tif",
        "Targets": out / "targets.gpkg",
        "Ranking CSV": out / "ranking.csv",
    }
    console.print("\n[bold]Pipeline Status[/bold]")
    for name, path in checks.items():
        icon = "[green]✓[/green]" if path.exists() else "[red]✗[/red]"
        console.print(f"  {icon} {name}")


if __name__ == "__main__":
    app()
```

**Step 2: Test CLI**

Run: `geo-prospect --help`
Expected: Help text with download, run, export, report, status commands

**Step 3: Commit**

```bash
git add geoprospect/cli/main.py
git commit -m "feat: typer CLI with download, run, export, report, status"
```

---

### Task 17: Integration Test

**Files:**
- Create: `tests/integration/test_pipeline.py`

**Step 1: Implement**

```python
# tests/integration/test_pipeline.py
"""
Integration test using synthetic 100x100 rasters.
Does NOT download real data — tests the full processing chain.
"""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
import geopandas as gpd
from pathlib import Path


def write_synthetic_band(path: Path, value: float, shape=(100, 100)):
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=1,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        arr = np.full(shape, value, dtype=np.float32)
        # Add anomaly patch
        arr[30:45, 30:45] = value * 2.5
        dst.write(arr, 1)


def write_dem(path: Path, shape=(100, 100)):
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    dem = np.random.rand(*shape).astype(np.float32) * 500 + 1000
    # Add ridge feature
    dem[40:60, :] += 200
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=1,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(dem, 1)


def write_band_stack(path: Path, shape=(100, 100)):
    """Write synthetic 5-band stack: B02, B04, B08, B11, B12."""
    transform = from_bounds(700000, -3300000, 701000, -3299000, shape[1], shape[0])
    bands = []
    base_values = [1000, 2000, 6000, 3500, 2500]  # reflectance-like
    for val in base_values:
        arr = np.full(shape, val, dtype=np.float32)
        arr[30:45, 30:45] = val * 2.0  # anomaly
        bands.append(arr)
    stacked = np.stack(bands)
    with rasterio.open(
        path, "w", driver="GTiff",
        height=shape[0], width=shape[1], count=5,
        dtype=rasterio.float32, crs="EPSG:32719", transform=transform,
    ) as dst:
        dst.write(stacked)


def test_spectral_index_stage(tmp_path):
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    stack_path = tmp_path / "stack.tif"
    write_band_stack(stack_path)
    stage = SpectralIndexStage(output_dir=tmp_path / "indices", band_stack_path=stack_path)
    result = stage.process()
    assert (tmp_path / "indices" / "ndvi.tif").exists()
    assert (tmp_path / "indices" / "iron_oxide.tif").exists()
    assert (tmp_path / "indices" / "clay_mineral.tif").exists()


def test_structural_stage(tmp_path):
    from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
    from geoprospect.config.schema import StructuralConfig
    dem_path = tmp_path / "dem.tif"
    write_dem(dem_path)
    cfg = StructuralConfig()
    stage = StructuralAnalysisStage(output_dir=tmp_path / "structural", dem_path=dem_path, config=cfg)
    result = stage.process()
    assert (tmp_path / "structural" / "hillshade.tif").exists()
    assert (tmp_path / "structural" / "lineaments.gpkg").exists()
    assert (tmp_path / "structural" / "structural_density.tif").exists()


def test_full_pipeline_produces_ranking(tmp_path):
    """Test spectral → prospectivity → ranking chain with synthetic data."""
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    from geoprospect.prospectivity.model import ProspectivityStage
    from geoprospect.ranking.engine import RankingStage
    from geoprospect.config.schema import (
        AppConfig, ProjectConfig, AOIConfig, Sentinel2Config, DEMConfig,
        SpectralIndicesConfig, StructuralConfig, WeightsConfig, ProspectivityConfig,
        RankingConfig, ExportConfig, ReportingConfig,
    )
    from pathlib import Path as P

    # Create synthetic structural density
    structural_dir = tmp_path / "structural"
    structural_dir.mkdir()
    write_synthetic_band(structural_dir / "structural_density.tif", 0.3)

    # Create band stack
    interim = tmp_path / "interim"
    interim.mkdir()
    stack_path = interim / "stack.tif"
    write_band_stack(stack_path)

    # Run spectral indices
    indices_dir = tmp_path / "indices"
    SpectralIndexStage(output_dir=indices_dir, band_stack_path=stack_path).process()

    # Build minimal config
    cfg = AppConfig(
        project=ProjectConfig(name="test", crs="EPSG:32719"),
        aoi=AOIConfig(),
        sentinel2=Sentinel2Config(tile="19JCH", date="2023-10-15"),
        dem=DEMConfig(),
        spectral_indices=SpectralIndicesConfig(ndvi_vegetation_threshold=0.3),
        structural=StructuralConfig(),
        prospectivity=ProspectivityConfig(
            weights=WeightsConfig(iron_oxide=0.4, clay_mineral=0.35, structural_density=0.25),
            score_threshold=0.65,
        ),
        ranking=RankingConfig(top_n=5, min_area_ha=0.001),
        export=ExportConfig(formats=["qgis"], output_dir=P(str(tmp_path / "outputs"))),
        reporting=ReportingConfig(),
    )

    prospect_dir = tmp_path / "outputs"
    ProspectivityStage(
        output_dir=prospect_dir, indices_dir=indices_dir,
        structural_dir=structural_dir, config=cfg,
    ).process()

    RankingStage(
        output_dir=prospect_dir,
        prospectivity_path=prospect_dir / "prospectivity.tif",
        config=cfg,
    ).process()

    assert (prospect_dir / "targets.gpkg").exists()
    gdf = gpd.read_file(prospect_dir / "targets.gpkg")
    assert len(gdf) >= 1
    assert "score_mean" in gdf.columns
    assert "rank" in gdf.columns
```

**Step 2: Run all tests**

Run: `pytest tests/ -v --tb=short`
Expected: All tests PASS

**Step 3: Check coverage**

Run: `pytest tests/ --cov=geoprospect --cov-report=term-missing`
Expected: ≥ 80% coverage on core modules

**Step 4: Final commit**

```bash
git add tests/integration/test_pipeline.py
git commit -m "test: integration test for full pipeline with synthetic data"
```

---

### Task 18: README

**Files:**
- Create: `README.md`

**Step 1: Create README.md**

```markdown
# GeoProspect

Industrial Exploration Intelligence Tool for mining surface exploration in Coquimbo Region, Chile.

## Install

```bash
pip install -e ".[dev]"
```

## Quick Start

```bash
# Download Sentinel-2 data
geo-prospect download --tile 19JCH --date 2023-10-15

# Run full pipeline
geo-prospect run --config config/default.yaml

# Export to all formats
geo-prospect export --config config/default.yaml

# Generate executive PDF
geo-prospect report --config config/default.yaml

# Check pipeline status
geo-prospect status
```

## Config

Edit `config/default.yaml` to adjust AOI, weights, thresholds, and export formats.

## Outputs

Compatible with: QGIS · Leapfrog · Datamine · Vulcan · Excel

## Tests

```bash
pytest tests/ -v --cov=geoprospect
```
```

**Step 2: Final commit**

```bash
git add README.md
git commit -m "docs: README with install and usage"
```

---

## Summary

| Task | Module | Status |
|------|--------|--------|
| 1 | Project scaffolding | ☐ |
| 2 | Config schema (Pydantic) | ☐ |
| 3 | Config loader | ☐ |
| 4 | Core base classes | ☐ |
| 5 | Orchestrator | ☐ |
| 6 | AWS Sentinel-2 downloader | ☐ |
| 7 | DEM fetcher | ☐ |
| 8 | Band stack preprocessor | ☐ |
| 9 | Spectral indices (NDVI, Iron, Clay) | ☐ |
| 10 | Index stage processor | ☐ |
| 11 | Structural analysis | ☐ |
| 12 | Prospectivity model | ☐ |
| 13 | Ranking engine | ☐ |
| 14 | Exporters (5 formats) | ☐ |
| 15 | PDF report | ☐ |
| 16 | CLI | ☐ |
| 17 | Integration test | ☐ |
| 18 | README | ☐ |
