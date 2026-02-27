# Mineral Search + Spanish UI Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** (A) Mineral presets in wizard auto-configure weights; (B) per-index scores saved per target so results table can filter by spectral index; plus full Spanish UI.

**Architecture:**
- A: Pure frontend — `MINERAL_PRESETS` constant + dropdown in `WeightsStep`; selecting a preset calls `setForm({...weights})`, any manual slider movement resets to "Personalizado".
- B backend: `RankingStage.process()` samples iron_oxide, clay_mineral, ndvi rasters at each target centroid using `rasterio.sample()` and stores as new columns in `targets.gpkg`. Frontend reads them from the GeoJSON response (already returned by the existing `/targets` endpoint).
- B frontend: TargetTable adds a sort/filter select above the list; each target row shows a dominant-index badge.
- Spanish: in-place string replacement across all JSX files — no i18n library.

**Tech Stack:** React, FastAPI, rasterio, geopandas, maplibre-gl

---

## Task 1: Mineral presets — frontend only

**Files:**
- Modify: `web/src/components/NewAnalysisWizard.jsx`

No backend change needed. The weights are sent to the API as before.

**Step 1: Add MINERAL_PRESETS constant at the top of NewAnalysisWizard.jsx (after imports)**

```jsx
const MINERAL_PRESETS = [
  { id: '',        label: 'Personalizado',     iron: null,  clay: null,  density: null },
  { id: 'copper',  label: 'Cobre porfídico',   iron: 0.45,  clay: 0.40,  density: 0.15 },
  { id: 'iron',    label: 'Hierro',            iron: 0.70,  clay: 0.15,  density: 0.15 },
  { id: 'gold',    label: 'Oro epitermal',     iron: 0.35,  clay: 0.30,  density: 0.35 },
  { id: 'lithium', label: 'Litio / Salares',   iron: 0.15,  clay: 0.70,  density: 0.15 },
]
```

**Step 2: Add `mineral` state and preset handler inside `NewAnalysisWizard`**

Inside the component (after `const [error, setError] = useState('')`):

```jsx
const [mineral, setMineral] = useState('')

function handlePreset(id) {
  setMineral(id)
  const p = MINERAL_PRESETS.find(m => m.id === id)
  if (p && p.iron !== null) {
    setForm(f => ({ ...f, weight_iron: p.iron, weight_clay: p.clay, weight_density: p.density }))
  }
}

function handleWeightChange(key, val) {
  setMineral('')  // reset to Personalizado when user touches sliders
  setForm(f => ({ ...f, [key]: val }))
}
```

**Step 3: Add preset dropdown to `WeightsStep` props and render**

Change `WeightsStep` signature to accept `mineral` and `onPreset` and `onWeightChange`:

```jsx
function WeightsStep({ form, setForm, mineral, onPreset, onWeightChange }) {
  const total = +(form.weight_iron + form.weight_clay + form.weight_density).toFixed(4)
  return (
    <div className="space-y-4">
      {/* Mineral preset selector */}
      <div>
        <label className="block text-sm text-gray-400 mb-1">Mineral objetivo</label>
        <select
          value={mineral}
          onChange={e => onPreset(e.target.value)}
          className="w-full bg-gray-800 rounded px-3 py-2 text-sm"
        >
          {MINERAL_PRESETS.map(p => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>
      </div>

      {/* Existing sliders — replace setForm calls with onWeightChange */}
      {[
        ['Óxido de Hierro', 'weight_iron'],
        ['Mineral de Arcilla', 'weight_clay'],
        ['Densidad Estructural', 'weight_density'],
      ].map(([label, key]) => (
        <label key={key} className="block">
          <div className="flex justify-between text-sm">
            <span className="text-gray-400">{label}</span>
            <span>{form[key].toFixed(2)}</span>
          </div>
          <input type="range" min="0" max="1" step="0.05" value={form[key]}
            onChange={e => onWeightChange(key, +e.target.value)}
            className="w-full accent-emerald-500" />
        </label>
      ))}

      <div className={`text-xs ${Math.abs(total - 1) < 0.01 ? 'text-gray-500' : 'text-red-400'}`}>
        Suma de pesos: {total.toFixed(2)} {Math.abs(total - 1) >= 0.01 && '(debe ser 1.00)'}
      </div>
      {/* NDVI threshold unchanged */}
      ...
    </div>
  )
}
```

