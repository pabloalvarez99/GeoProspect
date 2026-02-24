# GeoProspect – Industrial Exploration Intelligence Tool
## Design Document
**Date:** 2026-02-23
**Author:** Senior Geospatial Software Engineer
**Status:** Approved

---

## 1. Overview

GeoProspect is an operational CLI tool for surface exploration decision support in the Coquimbo Region, Chile. It processes Sentinel-2 multispectral imagery and DEM data to produce prospectivity maps, ranked exploration targets, and industrial-grade exports compatible with Vulcan, Datamine, Leapfrog, QGIS, and Excel workflows.

**Not a prototype. Not academic. Production-grade geospatial software.**

---

## 2. Confirmed Requirements

| Parameter | Decision |
|-----------|----------|
| Optical data | Sentinel-2 L2A via AWS S3 (no auth, free) |
| Topographic data | SRTM/NASADEM via USGS/AWS |
| AOI scale | Mining property < 50 km², single tile |
| Lineament source | DEM-derived (hillshade + Canny/Sobel) |
| Deployment | CLI on geologist/engineer laptop, pip install |
| CRS | UTM WGS84 Zone 19S (EPSG:32719) |
| Python version | 3.11+ |

---

## 3. Architecture: Modular Pipeline with Orchestrator

**Pattern:** Each processing stage is an independent module with a `BaseProcessor` interface. The Orchestrator assembles and runs stages, checking for cached outputs before executing. Intermediate results persist as GeoTIFF/GPKG on disk.

**Principles applied:**
- Single Responsibility: each module has one job
- Open/Closed: extend via new processor classes, not modifying existing ones
- Dependency Inversion: all processors depend on abstractions (`BaseProcessor`, `BaseExporter`)
- Typed throughout with Python type hints
- Structured logging via `logging` + `rich`
- Config validation via Pydantic v2

---

## 4. Project Structure

```
geoprospect/
├── geoprospect/
│   ├── __init__.py
│   ├── core/
│   │   ├── base.py          # BaseProcessor ABC, PipelineResult dataclass
│   │   ├── orchestrator.py  # Pipeline runner, stage caching
│   │   └── exceptions.py    # GeoProspectError, IngestError, etc.
│   ├── config/
│   │   ├── schema.py        # Pydantic models: AppConfig, WeightsConfig, AOIConfig
│   │   └── loader.py        # load_config(path) → AppConfig
│   ├── ingestion/
│   │   ├── aws_sentinel.py  # Download Sentinel-2 L2A from AWS S3
│   │   └── dem_fetcher.py   # Download SRTM/NASADEM
│   ├── preprocessing/
│   │   ├── band_stack.py    # Stack bands → normalized raster
│   │   └── resampler.py     # Upsample 20m→10m (B11, B12)
│   ├── spectral_indices/
│   │   ├── base_index.py    # BaseIndex ABC
│   │   ├── ndvi.py          # NDVI = (B08-B04)/(B08+B04)
│   │   ├── iron_oxide.py    # Iron Oxide Ratio = B04/B02
│   │   └── clay_mineral.py  # Clay Mineral Ratio = B11/B12
│   ├── structural_analysis/
│   │   ├── hillshade.py     # Multi-azimuth hillshade generation
│   │   ├── lineament.py     # Canny edge detection → LineString GeoDataFrame
│   │   └── density.py       # KDE on lineaments → density raster
│   ├── prospectivity/
│   │   └── model.py         # Weighted overlay, normalization, NDVI mask
│   ├── ranking/
│   │   └── engine.py        # Contiguous zone clustering, Top-N targets
│   ├── export/
│   │   ├── base_exporter.py # BaseExporter ABC
│   │   ├── qgis.py          # GeoTIFF + GeoPackage + Shapefile
│   │   ├── leapfrog.py      # SHP + CSV XYZ
│   │   ├── datamine.py      # Structured CSV (ID,X,Y,Score,Area)
│   │   ├── vulcan.py        # CSV points/polygons + regular grid
│   │   └── excel.py         # Ranking CSV + Top-10 CSV
│   ├── reporting/
│   │   └── pdf_report.py    # ReportLab → executive PDF
│   └── cli/
│       └── main.py          # Typer CLI entry point
├── config/
│   └── default.yaml
├── data/
│   ├── raw/                 # gitignored
│   └── outputs/
├── tests/
│   ├── unit/
│   └── integration/
├── docs/plans/
├── pyproject.toml
└── README.md
```

---

## 5. Pipeline Data Flow

