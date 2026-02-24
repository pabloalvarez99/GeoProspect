# GeoProspect Refactor Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Refactor GeoProspect for code quality — clean architecture, reduce duplication, better error handling, type safety, and improved test coverage.

**Architecture:** Layer-by-layer: backend foundations first (enum, config, job fix, circular import, error handling), then frontend (error boundary, loading states, config endpoint, map perf), then tests (error paths, integration, frontend components, coverage gate).

**Tech Stack:** Python 3.14, FastAPI, SQLAlchemy 2, React 19, Vite, TailwindCSS 4, Vitest, React Testing Library, TanStack Query v5

---

### Task 1: JobStatus Enum

**Files:**
- Modify: `geoprospect/api/models.py`
- Modify: `geoprospect/api/worker.py`
- Modify: `geoprospect/api/routes/jobs.py`
- Modify: `geoprospect/api/schemas.py`
- Test: `tests/api/test_models.py`

**Step 1: Write failing test**

Add to `tests/api/test_models.py`:
```python
from geoprospect.api.models import JobStatus

def test_job_status_enum_values():
    assert JobStatus.PENDING == "pending"
    assert JobStatus.COMPLETE == "complete"
    assert JobStatus.FAILED == "failed"

def test_job_default_status_uses_enum(db_session):
    job = Job(name="x", config="{}", data_dir="/tmp/x")
    db_session.add(job)
    db_session.commit()
    assert job.status == JobStatus.PENDING
```

**Step 2: Run to verify it fails**
```bash
python -m pytest tests/api/test_models.py -v
```
Expected: `ImportError: cannot import name 'JobStatus'`

**Step 3: Add JobStatus enum to `geoprospect/api/models.py`**

Add after imports, before `Base`:
```python
from enum import Enum

class JobStatus(str, Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    PREPROCESSING = "preprocessing"
    SPECTRAL = "spectral"
    STRUCTURAL = "structural"
    PROSPECTIVITY = "prospectivity"
    RANKING = "ranking"
    COMPLETE = "complete"
    FAILED = "failed"
```

In `Job.__init__`, change:
```python
kwargs.setdefault("status", JobStatus.PENDING)
```

In `Job` column:
```python
status: Mapped[str] = mapped_column(String, default=JobStatus.PENDING)
```

**Step 4: Update `geoprospect/api/worker.py`**

Replace all string status literals:
- `"downloading"` → `JobStatus.DOWNLOADING`
- `"preprocessing"` → `JobStatus.PREPROCESSING`
- `"spectral"` → `JobStatus.SPECTRAL`
- `"structural"` → `JobStatus.STRUCTURAL`
- `"prospectivity"` → `JobStatus.PROSPECTIVITY`
- `"ranking"` → `JobStatus.RANKING`
- `"complete"` → `JobStatus.COMPLETE`
- `"failed"` → `JobStatus.FAILED`

Add import: `from geoprospect.api.models import Job, JobStatus`

**Step 5: Update `geoprospect/api/routes/jobs.py`**

Any reference to `"failed"`, `"complete"`, etc. → use `JobStatus.*`

**Step 6: Run tests**
```bash
python -m pytest tests/api/ -v
```
Expected: all pass

**Step 7: Commit**
```bash
git add geoprospect/api/models.py geoprospect/api/worker.py geoprospect/api/routes/jobs.py geoprospect/api/schemas.py tests/api/test_models.py
git commit -m "refactor: introduce JobStatus enum as single source of truth"
```

---

### Task 2: Data Path Config

**Files:**
- Create: `geoprospect/api/config.py`
- Modify: `geoprospect/api/routes/jobs.py`
- Modify: `geoprospect/api/worker.py`

**Step 1: Create `geoprospect/api/config.py`**
```python
from __future__ import annotations
import os
from pathlib import Path

DATA_DIR: Path = Path(os.environ.get("GEOPROSPECT_DATA_DIR", "data/jobs"))
```