**Step 4: Pass new props when rendering WeightsStep in steps array**

Find where `WeightsStep` is rendered inside `steps` and update:
```jsx
{ title: 'Pesos', content: <WeightsStep form={form} setForm={setForm} mineral={mineral} onPreset={handlePreset} onWeightChange={handleWeightChange} /> }
```

**Step 5: Build frontend to verify no errors**
```bash
cd web && npm run build
```
Expected: `✓ built in X.XXs`

**Step 6: Commit**
```bash
git add web/src/components/NewAnalysisWizard.jsx
git commit -m "feat(wizard): mineral presets auto-configure weights"
```

---

## Task 2: Per-index scores in RankingStage (backend)

**Files:**
- Modify: `geoprospect/ranking/engine.py`
- Modify: `geoprospect/api/worker.py` (pass index paths to RankingStage)
- Test: `tests/unit/test_ranking_index_scores.py`

**Step 1: Write failing test**

Create `tests/unit/test_ranking_index_scores.py`:

```python
"""Tests that RankingStage saves per-index spectral scores to targets.gpkg."""
import numpy as np
import pytest
from pathlib import Path
import rasterio
from rasterio.transform import from_bounds
from rasterio.crs import CRS
import geopandas as gpd

from geoprospect.ranking.engine import sample_index_values


def make_tif(path: Path, data: np.ndarray, transform, crs) -> None:
    """Write a single-band float32 GeoTIFF."""
    with rasterio.open(
        path, "w", driver="GTiff", count=1, dtype="float32",
        width=data.shape[1], height=data.shape[0],
        transform=transform, crs=crs,
    ) as ds:
        ds.write(data, 1)


def test_sample_index_values(tmp_path):
    """sample_index_values returns a dict of {layer_name: [float]} sampled at given points."""
    crs = CRS.from_epsg(32719)
    transform = from_bounds(0, 0, 1000, 1000, 10, 10)

    iron_data = np.full((10, 10), 0.8, dtype=np.float32)
    clay_data = np.full((10, 10), 0.3, dtype=np.float32)
    iron_path = tmp_path / "iron_oxide.tif"
    clay_path = tmp_path / "clay_mineral.tif"
    make_tif(iron_path, iron_data, transform, crs)
    make_tif(clay_path, clay_data, transform, crs)

    points_utm = [(500.0, 500.0)]  # centre of raster
    result = sample_index_values(
        {"iron_oxide": iron_path, "clay_mineral": clay_path},
        points_utm,
        src_crs=crs,
    )

    assert "iron_oxide" in result
    assert "clay_mineral" in result
    assert abs(result["iron_oxide"][0] - 0.8) < 1e-4
    assert abs(result["clay_mineral"][0] - 0.3) < 1e-4


def test_sample_index_values_missing_file(tmp_path):
    """Missing raster files are skipped without error."""
    result = sample_index_values(
        {"iron_oxide": tmp_path / "nonexistent.tif"},
        [(0.0, 0.0)],
        src_crs=CRS.from_epsg(32719),
    )
    assert result == {}
```

**Step 2: Run test to verify it fails**
```bash
python -m pytest tests/unit/test_ranking_index_scores.py -v
```
Expected: `ImportError: cannot import name 'sample_index_values'`

**Step 3: Implement `sample_index_values` in engine.py**

Add after the existing imports in `geoprospect/ranking/engine.py`:

