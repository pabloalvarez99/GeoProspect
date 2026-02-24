# GeoProspect Web — Design Document

**Date:** 2026-02-23
**Status:** Approved

---

## 1. Overview

Web interface wrapping the existing GeoProspect Python pipeline. Geologists with no CLI access can configure, launch, and visualize prospectivity analyses through a browser.

**Scope:** Single organization, cloud-deployed, one active server instance.

---

## 2. Architecture

```
┌─────────────────────────────────────────────────────┐
│                    CLOUD SERVER                      │
│                                                      │
│  ┌──────────────┐    ┌───────────────────────────┐  │
│  │  React SPA   │◄───│     FastAPI backend        │  │
│  │  (Nginx)     │    │                            │  │
│  └──────────────┘    │  /api/jobs    → worker     │  │
│                      │  /api/layers  → TiTiler    │  │
│  ┌──────────────┐    │  /api/auth    → JWT        │  │
│  │  MapLibre    │◄───│                            │  │
│  │  GL JS       │    │  SQLite (job state)        │  │
│  └──────────────┘    └───────────┬───────────────┘  │
│                                  │                   │
│                      ┌───────────▼───────────────┐  │
│                      │  Pipeline Python existente │  │
│                      │  (sin modificar)           │  │
│                      └───────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

**Principles:**
- Existing Python pipeline reused **without any changes**
- FastAPI is a thin orchestration layer over HTTP instead of CLI
- TiTiler mounted inside FastAPI to serve GeoTIFFs as XYZ tiles — no separate process
- SQLite for job state (sufficient for single organization)
- React served as static files via Nginx

---

## 3. Backend

### New files (all existing modules unchanged)

```
geoprospect/
  api/
    main.py          ← FastAPI app, mounts TiTiler, CORS, auth middleware
    routes/
      jobs.py        ← CRUD for analyses
      layers.py      ← tile serving + file downloads
      auth.py        ← login/logout
    models.py        ← SQLAlchemy: Job, User tables
    worker.py        ← runs pipeline in thread pool
    progress.py      ← SSE: emits stage progress events
    deps.py          ← shared dependencies (DB session, current user)
```

### API Endpoints

```
POST   /api/auth/login
GET    /api/auth/me

POST   /api/jobs                              → create + launch analysis
GET    /api/jobs                              → list all jobs
GET    /api/jobs/{id}                         → job status + metadata
GET    /api/jobs/{id}/progress                → SSE stream (live progress)
DELETE /api/jobs/{id}                         → cancel / delete

GET    /api/jobs/{id}/layers                  → available layers list
GET    /api/tiles/{id}/{layer}/{z}/{x}/{y}.png → raster tiles via TiTiler
GET    /api/jobs/{id}/targets                 → GeoJSON ranked targets
GET    /api/jobs/{id}/download/{format}       → ZIP export
```

### Job State Machine

```
pending → downloading → preprocessing →
spectral → structural → prospectivity →
ranking → complete
        ↘ failed (with error message)
```

Each transition emitted via SSE to the frontend.

### Authentication

JWT (HS256), single role. All users see all jobs (single organization). Tokens expire after 24h.

---

## 4. Frontend

**Stack:** React + Vite + MapLibre GL JS + TanStack Query + Tailwind CSS

### Pages

```
/login              → simple form

/dashboard          → job list with status badges
                      [New Analysis] button → opens wizard
                      click job → /results/:id

/results/:id        → main viewer
                      left panel: toggleable layers with opacity sliders
                      center: interactive map
                      right panel: ranked targets table
                      top bar: [Compare] [Download]

/compare/:id1/:id2  → split-screen map
                      draggable divider
                      each half has independent layer selector
```

### New Analysis Wizard

```
Step 1: AOI
  → Draw bbox on map  OR  enter coordinates manually

Step 2: Data
  → Sentinel-2 tile (e.g. 19JCH)
  → Date (date picker)
  → DEM source (SRTM — only option for now)

Step 3: Parameters
  → Weight sliders (iron / clay / density) — enforced sum = 1.0
  → NDVI threshold slider
  → Top-N targets

Step 4: Confirm & Launch
  → Config summary
  → [Launch Pipeline] button
  → Live progress bar per stage
```

### Map Layers (toggleable, with opacity control)

| Layer | Type | Source |
|-------|------|--------|
| Prospectivity | colored raster | TiTiler XYZ tiles |
| NDVI | raster | TiTiler XYZ tiles |
| Iron Oxide | raster | TiTiler XYZ tiles |
| Clay Mineral | raster | TiTiler XYZ tiles |
| Hillshade | raster | TiTiler XYZ tiles |
| Lineaments | vector | GeoJSON endpoint |
| Targets | vector + labels | GeoJSON endpoint |

---

## 5. Storage

### Per-job directory layout

```
data/
  jobs/
    {job_id}/
      config.yaml
      raw/
        sentinel/
        dem/
      interim/
        bands_stack.tif
      outputs/
        indices/
        structural/
        prospectivity.tif
        targets.gpkg
        ranking.csv
        export/
```

Each job has an isolated directory → multiple jobs can run without collision.

---

## 6. Deployment

```yaml
# docker-compose.yml
services:
  backend:   # FastAPI on port 8000 (includes TiTiler)
  frontend:  # Nginx serving React build on port 80
```

Single `docker compose up` starts everything. Target: one cloud VM (DigitalOcean Droplet / AWS EC2) with Docker installed.

---

## 7. Reuse Summary

| Existing module | Reused as |
|----------------|-----------|
| `core/orchestrator.py` | Called from `api/worker.py` |
| `config/schema.py` + `loader.py` | Validates wizard-generated config |
| `spectral_indices/` | Unchanged |
| `structural_analysis/` | Unchanged |
| `prospectivity/` | Unchanged |
| `ranking/` | Unchanged |
| `export/` (all exporters) | Unchanged, generates downloadable ZIPs |
| `reporting/pdf_report.py` | Downloadable from endpoint |
| `ingestion/aws_sentinel.py` | Unchanged |
| `ingestion/dem_fetcher.py` | Unchanged |

**New code estimate:** ~600 lines backend (FastAPI) + ~800 lines frontend (React).