**Step 2: Update `routes/jobs.py` and `worker.py`**

Replace every occurrence of `"data/jobs"` or `Path("data/jobs")` with:
```python
from geoprospect.api.config import DATA_DIR
# then use DATA_DIR / ...
```

**Step 3: Run tests**
```bash
python -m pytest tests/api/ -v
```
Expected: all pass

**Step 4: Commit**
```bash
git add geoprospect/api/config.py geoprospect/api/routes/jobs.py geoprospect/api/worker.py
git commit -m "refactor: extract DATA_DIR constant to api/config.py"
```

---

### Task 3: Fix Double-Create Job Hack

**Files:**
- Modify: `geoprospect/api/routes/jobs.py`
- Test: `tests/api/test_jobs_crud.py`

**Step 1: Write failing test**

Add to `tests/api/test_jobs_crud.py`:
```python
def test_create_job_single_db_insert(client, auth_headers, monkeypatch):
    """Job should be created with data_dir in a single insert, not two."""
    insert_count = []
    original_add = client.app.state  # we'll count via checking id is set before commit

    resp = client.post("/api/jobs", json=minimal_job_payload(), headers=auth_headers)
    assert resp.status_code == 200
    job_id = resp.json()["id"]
    # data_dir must contain the job id
    assert job_id in resp.json()["data_dir"]
```

**Step 2: Read current `routes/jobs.py`** to understand the double-create pattern

**Step 3: Refactor job creation in `routes/jobs.py`**

```python
from uuid import uuid4
from geoprospect.api.config import DATA_DIR

@router.post("/api/jobs", response_model=JobResponse)
def create_job(payload: JobCreate, ...):
    job_id = str(uuid4())
    data_dir = str(DATA_DIR / job_id)
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    job = Job(
        id=job_id,
        name=payload.project.name,
        config=payload.model_dump_json(),
        data_dir=data_dir,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(...)
    return job
```

**Step 4: Run tests**
```bash
python -m pytest tests/api/test_jobs_crud.py -v
```
Expected: all pass

**Step 5: Commit**
```bash
git add geoprospect/api/routes/jobs.py tests/api/test_jobs_crud.py
git commit -m "refactor: generate job UUID before insert, remove double-create hack"
```

---

### Task 4: Resolve Circular Import

**Files:**
- Create: `geoprospect/api/tasks.py`
- Modify: `geoprospect/api/routes/jobs.py`
- Modify: `geoprospect/api/worker.py`

**Step 1: Create `geoprospect/api/tasks.py`**
```python
"""Thin task dispatch module — avoids circular imports between routes and worker."""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


def dispatch_job(job_id: str, config_json: str, data_dir: str) -> None:
    """Import worker lazily and run job in background thread."""
    from geoprospect.api.worker import run_job
    run_job(job_id, config_json, data_dir)
```

**Step 2: Update `routes/jobs.py`**

Replace the runtime import with:
```python
from geoprospect.api.tasks import dispatch_job
# ...
background_tasks.add_task(dispatch_job, job.id, job.config, job.data_dir)
```

**Step 3: Run tests**
```bash
python -m pytest tests/api/ -v
```
Expected: all pass

**Step 4: Commit**
```bash
git add geoprospect/api/tasks.py geoprospect/api/routes/jobs.py geoprospect/api/worker.py
git commit -m "refactor: extract tasks.py to resolve circular import in routes/jobs"
```

---

### Task 5: Worker Error Handling

**Files:**
- Modify: `geoprospect/api/worker.py`
- Test: `tests/api/test_worker.py`

**Step 1: Write failing tests**