```python
import rasterio
from rasterio.warp import transform as warp_transform


def sample_index_values(
    index_paths: dict[str, Path],
    points_utm: list[tuple[float, float]],
    src_crs,
) -> dict[str, list[float]]:
    """
    Sample each index raster at the given UTM points.
    Returns {layer_name: [value_per_point]}.
    Missing/unreadable files are silently skipped.
    """
    result: dict[str, list[float]] = {}
    for name, path in index_paths.items():
        if not path or not path.exists():
            continue
        try:
            with rasterio.open(str(path)) as src:
                # Reproject points from src_crs to raster CRS if different
                if src.crs != src_crs:
                    xs = [p[0] for p in points_utm]
                    ys = [p[1] for p in points_utm]
                    xs, ys = warp_transform(src_crs, src.crs, xs, ys)
                    pts = list(zip(xs, ys))
                else:
                    pts = points_utm
                vals = [v[0] for v in src.sample(pts)]
                result[name] = [float(v) for v in vals]
        except Exception as e:
            logger.warning(f"Could not sample {name}: {e}")
    return result
```

**Step 4: Use `sample_index_values` in `RankingStage.process()`**

Change `RankingStage.__init__` to accept optional index paths:

```python
def __init__(
    self,
    output_dir: Path,
    prospectivity_path: Path,
    config,
    indices_dir: Path | None = None,
    structural_dir: Path | None = None,
) -> None:
    super().__init__(output_dir)
    self.prospectivity_path = prospectivity_path
    self.config = config
    self.indices_dir = indices_dir
    self.structural_dir = structural_dir
```

In `RankingStage.process()`, after `gdf = rank_targets(...)` and before `gdf.to_file(...)`:

```python
# Sample per-index values at each target centroid
if len(gdf) > 0 and (self.indices_dir or self.structural_dir):
    from rasterio.crs import CRS as _CRS
    index_paths = {}
    if self.indices_dir:
        index_paths["iron_oxide"] = self.indices_dir / "iron_oxide.tif"
        index_paths["clay_mineral"] = self.indices_dir / "clay_mineral.tif"
        index_paths["ndvi"] = self.indices_dir / "ndvi.tif"
    if self.structural_dir:
        index_paths["structural_density"] = self.structural_dir / "structural_density.tif"

    centroids = gdf.geometry.centroid.to_crs("EPSG:4326")  # common WGS84 for reprojection
    points = [(c.x, c.y) for c in centroids]
    scores = sample_index_values(
        index_paths, points,
        src_crs=_CRS.from_epsg(4326),
    )
    for col, vals in scores.items():
        if len(vals) == len(gdf):
            gdf[col] = vals
```

Wait — the centroids are in UTM (same CRS as targets), and index rasters are also in UTM. Simpler approach:

```python
if len(gdf) > 0 and (self.indices_dir or self.structural_dir):
    index_paths = {}
    if self.indices_dir:
        index_paths["iron_oxide"] = self.indices_dir / "iron_oxide.tif"
        index_paths["clay_mineral"] = self.indices_dir / "clay_mineral.tif"
        index_paths["ndvi"] = self.indices_dir / "ndvi.tif"
    if self.structural_dir:
        index_paths["structural_density"] = self.structural_dir / "structural_density.tif"

    centroids = gdf.geometry.centroid
    points_utm = [(c.x, c.y) for c in centroids]
    scores = sample_index_values(index_paths, points_utm, src_crs=gdf.crs)
    for col, vals in scores.items():
        if len(vals) == len(gdf):
            gdf[col] = vals
```

**Step 5: Update worker.py to pass index dirs to RankingStage**

In `geoprospect/api/worker.py`, find the `RankingStage(...)` call and add:

```python
orch.run_stage(RankingStage(
    output_dir=out_dir,
    prospectivity_path=out_dir / "prospectivity.tif",
    config=cfg,
    indices_dir=indices_dir,        # ADD
    structural_dir=structural_dir,  # ADD
))
```

**Step 6: Run tests**
```bash
python -m pytest tests/ -q --tb=short
```
Expected: 130+ passed, coverage ≥ 80%

