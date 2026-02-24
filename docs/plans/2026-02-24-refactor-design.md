# GeoProspect Refactor Design

**Date:** 2026-02-24
**Approach:** Layer-by-layer (backend → frontend → tests)
**Scope:** Code quality — architecture, error handling, duplication, type safety

---

## 1. Backend Python

### 1.1 JobStatus Enum
Replace string literals `"pending"`, `"downloading"`, `"preprocessing"`, `"spectral"`, `"structural"`, `"prospectivity"`, `"ranking"`, `"complete"`, `"failed"` with a `JobStatus(str, Enum)` defined in `models.py`.

- All references in `worker.py`, `routes/jobs.py`, `schemas.py` updated to use the enum
- Frontend receives the same string values (no API breaking change — `str, Enum` serialises to string)

### 1.2 Data Path Constant
Extract `"data/jobs"` to `DATA_DIR: Path` in a new `geoprospect/api/config.py`, readable from env var `GEOPROSPECT_DATA_DIR`. Both `routes/jobs.py` and `worker.py` import from there.

### 1.3 Fix Double-Create Job Hack
Currently a job is inserted, then immediately updated to set `data_dir` because the ID isn't known until after insert. Fix: generate UUID explicitly before insert so `data_dir` is set in a single `db.add()`.

### 1.4 Resolve Circular Import
`worker` is imported inside the route handler (`from geoprospect.api import worker`) to avoid a circular import. Fix: extract `run_job` signature into `geoprospect/api/tasks.py`. Both `routes/jobs.py` and `worker.py` import from `tasks.py` — no cycle.

### 1.5 Worker Error Handling
Wrap the stage loop in `try/except/finally` that always sets `job.status` and commits, even for unhandled exceptions. Store full traceback in `job.error` so the UI displays a useful message.

---

## 2. Frontend React

### 2.1 ErrorBoundary
Single `ErrorBoundary` component wrapping each route in `App.jsx`. Catches render errors and API failures; shows a user-friendly message instead of blank screen.

### 2.2 MapViewer Memoization
Wrap `MapViewer` with `React.memo`. Move MapLibre GL initialisation into `useEffect` with a stable `ref`. Map instance only re-creates when `jobId` changes, not on every parent render.

### 2.3 Config Endpoint + Remove Hardcoded Defaults
Add `GET /api/config` returning default bbox, available tile IDs, date range, weight constraints. `NewAnalysisWizard` fetches on mount; defaults come from backend — one source of truth.

### 2.4 Spinner + Empty States
`<Spinner />` shown during TanStack Query `isLoading`. Empty state card on Dashboard when job list is empty. Results page shows skeleton loaders while layers load.

### 2.5 Centralised API Error Handling
Add `onError` to the TanStack Query client config — shows a toast notification for all failed requests. Remove scattered `catch` blocks in individual components.

---

## 3. Tests

### 3.1 Full API Workflow Integration Test
`tests/api/test_workflow.py` — login → create job → poll status → fetch layers. Uses `httpx.AsyncClient` + in-memory SQLite. Catches wiring bugs unit tests miss.

### 3.2 Worker Error-Path Tests
Tests for: stage raises mid-run, download fails, invalid config. Assert `job.status == "failed"` and `job.error` is non-empty.

### 3.3 Frontend Component Tests (Vitest + RTL)
`web/src/__tests__/` — cover `JobCard`, `NewAnalysisWizard` (validation), `ProgressStream` (SSE events). Runs with `npm test` via Vitest.

### 3.4 Coverage Gate
Add `--cov-fail-under=80` to `pyproject.toml` pytest config. CI fails if Python coverage drops below 80%.

---

## Implementation Order

1. Backend: `config.py` + `JobStatus` enum (foundation for everything else)
2. Backend: fix double-create + circular import + worker error handling
3. Frontend: `ErrorBoundary` + `Spinner` + empty states (low risk, high UX value)
4. Frontend: `GET /api/config` + remove hardcoded wizard defaults
5. Frontend: `MapViewer` memoization
6. Tests: worker error-path tests + coverage gate
7. Tests: full workflow integration test
8. Tests: Vitest frontend component tests