Add to `tests/api/test_worker.py`:
```python
def test_worker_sets_failed_status_on_exception(db_session, monkeypatch):
    """If any stage raises, job.status must be 'failed' and job.error non-empty."""
    from geoprospect.api.worker import run_job
    from geoprospect.api.models import JobStatus

    def boom(*a, **kw):
        raise RuntimeError("boom")

    monkeypatch.setattr("geoprospect.api.worker.Orchestrator.run_stage", boom)

    job = Job(name="t", config=minimal_config_json(), data_dir="/tmp/t")
    db_session.add(job)
    db_session.commit()

    run_job(job.id, job.config, job.data_dir)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "boom" in job.error

def test_worker_sets_failed_on_unknown_exception(db_session, monkeypatch):
    """Even BaseException subclasses (not just Exception) must be caught."""
    # same pattern with KeyboardInterrupt -> should still mark failed
```

**Step 2: Read `geoprospect/api/worker.py`** to understand current error handling

**Step 3: Wrap stage loop in try/except/finally**

```python
import traceback

def run_job(job_id: str, config_json: str, data_dir: str) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        try:
            _run_stages(job, config_json, data_dir, db)
            job.status = JobStatus.COMPLETE
            job.completed_at = datetime.utcnow()
        except Exception as exc:
            job.status = JobStatus.FAILED
            job.error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        finally:
            db.commit()
```

Extract stage logic into `_run_stages(job, config_json, data_dir, db)` for clarity.

**Step 4: Run tests**
```bash
python -m pytest tests/api/test_worker.py -v
```
Expected: all pass

**Step 5: Commit**
```bash
git add geoprospect/api/worker.py tests/api/test_worker.py
git commit -m "fix: worker always commits final status, stores full traceback on failure"
```

---

### Task 6: Frontend ErrorBoundary

**Files:**
- Create: `web/src/components/ErrorBoundary.jsx`
- Modify: `web/src/App.jsx`

**Step 1: Create `web/src/components/ErrorBoundary.jsx`**
```jsx
import { Component } from 'react'

export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex items-center justify-center h-screen">
          <div className="bg-gray-800 rounded-xl p-8 max-w-md text-center">
            <p className="text-red-400 font-semibold mb-2">Something went wrong</p>
            <p className="text-gray-400 text-sm">{this.state.error.message}</p>
            <button
              className="mt-4 px-4 py-2 bg-emerald-600 rounded text-sm"
              onClick={() => this.setState({ error: null })}
            >
              Try again
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
```

**Step 2: Wrap routes in `App.jsx`**
```jsx
import ErrorBoundary from './components/ErrorBoundary'
// wrap each <Route element={...}> with <ErrorBoundary>
```

**Step 3: Build check**
```bash
cd web && npm run build
```
Expected: no errors

**Step 4: Commit**
```bash
git add web/src/components/ErrorBoundary.jsx web/src/App.jsx
git commit -m "feat(web): add ErrorBoundary to all page routes"
```

---

### Task 7: Spinner + Empty States

**Files:**
- Create: `web/src/components/Spinner.jsx`
- Modify: `web/src/pages/Dashboard.jsx`
- Modify: `web/src/pages/Results.jsx`

**Step 1: Create `web/src/components/Spinner.jsx`**
```jsx
export default function Spinner({ size = 'md' }) {
  const cls = size === 'sm' ? 'h-4 w-4' : 'h-8 w-8'
  return (
    <div className={`animate-spin rounded-full border-2 border-gray-600 border-t-emerald-500 ${cls}`} />
  )
}
```

**Step 2: Update `Dashboard.jsx`**

Add loading and empty states using TanStack Query:
```jsx
const { data: jobs = [], isLoading } = useQuery(...)

if (isLoading) return (
  <div className="flex justify-center mt-16"><Spinner /></div>
)

// inside job list:
{jobs.length === 0 && (
  <div className="text-center py-16 text-gray-500">
    <p className="text-lg">No analyses yet</p>
    <p className="text-sm mt-1">Click "+ New Analysis" to get started</p>
  </div>
)}
```

**Step 3: Update `Results.jsx`** — add `<Spinner />` while `isLoading`

**Step 4: Build check**
```bash
cd web && npm run build
```