**Step 7: Commit**
```bash
git add geoprospect/ranking/engine.py geoprospect/api/worker.py tests/unit/test_ranking_index_scores.py
git commit -m "feat(ranking): sample per-index scores at target centroids (#B1)"
```

---

## Task 3: Target filter UI (frontend)

**Files:**
- Modify: `web/src/components/TargetTable.jsx`

The GeoJSON from `/targets` now has `iron_oxide`, `clay_mineral`, `ndvi`, `structural_density` columns (for jobs run after Task 2). For old jobs, these columns are absent — the UI handles this gracefully.

**Step 1: Add `sortBy` state and SORT_OPTIONS to TargetTable**

```jsx
const SORT_OPTIONS = [
  { value: 'score_mean',          label: 'Prospectividad' },
  { value: 'iron_oxide',          label: 'Óxido de Hierro' },
  { value: 'clay_mineral',        label: 'Arcilla' },
  { value: 'ndvi',                label: 'Vegetación (NDVI)' },
  { value: 'structural_density',  label: 'Densidad Estructural' },
]

// Inside TargetTable:
const [sortBy, setSortBy] = useState('score_mean')
```

**Step 2: Sort features by selected column**

After `const features = data?.features || []`:

```jsx
const sorted = [...features].sort((a, b) => {
  const va = a.properties[sortBy] ?? a.properties.score_mean ?? 0
  const vb = b.properties[sortBy] ?? b.properties.score_mean ?? 0
  return vb - va
})
```

Use `sorted` instead of `features` in the map.

**Step 3: Add sort dropdown in the panel header**

```jsx
<div className="p-4 border-b border-gray-800">
  <h3 className="font-semibold text-sm">Objetivos de Exploración</h3>
  <p className="text-xs text-gray-400 mt-1">{features.length} zonas identificadas</p>
  <select
    value={sortBy}
    onChange={e => setSortBy(e.target.value)}
    className="mt-2 w-full bg-gray-800 text-xs rounded px-2 py-1"
  >
    {SORT_OPTIONS.map(o => (
      <option key={o.value} value={o.value}>{o.label}</option>
    ))}
  </select>
</div>
```

**Step 4: Show dominant index badge on each target row**

Add helper to pick dominant index:

```jsx
function dominantIndex(p) {
  const opts = [
    { key: 'iron_oxide',         label: 'Fe', color: 'bg-orange-800 text-orange-300' },
    { key: 'clay_mineral',       label: 'Ar', color: 'bg-yellow-800 text-yellow-300' },
    { key: 'ndvi',               label: 'ND', color: 'bg-green-800 text-green-300' },
    { key: 'structural_density', label: 'Es', color: 'bg-blue-800 text-blue-300' },
  ]
  const available = opts.filter(o => p[o.key] != null)
  if (!available.length) return null
  return available.reduce((a, b) => (p[a.key] > p[b.key] ? a : b))
}
```

In the target row, after the score badge:
```jsx
{(() => { const d = dominantIndex(p); return d ? (
  <span className={`text-xs px-1.5 py-0.5 rounded ${d.color}`} title={d.label}>
    {d.label}
  </span>
) : null })()}
```

**Step 5: Build to verify no errors**
```bash
cd web && npm run build
```

**Step 6: Commit**
```bash
git add web/src/components/TargetTable.jsx
git commit -m "feat(ui): sort targets by spectral index + dominant index badge"
```

---

## Task 4: Full Spanish UI

**Files:** All JSX in `web/src/pages/` and `web/src/components/`

Work through each file. Replace ALL English user-facing strings. Comments and variable names stay in English.

**web/src/pages/Login.jsx**
- "Sign In" / "Login" → "Iniciar sesión"
- "Username" → "Usuario"
- "Password" → "Contraseña"
- "Signing in…" → "Ingresando…"
- "Invalid credentials" → "Credenciales incorrectas"

**web/src/pages/Dashboard.jsx**
- "Dashboard" → "Panel"
- "New Analysis" → "Nuevo Análisis"
- "No jobs yet" → "Sin análisis aún"
- Status labels: "complete" → "completo", "failed" → "fallido", "running" → "en proceso"