```
config.yaml → Orchestrator
                │
    ┌───────────▼────────────┐
    │  STAGE 1: INGESTION    │  → data/raw/sentinel/ + data/raw/dem/
    │  aws_sentinel.py       │
    │  dem_fetcher.py        │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  STAGE 2: PREPROCESS   │  → data/interim/bands_stack.tif
    │  band_stack.py         │     (5 bands, 10m resolution)
    │  resampler.py          │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  STAGE 3: INDICES      │  → data/outputs/indices/
    │  ndvi.tif              │     ndvi.tif, iron_oxide.tif, clay_mineral.tif
    │  iron_oxide.tif        │
    │  clay_mineral.tif      │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  STAGE 4: STRUCTURAL   │  → data/outputs/structural/
    │  hillshade.tif         │     hillshade.tif, lineaments.gpkg,
    │  lineaments.gpkg       │     structural_density.tif
    │  density.tif           │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  STAGE 5: PROSPECT.    │  → data/outputs/prospectivity.tif
    │  score = w1*iron +     │     Float32 [0,1], masked by NDVI
    │          w2*clay +     │
    │          w3*density    │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  STAGE 6: RANKING      │  → data/outputs/targets.gpkg
    │  Cluster → Top-N       │     data/outputs/ranking.csv
    └───────────┬────────────┘
                │
         ┌──────┴──────┐
         │             │
      EXPORT        REPORT
   (6 formats)    (PDF exec.)
```

**Cache mechanism:** Orchestrator checks if stage output exists. If yes and `--force` not set, stage is skipped. Allows re-running only the prospectivity model after changing weights without re-downloading imagery.

---

## 6. CLI Interface

```bash
# Download data
geo-prospect download --tile 19JCH --date 2023-10-15

# Full pipeline
geo-prospect run --config config/default.yaml

# Resume from specific stage
geo-prospect run --config config/default.yaml --from-stage prospectivity

# Export only
geo-prospect export --config config/default.yaml --format qgis datamine

# Generate report only
geo-prospect report --config config/default.yaml

# Check pipeline stage status
geo-prospect status --config config/default.yaml
```

---

## 7. Configuration Schema (config/default.yaml)

```yaml
project:
  name: "GeoProspect_Coquimbo_2024"
  crs: "EPSG:32719"

aoi:
  shapefile: "data/aoi/propiedad.shp"
  bbox: null  # [x_min, y_min, x_max, y_max] alternative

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
  formats: [qgis, leapfrog, datamine, vulcan, excel]
  output_dir: "data/outputs"

reporting:
  include_maps: true
  logo_path: null
```

---

## 8. Export Formats

| Software | Files | Format |
|----------|-------|--------|
| QGIS | prospectivity.tif, targets.gpkg, lineaments.shp | GeoTIFF + GeoPackage + Shapefile |
| Leapfrog | targets.shp, targets_xyz.csv | Shapefile + CSV (X,Y,Z,Score) |
| Datamine | targets_datamine.csv | CSV (ID,X,Y,Score,Area_ha) |
| Vulcan | targets_vulcan.csv, prospectivity_grid.csv | CSV points + regular grid |
| Excel | ranking_complete.csv, top10_targets.csv | CSV |

---

## 9. Testing Strategy

**Unit tests (critical):**
- `test_config.py` — Pydantic validation, invalid values, weight sum != 1.0
- `test_ndvi.py` — synthetic array with known NDVI values
- `test_iron_oxide.py` — mock band data
- `test_clay_mineral.py` — mock band data
- `test_prospectivity.py` — weighted overlay, normalization [0,1], NDVI mask
- `test_ranking.py` — clustering, top-N selection, centroids
- `test_exporters.py` — CSV column schemas, CRS validation

**Integration tests:**
- `test_pipeline.py` — full pipeline with synthetic 5x5 km rasters

**Target coverage:** ≥ 80% on core modules.

---

## 10. Future Scalability

Architecture is designed for extension without modification:
- PostGIS: replace GeoPackage persistence with `sqlalchemy` + `geoalchemy2`
- REST API: wrap orchestrator in FastAPI/async endpoint
- Web dashboard: expose outputs as XYZ tiles + GeoJSON via API
- Multi-area: run orchestrator per AOI in parallel (ProcessPoolExecutor)
- Temporal comparison: add `campaign_id` to config, version outputs by date

---

## 11. Dependencies

```
Python 3.11+
rasterio>=1.3
geopandas>=0.14
numpy>=1.26
scikit-learn>=1.3
scikit-image>=0.22  # Canny edge detection
shapely>=2.0
fiona>=1.9
typer>=0.9
rich>=13.0
reportlab>=4.0
pydantic>=2.0
pytest>=7.4
requests>=2.31     # AWS S3 HTTP download
scipy>=1.11        # KDE for structural density
PyYAML>=6.0
```