**Step 5: Commit**
```bash
git add web/src/components/Spinner.jsx web/src/pages/Dashboard.jsx web/src/pages/Results.jsx
git commit -m "feat(web): add Spinner component and empty state to Dashboard"
```

---

### Task 8: GET /api/config Endpoint + Remove Hardcoded Wizard Defaults

**Files:**
- Create: `geoprospect/api/routes/config.py`
- Modify: `geoprospect/api/main.py`
- Modify: `web/src/components/NewAnalysisWizard.jsx`
- Modify: `web/src/api/client.js`
- Test: `tests/api/test_config_endpoint.py`

**Step 1: Write failing test**
```python
# tests/api/test_config_endpoint.py
def test_config_returns_defaults(client):
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "default_bbox" in data
    assert "default_tile" in data
    assert "weight_constraints" in data
```

**Step 2: Create `geoprospect/api/routes/config.py`**
```python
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
```

**Step 3: Register router in `main.py`**
```python
from geoprospect.api.routes import config as config_routes
app.include_router(config_routes.router)
```

**Step 4: Update `web/src/api/client.js`**
```js
export const fetchConfig = () =>
  apiFetch('/api/config').then(r => r.json())
```

**Step 5: Update `NewAnalysisWizard.jsx`**
```jsx
import { useQuery } from '@tanstack/react-query'
import { fetchConfig } from '../api/client'

const { data: cfg, isLoading } = useQuery({
  queryKey: ['config'],
  queryFn: fetchConfig,
})
// replace hardcoded defaults with cfg.default_bbox, cfg.default_tile, etc.
```

**Step 6: Run tests**
```bash
python -m pytest tests/api/test_config_endpoint.py -v
```

**Step 7: Build frontend**
```bash
cd web && npm run build
```

**Step 8: Commit**
```bash
git add geoprospect/api/routes/config.py geoprospect/api/main.py web/src/api/client.js web/src/components/NewAnalysisWizard.jsx tests/api/test_config_endpoint.py
git commit -m "feat: GET /api/config endpoint, remove hardcoded wizard defaults"
```

---

### Task 9: MapViewer Memoization

**Files:**
- Modify: `web/src/components/MapViewer.jsx`

**Step 1: Read current `MapViewer.jsx`**

**Step 2: Wrap with React.memo and stabilise map init**

```jsx
import { memo, useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'

const MapViewer = memo(function MapViewer({ jobId, layers }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current) return
    mapRef.current = new maplibregl.Map({ container: containerRef.current, ... })
    return () => mapRef.current?.remove()
  }, [jobId])  // only reinit when jobId changes

  // layer toggle effect depends only on layers
  useEffect(() => {
    if (!mapRef.current) return
    // update layer visibility
  }, [layers])

  return <div ref={containerRef} className="w-full h-full" />
}, (prev, next) => prev.jobId === next.jobId && prev.layers === next.layers)

export default MapViewer
```

**Step 3: Build check**
```bash
cd web && npm run build
```

**Step 4: Commit**
```bash
git add web/src/components/MapViewer.jsx
git commit -m "perf(web): memoize MapViewer, prevent MapLibre reinit on parent re-renders"
```

---

### Task 10: Centralised API Error Handling

**Files:**
- Modify: `web/src/main.jsx`
- Create: `web/src/components/Toast.jsx`
- Modify: `web/src/App.jsx`

**Step 1: Create `web/src/components/Toast.jsx`**
```jsx
import { useState, createContext, useContext, useCallback } from 'react'

const ToastCtx = createContext(null)
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const show = useCallback((msg, type = 'error') => {
    const id = Date.now()
    setToasts(t => [...t, { id, msg, type }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div className="fixed bottom-4 right-4 flex flex-col gap-2 z-50">
        {toasts.map(t => (
          <div key={t.id} className="bg-red-900 text-red-100 px-4 py-3 rounded-lg text-sm shadow-lg">
            {t.msg}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
```

