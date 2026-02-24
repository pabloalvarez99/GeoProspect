# GeoProspect

Industrial Exploration Intelligence Tool for mining surface exploration in Coquimbo Region, Chile.

## Install

```bash
pip install -e ".[dev]"
```

> **Python 3.14 note:** Uses `pyogrio` instead of `fiona` (no wheel for Python 3.14 yet). `geopandas>=1.0` handles this natively.

## Quick Start

```bash
# Download Sentinel-2 bands and DEM
geo-prospect download --tile 19JCH --date 2023-10-15

# Run full pipeline
geo-prospect run --config config/default.yaml

# Resume from a specific stage (uses cache)
geo-prospect run --config config/default.yaml --from-stage prospectivity

# Export to all formats
geo-prospect export --config config/default.yaml --format qgis --format datamine

# Generate executive PDF report
geo-prospect report --config config/default.yaml

# Check pipeline status
geo-prospect status --config config/default.yaml
```

## Pipeline Stages

```
Sentinel-2 + DEM → Band Stack → Spectral Indices → Structural Analysis → Prospectivity → Ranking
```

| Stage | Output |
|-------|--------|
| Ingestion | `data/raw/sentinel/` + `data/raw/dem/` |
| Preprocessing | `data/interim/bands_stack.tif` |
| Spectral Indices | `data/outputs/indices/{ndvi,iron_oxide,clay_mineral}.tif` |
| Structural Analysis | `data/outputs/structural/{hillshade,lineaments,structural_density}` |
| Prospectivity | `data/outputs/prospectivity.tif` |
| Ranking | `data/outputs/targets.gpkg` + `ranking.csv` |

## Config

Edit `config/default.yaml` to adjust:

- AOI: shapefile or bounding box
- Sentinel-2 tile and date
- Spectral thresholds (NDVI vegetation mask)
- Prospectivity weights (iron oxide / clay mineral / structural density)
- Ranking parameters (top-N targets, minimum area)
- Export formats

## Outputs

Compatible with: **QGIS** · **Leapfrog** · **Datamine** · **Vulcan** · **Excel**

```
data/outputs/
├── indices/          # GeoTIFF spectral index rasters
├── structural/       # Hillshade, lineaments (GPKG), density raster
├── prospectivity.tif # Score [0–1] Float32
├── targets.gpkg      # Ranked exploration target polygons
├── ranking.csv       # Tabular summary with centroids
├── export/           # Software-specific formats
└── report/           # Executive PDF report
```

## Tests

```bash
pytest tests/ -v --cov=geoprospect
```

Core module coverage: >80% on spectral indices, prospectivity, ranking, and structural analysis modules.