**web/src/pages/Results.jsx**
- "← Dashboard" → "← Panel"
- "Compare →" → "Comparar →"
- "Job not found" → "Análisis no encontrado"
- "This job may have been removed. Create a new one." → "Este análisis puede haber sido eliminado."
- "← Back to Dashboard" → "← Volver al Panel"
- "Pipeline failed" → "Pipeline falló"
- "Job cancelled" → "Análisis cancelado"
- "↺ Retry" → "↺ Reintentar"
- "← New Analysis" → "← Nuevo Análisis"
- "Retrying…" → "Reintentando…"
- "▼ Show traceback" / "▲ Hide details" → "▼ Ver detalles" / "▲ Ocultar detalles"

**web/src/pages/Compare.jsx**
- "Compare Jobs" → "Comparar Análisis"
- "Select job" → "Seleccionar análisis"
- "No completed jobs" → "Sin análisis completados"

**web/src/components/NewAnalysisWizard.jsx** (already partially done in Task 1)
- "New Analysis — {title}" → "Nuevo Análisis — {title}"
- Step titles: "AOI", "Datos", "Pesos", "Revisión" (keep AOI, translate others)
- "Project name" → "Nombre del proyecto"
- "MGRS Tile" → "Tile MGRS"
- "Date" → "Fecha"
- "Bounding box" → "Área de interés (bbox)"
- "Launch Analysis" → "Lanzar Análisis"
- "Launching…" → "Lanzando…"
- "Cancel" → "Cancelar"
- "Review" → "Revisión"
- "Back" → "Atrás"
- "Next" → "Siguiente"

**web/src/components/JobCard.jsx**
- Status labels: "complete" → "Completo", "failed" → "Fallido", "queued" → "En Cola", "running" etc.
- "In Queue" → "En Cola"
- "Confirm?" → "¿Confirmar?"
- bbox label → keep as-is (coordinates are universal)

**web/src/components/ProgressStream.jsx**
- "In queue — waiting for current job to finish" → "En cola — esperando trabajo en curso"
- Stage names if shown as text

**web/src/components/LayerPanel.jsx**
- "Opacity" → "Opacidad"
- Layer names: "prospectivity" → "Prospectividad", "ndvi" → "NDVI", "iron_oxide" → "Óxido de Hierro", "clay_mineral" → "Arcilla", "hillshade" → "Relieve", "structural_density" → "Densidad Estructural"

**web/src/components/TargetTable.jsx** (already Spanish from Task 3)
- "Exploration Targets" → "Objetivos de Exploración"
- "zones identified" → "zonas identificadas"
- Download button labels → "⬇ Excel", "⬇ Proyecto QGIS", "⬇ Reporte PDF"

**web/src/components/ErrorBoundary.jsx**
- "Something went wrong" → "Algo salió mal"
- "Try again" → "Reintentar"

**Steps:**

**Step 1:** Edit each file listed above, replacing strings.

**Step 2:** Build to catch any syntax errors:
```bash
cd web && npm run build
```

**Step 3:** Run backend tests (shouldn't be affected):
```bash
python -m pytest tests/ -q
```

**Step 4: Commit**
```bash
git add web/src/
git commit -m "feat(i18n): full Spanish UI — permanent translation of all user-facing strings"
```

---

## Task 5: Push and verify

```bash
git push origin master
```

**Verification checklist:**
- [ ] Wizard shows "Mineral objetivo" dropdown; selecting "Cobre porfídico" sets sliders to 0.45/0.40/0.15
- [ ] Moving a slider after selecting a preset resets dropdown to "Personalizado"
- [ ] Results target table has sort dropdown; sorting by "Óxido de Hierro" reorders list (for jobs run after Task 2)
- [ ] Dominant index badge shows for each target
- [ ] All UI text is in Spanish
- [ ] Backend tests: 130+ passed, coverage ≥ 80%