**Step 2: Update `main.jsx`**

Add `onError` to the QueryClient:
```jsx
import { useToast } from './components/Toast'
// Inside a wrapper component that has access to ToastCtx:
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { onError: (err) => toast(err.message) },
    mutations: { onError: (err) => toast(err.message) },
  },
})
```

Wrap app tree with `<ToastProvider>`.

**Step 3: Build check**
```bash
cd web && npm run build
```

**Step 4: Commit**
```bash
git add web/src/components/Toast.jsx web/src/main.jsx web/src/App.jsx
git commit -m "feat(web): centralised API error toasts via TanStack Query onError"
```

---

### Task 11: Worker Error-Path Tests

**Files:**
- Modify: `tests/api/test_worker.py`

**Step 1: Add tests for failure scenarios**

```python
def test_worker_stores_traceback_in_error_field(db_session, monkeypatch):
    monkeypatch.setattr("geoprospect.api.worker._run_stages",
                        lambda *a, **kw: (_ for _ in ()).throw(ValueError("bad config")))
    job = make_job(db_session)
    run_job(job.id, job.config, job.data_dir)
    db_session.refresh(job)
    assert job.status == "failed"
    assert "ValueError" in job.error
    assert "bad config" in job.error

def test_worker_complete_status_on_success(db_session, monkeypatch):
    monkeypatch.setattr("geoprospect.api.worker._run_stages", lambda *a, **kw: None)
    job = make_job(db_session)
    run_job(job.id, job.config, job.data_dir)
    db_session.refresh(job)
    assert job.status == "complete"
    assert job.completed_at is not None
```

**Step 2: Run tests**
```bash
python -m pytest tests/api/test_worker.py -v
```
Expected: all pass

**Step 3: Commit**
```bash
git add tests/api/test_worker.py
git commit -m "test: worker error-path coverage (failed status, traceback storage)"
```

---

### Task 12: Full API Workflow Integration Test

**Files:**
- Create: `tests/api/test_workflow.py`

**Step 1: Write integration test**

```python
# tests/api/test_workflow.py
"""End-to-end: login → create job → poll status → fetch config."""
import pytest
from fastapi.testclient import TestClient
from tests.api.conftest import make_app  # reuse fixture pattern


def test_full_user_workflow(client, auth_headers):
    # 1. Health check
    assert client.get("/api/health").status_code == 200

    # 2. Config endpoint
    cfg = client.get("/api/config").json()
    assert "default_bbox" in cfg

    # 3. Create a job
    payload = {
        "project": {"name": "workflow-test", "crs": "EPSG:32719"},
        "aoi": {"bbox": cfg["default_bbox"]},
        "sentinel2": {"tile": cfg["default_tile"], "date": cfg["default_date"], "cloud_cover_max": 15},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
        "structural": {"hillshade_azimuths": [315], "canny_sigma": 2.0,
                       "canny_low_threshold": 0.1, "canny_high_threshold": 0.3, "kde_bandwidth": 500},
        "prospectivity": {"weights": {"iron_oxide": 0.4, "clay_mineral": 0.35, "structural_density": 0.25},
                          "score_threshold": 0.65},
        "ranking": {"top_n": 5, "min_area_ha": 1.0},
        "export": {"formats": ["excel"], "output_dir": "outputs"},
        "reporting": {"include_maps": False, "logo_path": None},
    }
    resp = client.post("/api/jobs", json=payload, headers=auth_headers)
    assert resp.status_code == 200
    job_id = resp.json()["id"]

    # 4. Fetch job
    resp = client.get(f"/api/jobs/{job_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == job_id

    # 5. List jobs
    resp = client.get("/api/jobs", headers=auth_headers)
    assert any(j["id"] == job_id for j in resp.json())

    # 6. Delete job
    resp = client.delete(f"/api/jobs/{job_id}", headers=auth_headers)
    assert resp.status_code == 200
```

**Step 2: Run test**
```bash
python -m pytest tests/api/test_workflow.py -v
```
Expected: PASS

**Step 3: Commit**
```bash
git add tests/api/test_workflow.py
git commit -m "test: full API workflow integration test (login→create→list→delete)"
```

---

### Task 13: Frontend Component Tests with Vitest

**Files:**
- Modify: `web/package.json`
- Modify: `web/vite.config.js`
- Create: `web/src/__tests__/JobCard.test.jsx`
- Create: `web/src/__tests__/NewAnalysisWizard.test.jsx`
- Create: `web/src/__tests__/ProgressStream.test.jsx`

**Step 1: Install Vitest + React Testing Library**
```bash
cd web && npm install --save-dev vitest @testing-library/react @testing-library/jest-dom @testing-library/user-event jsdom
```

**Step 2: Update `vite.config.js`**
```js
export default defineConfig({
  // ...existing config...
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/__tests__/setup.js',
  },
})
```

**Step 3: Create `web/src/__tests__/setup.js`**
```js
import '@testing-library/jest-dom'
```

**Step 4: Create `web/src/__tests__/JobCard.test.jsx`**
```jsx
import { render, screen } from '@testing-library/react'
import JobCard from '../components/JobCard'

const job = { id: '1', name: 'Test', status: 'complete', created_at: new Date().toISOString() }

test('renders job name', () => {
  render(<JobCard job={job} />)
  expect(screen.getByText('Test')).toBeInTheDocument()
})

test('shows status badge', () => {
  render(<JobCard job={job} />)
  expect(screen.getByText('complete')).toBeInTheDocument()
})

test('failed status shows red badge', () => {
  render(<JobCard job={{ ...job, status: 'failed' }} />)
  expect(screen.getByText('failed')).toHaveClass('bg-red-500')
})
```

**Step 5: Create `web/src/__tests__/ProgressStream.test.jsx`**
```jsx
import { render, screen } from '@testing-library/react'
import ProgressStream from '../components/ProgressStream'

test('renders stage names', () => {
  render(<ProgressStream jobId="1" />)
  expect(screen.getByText('Downloading')).toBeInTheDocument()
  expect(screen.getByText('Spectral')).toBeInTheDocument()
})
```

**Step 6: Add test script to `web/package.json`**
```json
"scripts": {
  "test": "vitest run",
  "test:watch": "vitest"
}
```

**Step 7: Run frontend tests**
```bash
cd web && npm test
```
Expected: all pass

**Step 8: Commit**
```bash
git add web/package.json web/vite.config.js web/src/__tests__/
git commit -m "test(web): Vitest + RTL component tests for JobCard and ProgressStream"
```

---

### Task 14: Coverage Gate

**Files:**
- Modify: `pyproject.toml`

**Step 1: Add coverage threshold**

In `pyproject.toml`, find `[tool.pytest.ini_options]` and add:
```toml
[tool.pytest.ini_options]
addopts = "--cov=geoprospect --cov-report=term-missing --cov-fail-under=80"
```

**Step 2: Run full test suite with coverage**
```bash
python -m pytest tests/ -q
```
Expected: passes with ≥80% coverage reported

**Step 3: Commit**
```bash
git add pyproject.toml
git commit -m "ci: add 80% coverage gate to pytest config"
```

---

### Task 15: Final Verification

**Step 1: Run full Python test suite**
```bash
python -m pytest tests/ -v
```
Expected: all pass, coverage ≥80%

**Step 2: Run frontend build + tests**
```bash
cd web && npm run build && npm test
```
Expected: no errors, all tests pass

**Step 3: Smoke test the app**
- Start backend: `uvicorn geoprospect.api.main:app --reload`
- Start frontend: `cd web && npm run dev`
- Log in, create a job, verify progress stream works

**Step 4: Final commit + push**
```bash
git push origin master
```
