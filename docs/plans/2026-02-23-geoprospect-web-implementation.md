# GeoProspect Web Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a FastAPI backend + React frontend that lets geologists run the existing pipeline and view results on an interactive map — without touching any existing Python modules.

**Architecture:** FastAPI wraps the existing pipeline stages as REST + SSE. React (MapLibre GL JS) renders results. `rio_tiler` serves GeoTIFFs as XYZ tiles. SQLite tracks job state. Docker Compose ships the whole thing.

**Tech Stack:** Python — FastAPI, SQLAlchemy 2, python-jose, passlib, sse-starlette, rio-tiler. Frontend — React + Vite, MapLibre GL JS, TanStack Query v5, Tailwind CSS, react-router-dom v6.

**Python 3.14 note:** All packages must have pre-built wheels. Avoid anything that requires C compilation without a wheel.

**Key constraint:** Do NOT modify any file in `geoprospect/core/`, `geoprospect/spectral_indices/`, `geoprospect/structural_analysis/`, `geoprospect/prospectivity/`, `geoprospect/ranking/`, `geoprospect/export/`, `geoprospect/ingestion/`, `geoprospect/preprocessing/`, `geoprospect/reporting/`.

---

### Task 1: Backend dependencies + FastAPI skeleton

**Files:**
- Modify: `pyproject.toml`
- Create: `geoprospect/api/__init__.py`
- Create: `geoprospect/api/main.py`
- Create: `tests/api/__init__.py`
- Create: `tests/api/test_health.py`

**Step 1: Add web dependencies to pyproject.toml**

Add this section after `[project.optional-dependencies]`:

```toml
[project.optional-dependencies]
dev = ["pytest>=7.4", "pytest-cov>=4.1", "httpx>=0.27"]
web = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.27",
    "sqlalchemy>=2.0",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "python-multipart>=0.0.9",
    "sse-starlette>=1.6",
    "rio-tiler>=6.0",
    "aiofiles>=23.2",
]
```

Also add `httpx` to dev (needed for FastAPI TestClient).

**Step 2: Install**

Run: `pip install -e ".[dev,web]" --only-binary=:all: -q`
Expected: Installs without errors.

**Step 3: Write failing test**

```python
# tests/api/test_health.py
from fastapi.testclient import TestClient
from geoprospect.api.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
```

**Step 4: Run to verify failure**

Run: `pytest tests/api/test_health.py -v`
Expected: ImportError (no api.main yet)

**Step 5: Create skeleton**

```python
# geoprospect/api/__init__.py
# empty

# geoprospect/api/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="GeoProspect API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tightened in production via env var
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}
```

**Step 6: Run test**

Run: `pytest tests/api/test_health.py -v`
Expected: PASS

**Step 7: Commit**

```bash
git add geoprospect/api/ tests/api/ pyproject.toml
git commit -m "feat(api): fastapi skeleton with health endpoint"
```

---

### Task 2: Database models

**Files:**
- Create: `geoprospect/api/database.py`
- Create: `geoprospect/api/models.py`
- Create: `tests/api/test_models.py`

**Step 1: Write failing test**

```python
# tests/api/test_models.py
from geoprospect.api.database import engine, Base
from geoprospect.api.models import Job, User
from sqlalchemy.orm import Session


def test_tables_created(tmp_path, monkeypatch):
    # Use a temp DB for isolation
    import geoprospect.api.database as db_module
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    test_engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(test_engine)
    Session_ = sessionmaker(bind=test_engine)
    with Session_() as s:
        user = User(username="geo1", hashed_password="x")
        s.add(user)
        s.commit()
        assert s.query(User).count() == 1


def test_job_defaults():
    job = Job(
        name="test run",
        config='{"project": {}}',
        data_dir="/tmp/jobs/abc",
    )
    assert job.status == "pending"
    assert job.error is None
```

**Step 2: Run to verify failure**

Run: `pytest tests/api/test_models.py -v`
Expected: ImportError

**Step 3: Implement database.py**

```python
# geoprospect/api/database.py
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./geoprospect.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass
```

**Step 4: Implement models.py**

```python
# geoprospect/api/models.py
from __future__ import annotations
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from geoprospect.api.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, default="pending")
    # pending|downloading|preprocessing|spectral|structural|prospectivity|ranking|complete|failed
    config: Mapped[str] = mapped_column(Text, nullable=False)   # JSON
    error: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    data_dir: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
```

**Step 5: Wire DB init into main.py**

Add to `geoprospect/api/main.py` (after imports):

```python
from geoprospect.api.database import engine, Base
import geoprospect.api.models  # noqa: F401 — registers models

@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)
```

**Step 6: Run tests**

Run: `pytest tests/api/test_models.py -v`
Expected: PASS

**Step 7: Commit**

```bash
git add geoprospect/api/database.py geoprospect/api/models.py geoprospect/api/main.py tests/api/test_models.py
git commit -m "feat(api): sqlalchemy models for User and Job"
```

---

### Task 3: Authentication (JWT)

**Files:**
- Create: `geoprospect/api/auth.py`
- Create: `geoprospect/api/deps.py`
- Create: `geoprospect/api/routes/__init__.py`
- Create: `geoprospect/api/routes/auth.py`
- Create: `tests/api/test_auth.py`

**Step 1: Write failing test**

```python
# tests/api/test_auth.py
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps_module

# Test DB setup
TEST_DB = "sqlite:///./test_auth.db"
test_engine = create_engine(TEST_DB, connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def setup_module():
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        user = User(username="geo1", hashed_password=auth_module.hash_password("secret"))
        s.add(user)
        s.commit()
    # Override DB dependency
    app.dependency_overrides[deps_module.get_db] = lambda: TestSession()


def teardown_module():
    import os
    if os.path.exists("test_auth.db"):
        os.remove("test_auth.db")


client = TestClient(app)


def test_login_success():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "wrong"})
    assert r.status_code == 401


def test_me_requires_token():
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_me_with_token():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    token = r.json()["access_token"]
    r2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200
    assert r2.json()["username"] == "geo1"
```

**Step 2: Run to verify failure**

Run: `pytest tests/api/test_auth.py -v`
Expected: ImportError

**Step 3: Implement auth.py**

```python
# geoprospect/api/auth.py
import os
from datetime import datetime, timedelta

from jose import JWTError, jwt
from passlib.context import CryptContext

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str) -> str:
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    return jwt.encode({"sub": subject, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> str:
    """Returns username or raises JWTError."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    return payload["sub"]
```

**Step 4: Implement deps.py**

```python
# geoprospect/api/deps.py
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from geoprospect.api.database import SessionLocal
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        username = auth_module.decode_token(token)
    except JWTError:
        raise credentials_exc
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exc
    return user
```

**Step 5: Implement routes/auth.py**

```python
# geoprospect/api/routes/__init__.py
# empty

# geoprospect/api/routes/auth.py
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from geoprospect.api import auth as auth_module
from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not auth_module.verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect credentials")
    token = auth_module.create_access_token(subject=user.username)
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {"id": current_user.id, "username": current_user.username}
```

**Step 6: Register router in main.py**

Add to `geoprospect/api/main.py`:

```python
from geoprospect.api.routes import auth as auth_routes
app.include_router(auth_routes.router)
```

**Step 7: Run tests**

Run: `pytest tests/api/test_auth.py -v`
Expected: 4 PASS

**Step 8: Commit**

```bash
git add geoprospect/api/auth.py geoprospect/api/deps.py geoprospect/api/routes/ tests/api/test_auth.py
git commit -m "feat(api): jwt authentication with login and /me endpoints"
```

---

### Task 4: Job CRUD endpoints

**Files:**
- Create: `geoprospect/api/routes/jobs.py`
- Create: `geoprospect/api/schemas.py`
- Create: `tests/api/test_jobs_crud.py`

**Step 1: Write failing test**

```python
# tests/api/test_jobs_crud.py
import json
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_jobs.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)

VALID_CONFIG = {
    "name": "Test Run",
    "tile": "19JCH",
    "date": "2023-10-15",
    "bbox": [-71.0, -31.0, -70.0, -30.0],
    "ndvi_threshold": 0.3,
    "weight_iron": 0.4,
    "weight_clay": 0.35,
    "weight_density": 0.25,
    "score_threshold": 0.65,
    "top_n": 10,
    "min_area_ha": 1.0,
}


def setup_module():
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = lambda: TestSession()


def teardown_module():
    import os
    if os.path.exists("test_jobs.db"):
        os.remove("test_jobs.db")


def get_token():
    client = TestClient(app)
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    return r.json()["access_token"]


def test_create_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending"
    assert "id" in data


def test_list_jobs():
    client = TestClient(app)
    token = get_token()
    r = client.get("/api/jobs", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_get_job():
    client = TestClient(app)
    token = get_token()
    r = client.post("/api/jobs", json=VALID_CONFIG, headers={"Authorization": f"Bearer {token}"})
    job_id = r.json()["id"]
    r2 = client.get(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200
    assert r2.json()["id"] == job_id


def test_create_job_requires_auth():
    client = TestClient(app)
    r = client.post("/api/jobs", json=VALID_CONFIG)
    assert r.status_code == 401
```

**Step 2: Run to verify failure**

Run: `pytest tests/api/test_jobs_crud.py -v`
Expected: ImportError

**Step 3: Implement schemas.py**

```python
# geoprospect/api/schemas.py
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
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}
```

**Step 4: Implement routes/jobs.py**

```python
# geoprospect/api/routes/jobs.py
import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import Job, User
from geoprospect.api.schemas import JobCreate, JobResponse

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

DATA_BASE = Path("data/jobs")


def _build_config_dict(req: JobCreate) -> dict:
    """Convert wizard request to AppConfig-compatible dict."""
    return {
        "project": {"name": req.name, "crs": "EPSG:32719"},
        "aoi": {"bbox": req.bbox},
        "sentinel2": {"tile": req.tile, "date": req.date, "cloud_cover_max": 15},
        "dem": {"source": "srtm"},
        "spectral_indices": {"ndvi_vegetation_threshold": req.ndvi_threshold},
        "structural": {
            "hillshade_azimuths": [315, 45, 135, 225],
            "canny_sigma": 2.0,
            "canny_low_threshold": 0.1,
            "canny_high_threshold": 0.3,
            "kde_bandwidth": 500.0,
        },
        "prospectivity": {
            "weights": {
                "iron_oxide": req.weight_iron,
                "clay_mineral": req.weight_clay,
                "structural_density": req.weight_density,
            },
            "score_threshold": req.score_threshold,
        },
        "ranking": {"top_n": req.top_n, "min_area_ha": req.min_area_ha},
        "export": {"formats": ["qgis", "datamine", "excel"], "output_dir": "outputs"},
        "reporting": {"include_maps": True, "logo_path": None},
    }


@router.post("", status_code=status.HTTP_201_CREATED, response_model=JobResponse)
def create_job(
    req: JobCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from geoprospect.api.worker import run_job  # avoid circular import
    config_dict = _build_config_dict(req)
    job = Job(
        name=req.name,
        config=json.dumps(config_dict),
        data_dir=str(DATA_BASE / "placeholder"),  # updated in worker
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    # Set real data_dir now we have the ID
    job.data_dir = str(DATA_BASE / job.id)
    db.commit()
    background_tasks.add_task(run_job, job.id, config_dict)
    return job


@router.get("", response_model=list[JobResponse])
def list_jobs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Job).order_by(Job.created_at.desc()).all()


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()
```

**Step 5: Register router in main.py**

Add to `geoprospect/api/main.py`:

```python
from geoprospect.api.routes import jobs as jobs_routes
app.include_router(jobs_routes.router)
```

**Step 6: Create stub worker (so import doesn't fail)**

```python
# geoprospect/api/worker.py
def run_job(job_id: str, config_dict: dict) -> None:
    """Stub — implemented in Task 5."""
    pass
```

**Step 7: Run tests**

Run: `pytest tests/api/test_jobs_crud.py -v`
Expected: 4 PASS

**Step 8: Commit**

```bash
git add geoprospect/api/schemas.py geoprospect/api/routes/jobs.py geoprospect/api/worker.py tests/api/test_jobs_crud.py
git commit -m "feat(api): job crud endpoints (create, list, get, delete)"
```

---

### Task 5: Worker — pipeline execution

**Files:**
- Modify: `geoprospect/api/worker.py`
- Create: `geoprospect/api/progress.py`
- Create: `tests/api/test_worker.py`

**Step 1: Implement progress.py**

```python
# geoprospect/api/progress.py
"""Thread-safe SSE event store. Worker pushes; SSE generator polls."""
import threading
from collections import defaultdict

_events: dict[str, list[dict]] = defaultdict(list)
_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def push(job_id: str, stage: str, status: str, message: str = "") -> None:
    event = {"stage": stage, "status": status, "message": message}
    with _locks[job_id]:
        _events[job_id].append(event)


def get_events(job_id: str) -> list[dict]:
    with _locks[job_id]:
        return list(_events[job_id])


def clear(job_id: str) -> None:
    with _locks[job_id]:
        _events[job_id].clear()
```

**Step 2: Implement worker.py**

```python
# geoprospect/api/worker.py
"""Runs the GeoProspect pipeline in a background thread."""
from __future__ import annotations
import json
import logging
from datetime import datetime
from pathlib import Path

from geoprospect.api.database import SessionLocal
from geoprospect.api.models import Job
from geoprospect.api import progress as prog
from geoprospect.config.schema import AppConfig
from geoprospect.core.orchestrator import Orchestrator
from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader
from geoprospect.ingestion.dem_fetcher import DEMFetcher
from geoprospect.preprocessing.band_stack import stack_bands
from geoprospect.spectral_indices.index_stage import SpectralIndexStage
from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
from geoprospect.prospectivity.model import ProspectivityStage
from geoprospect.ranking.engine import RankingStage

logger = logging.getLogger(__name__)

STAGES = [
    "downloading", "preprocessing", "spectral",
    "structural", "prospectivity", "ranking",
]


def _set_status(job_id: str, status: str, error: str | None = None) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job:
            job.status = status
            job.error = error
            if status in ("complete", "failed"):
                job.completed_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


def run_job(job_id: str, config_dict: dict) -> None:
    """Entry point called by FastAPI BackgroundTasks (runs in thread pool)."""
    try:
        _set_status(job_id, "downloading")
        prog.push(job_id, "downloading", "running")

        cfg_dict = dict(config_dict)
        data_dir = Path("data/jobs") / job_id
        cfg_dict["export"]["output_dir"] = str(data_dir / "outputs")
        cfg = AppConfig.model_validate(cfg_dict)

        raw_dir = data_dir / "raw"
        interim_dir = data_dir / "interim"
        interim_dir.mkdir(parents=True, exist_ok=True)

        # Download Sentinel-2
        dl = Sentinel2Downloader(
            output_dir=raw_dir, tile=cfg.sentinel2.tile, date=cfg.sentinel2.date
        )
        band_paths = dl.download_all_bands()
        prog.push(job_id, "downloading", "complete")

        # DEM
        if cfg.aoi.bbox:
            dem_fetcher = DEMFetcher(output_dir=raw_dir)
            dem_fetcher.download_for_bbox(tuple(cfg.aoi.bbox))

        _set_status(job_id, "preprocessing")
        prog.push(job_id, "preprocessing", "running")

        band_stack_path = interim_dir / "bands_stack.tif"
        b02_path = band_paths.get("B02")
        import rasterio
        with rasterio.open(b02_path) as src:
            target_shape = (src.height, src.width)
        stack_bands(band_paths=band_paths, output_path=band_stack_path, target_shape=target_shape)
        prog.push(job_id, "preprocessing", "complete")

        out_dir = Path(cfg.export.output_dir)
        orch = Orchestrator(output_dir=out_dir, force=False)

        # Spectral indices
        _set_status(job_id, "spectral")
        prog.push(job_id, "spectral", "running")
        indices_dir = out_dir / "indices"
        orch.run_stage(SpectralIndexStage(output_dir=indices_dir, band_stack_path=band_stack_path))
        prog.push(job_id, "spectral", "complete")

        # Structural
        _set_status(job_id, "structural")
        prog.push(job_id, "structural", "running")
        structural_dir = out_dir / "structural"
        dem_files = list((raw_dir / "dem").glob("*.hgt")) if (raw_dir / "dem").exists() else []
        if dem_files:
            orch.run_stage(StructuralAnalysisStage(
                output_dir=structural_dir,
                dem_path=dem_files[0],
                config=cfg.structural,
            ))
        prog.push(job_id, "structural", "complete")

        # Prospectivity
        _set_status(job_id, "prospectivity")
        prog.push(job_id, "prospectivity", "running")
        orch.run_stage(ProspectivityStage(
            output_dir=out_dir, indices_dir=indices_dir,
            structural_dir=structural_dir, config=cfg,
        ))
        prog.push(job_id, "prospectivity", "complete")

        # Ranking
        _set_status(job_id, "ranking")
        prog.push(job_id, "ranking", "running")
        orch.run_stage(RankingStage(
            output_dir=out_dir,
            prospectivity_path=out_dir / "prospectivity.tif",
            config=cfg,
        ))
        prog.push(job_id, "ranking", "complete")

        _set_status(job_id, "complete")
        prog.push(job_id, "pipeline", "complete")

    except Exception as exc:
        logger.exception(f"Job {job_id} failed: {exc}")
        _set_status(job_id, "failed", error=str(exc))
        prog.push(job_id, "pipeline", "failed", message=str(exc))
```

**Step 3: Write test**

```python
# tests/api/test_worker.py
from geoprospect.api import progress as prog


def test_push_and_get():
    prog.push("job1", "spectral", "running")
    prog.push("job1", "spectral", "complete")
    events = prog.get_events("job1")
    assert len(events) == 2
    assert events[0]["stage"] == "spectral"
    assert events[1]["status"] == "complete"
    prog.clear("job1")


def test_clear():
    prog.push("job2", "ranking", "running")
    prog.clear("job2")
    assert prog.get_events("job2") == []
```

**Step 4: Run tests**

Run: `pytest tests/api/test_worker.py -v`
Expected: 2 PASS

**Step 5: Commit**

```bash
git add geoprospect/api/worker.py geoprospect/api/progress.py tests/api/test_worker.py
git commit -m "feat(api): pipeline worker with progress tracking"
```

---

### Task 6: SSE progress endpoint

**Files:**
- Create: `geoprospect/api/routes/progress.py`
- Create: `tests/api/test_sse.py`

**Step 1: Implement SSE route**

```python
# geoprospect/api/routes/progress.py
import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import Job, User
from geoprospect.api import progress as prog

router = APIRouter(prefix="/api/jobs", tags=["progress"])


@router.get("/{job_id}/progress")
async def job_progress(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        idx = 0
        while True:
            events = prog.get_events(job_id)
            while idx < len(events):
                yield {"data": json.dumps(events[idx])}
                if events[idx].get("status") in ("complete", "failed") and events[idx].get("stage") == "pipeline":
                    return
                idx += 1
            # Also stop if job reached terminal state in DB but no more events
            db.refresh(job)
            if job.status in ("complete", "failed") and idx >= len(prog.get_events(job_id)):
                yield {"data": json.dumps({"stage": "pipeline", "status": job.status})}
                return
            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())
```

**Step 2: Register router in main.py**

```python
from geoprospect.api.routes import progress as progress_routes
app.include_router(progress_routes.router)
```

**Step 3: Write test**

```python
# tests/api/test_sse.py
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module, progress as prog
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_sse.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def setup_module():
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = lambda: TestSession()


def teardown_module():
    import os
    if os.path.exists("test_sse.db"):
        os.remove("test_sse.db")


def test_progress_endpoint_returns_sse():
    client = TestClient(app)
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    token = r.json()["access_token"]

    # Create a job with terminal status so SSE closes immediately
    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir="/tmp", status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    # Pre-populate terminal event so generator exits
    prog.push(job_id, "pipeline", "complete")

    with client.stream("GET", f"/api/jobs/{job_id}/progress",
                       headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
    prog.clear(job_id)
```

**Step 4: Run test**

Run: `pytest tests/api/test_sse.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add geoprospect/api/routes/progress.py tests/api/test_sse.py geoprospect/api/main.py
git commit -m "feat(api): sse progress streaming endpoint"
```

---

### Task 7: Tile serving and layer listing

**Files:**
- Create: `geoprospect/api/routes/layers.py`
- Create: `tests/api/test_layers.py`

**Step 1: Write failing test**

```python
# tests/api/test_layers.py
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_layers.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def make_tif(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(-71, -31, -70, -30, 256, 256)
    data = np.random.rand(256, 256).astype(np.float32)
    with rasterio.open(path, "w", driver="GTiff", height=256, width=256,
                       count=1, dtype=np.float32, crs="EPSG:4326", transform=transform) as dst:
        dst.write(data, 1)


def setup_module(tmp_path_factory):
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = lambda: TestSession()


def teardown_module():
    import os
    if os.path.exists("test_layers.db"):
        os.remove("test_layers.db")


def test_list_layers(tmp_path):
    # Create fake job outputs
    job_dir = tmp_path / "jobs" / "job1"
    make_tif(job_dir / "outputs" / "prospectivity.tif")

    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    r = client.get(f"/api/jobs/{job_id}/layers", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    layers = r.json()
    assert isinstance(layers, list)
```

**Step 2: Implement routes/layers.py**

```python
# geoprospect/api/routes/layers.py
from __future__ import annotations
import io
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import Job, User

router = APIRouter(tags=["layers"])

# Maps layer name → relative path inside job's outputs/
LAYER_PATHS = {
    "prospectivity": "prospectivity.tif",
    "ndvi": "indices/ndvi.tif",
    "iron_oxide": "indices/iron_oxide.tif",
    "clay_mineral": "indices/clay_mineral.tif",
    "hillshade": "structural/hillshade.tif",
    "structural_density": "structural/structural_density.tif",
}


def _output_dir(job: Job) -> Path:
    return Path(job.data_dir) / "outputs"


def _layer_path(job: Job, layer: str) -> Path:
    rel = LAYER_PATHS.get(layer)
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Unknown layer: {layer}")
    p = _output_dir(job) / rel
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"Layer {layer} not yet computed")
    return p


@router.get("/api/jobs/{job_id}/layers")
def list_layers(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    out = _output_dir(job)
    available = [name for name, rel in LAYER_PATHS.items() if (out / rel).exists()]
    return available


@router.get("/api/tiles/{job_id}/{layer}/{z}/{x}/{y}.png")
def get_tile(
    job_id: str,
    layer: str,
    z: int,
    x: int,
    y: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    tif_path = _layer_path(job, layer)

    try:
        from rio_tiler.io import COGReader
        with COGReader(str(tif_path)) as cog:
            img = cog.tile(x, y, z, tilesize=256)
        content = img.render(img_format="PNG", colormap=None)
        return Response(content=content, media_type="image/png")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))
```

**Step 3: Register router in main.py**

```python
from geoprospect.api.routes import layers as layers_routes
app.include_router(layers_routes.router)
```

**Step 4: Run test**

Run: `pytest tests/api/test_layers.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add geoprospect/api/routes/layers.py tests/api/test_layers.py
git commit -m "feat(api): tile serving via rio_tiler and layer listing"
```

---

### Task 8: Targets GeoJSON + download endpoints

**Files:**
- Modify: `geoprospect/api/routes/layers.py`
- Create: `tests/api/test_targets.py`

**Step 1: Add endpoints to routes/layers.py**

Append to `geoprospect/api/routes/layers.py`:

```python
import json
import zipfile
import tempfile

@router.get("/api/jobs/{job_id}/targets")
def get_targets(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return ranked targets as GeoJSON FeatureCollection."""
    import geopandas as gpd
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    gpkg = _output_dir(job) / "targets.gpkg"
    if not gpkg.exists():
        raise HTTPException(status_code=404, detail="targets.gpkg not yet computed")
    gdf = gpd.read_file(gpkg)
    return Response(content=gdf.to_json(), media_type="application/json")


@router.get("/api/jobs/{job_id}/download/{fmt}")
def download_export(
    job_id: str,
    fmt: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream a ZIP of the requested export format directory."""
    from fastapi.responses import StreamingResponse
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    export_dir = _output_dir(job) / "export" / fmt
    if not export_dir.exists():
        raise HTTPException(status_code=404, detail=f"Export {fmt} not found")

    def zip_generator():
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in export_dir.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(export_dir))
        buf.seek(0)
        yield buf.read()

    return StreamingResponse(
        zip_generator(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={fmt}.zip"},
    )
```

**Step 2: Write test**

```python
# tests/api/test_targets.py
import geopandas as gpd
import numpy as np
from pathlib import Path
from shapely.geometry import Point
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import Job, User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps

test_engine = create_engine("sqlite:///./test_targets.db", connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def make_gpkg(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(
        {"rank": [1], "score_mean": [0.8], "score_max": [0.9],
         "area_ha": [5.0], "x_centroid": [700000.0], "y_centroid": [-3300000.0]},
        geometry=[Point(700000, -3300000)], crs="EPSG:32719",
    )
    gdf.to_file(path, driver="GPKG")


def setup_module():
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        s.add(User(username="geo1", hashed_password=auth_module.hash_password("secret")))
        s.commit()
    app.dependency_overrides[deps.get_db] = lambda: TestSession()


def teardown_module():
    import os
    if os.path.exists("test_targets.db"):
        os.remove("test_targets.db")


def test_get_targets(tmp_path):
    job_dir = tmp_path / "jobs" / "j1"
    make_gpkg(job_dir / "outputs" / "targets.gpkg")
    with TestSession() as s:
        job = Job(name="t", config="{}", data_dir=str(job_dir), status="complete")
        s.add(job)
        s.commit()
        job_id = job.id

    client = TestClient(app)
    token = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"}).json()["access_token"]
    r = client.get(f"/api/jobs/{job_id}/targets", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 1
```

**Step 3: Run test**

Run: `pytest tests/api/test_targets.py -v`
Expected: PASS

**Step 4: Run full backend suite**

Run: `pytest tests/api/ -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add geoprospect/api/routes/layers.py tests/api/test_targets.py
git commit -m "feat(api): targets geojson and format download endpoints"
```

---

### Task 9: Frontend scaffold

**Files:**
- Create: `web/package.json`
- Create: `web/vite.config.js`
- Create: `web/tailwind.config.js`
- Create: `web/postcss.config.js`
- Create: `web/index.html`
- Create: `web/src/main.jsx`
- Create: `web/src/App.jsx`
- Create: `web/src/index.css`

**Step 1: Initialize Vite project**

Run from project root:
```bash
cd web
npm create vite@latest . -- --template react
npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
npm install maplibre-gl @tanstack/react-query react-router-dom
```

**Step 2: Configure Tailwind (tailwind.config.js)**

```js
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: { extend: {} },
  plugins: [],
}
```

**Step 3: Configure Vite proxy (vite.config.js)**

```js
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    }
  }
})
```

**Step 4: src/index.css**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

body { @apply bg-gray-950 text-gray-100 font-sans; }
```

**Step 5: src/main.jsx**

```jsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import './index.css'

const queryClient = new QueryClient()

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
)
```

**Step 6: src/App.jsx (routing skeleton)**

```jsx
import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Results from './pages/Results'
import Compare from './pages/Compare'

function ProtectedRoute({ children }) {
  const { token } = useAuth()
  return token ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
        <Route path="/results/:id" element={<ProtectedRoute><Results /></ProtectedRoute>} />
        <Route path="/compare/:id1/:id2" element={<ProtectedRoute><Compare /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AuthProvider>
  )
}
```

**Step 7: Verify dev server**

Run: `cd web && npm run dev`
Expected: Server starts at `http://localhost:5173` (white/blank page is fine — no pages yet)

**Step 8: Commit**

```bash
git add web/
git commit -m "feat(web): vite + react + tailwind + maplibre scaffold"
```

---

### Task 10: Auth context + Login page

**Files:**
- Create: `web/src/context/AuthContext.jsx`
- Create: `web/src/api/client.js`
- Create: `web/src/pages/Login.jsx`

**Step 1: src/api/client.js**

```js
const BASE = '/api'

export function getToken() {
  return localStorage.getItem('gp_token')
}

export function authHeaders() {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

export async function apiFetch(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...authHeaders(), ...options.headers },
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || res.statusText)
  }
  return res.json()
}

export async function login(username, password) {
  const body = new URLSearchParams({ username, password })
  const res = await fetch(`${BASE}/auth/login`, { method: 'POST', body })
  if (!res.ok) throw new Error('Invalid credentials')
  return res.json()
}
```

**Step 2: src/context/AuthContext.jsx**

```jsx
import { createContext, useContext, useState } from 'react'
import { getToken } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(getToken)

  function saveToken(t) {
    localStorage.setItem('gp_token', t)
    setToken(t)
  }

  function logout() {
    localStorage.removeItem('gp_token')
    setToken(null)
  }

  return (
    <AuthContext.Provider value={{ token, saveToken, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
```

**Step 3: src/pages/Login.jsx**

```jsx
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '../api/client'
import { useAuth } from '../context/AuthContext'

export default function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const { saveToken } = useAuth()
  const nav = useNavigate()

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    try {
      const { access_token } = await login(username, password)
      saveToken(access_token)
      nav('/dashboard')
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center">
      <form onSubmit={handleSubmit} className="bg-gray-900 p-8 rounded-xl w-80 space-y-4 shadow-xl">
        <h1 className="text-2xl font-bold text-emerald-400">GeoProspect</h1>
        {error && <p className="text-red-400 text-sm">{error}</p>}
        <input
          className="w-full bg-gray-800 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
          placeholder="Username" value={username}
          onChange={e => setUsername(e.target.value)} required
        />
        <input
          type="password"
          className="w-full bg-gray-800 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
          placeholder="Password" value={password}
          onChange={e => setPassword(e.target.value)} required
        />
        <button
          type="submit"
          className="w-full bg-emerald-600 hover:bg-emerald-500 rounded py-2 font-semibold transition"
        >
          Sign in
        </button>
      </form>
    </div>
  )
}
```

**Step 4: Verify manually**

Run backend: `uvicorn geoprospect.api.main:app --reload`
Run frontend: `cd web && npm run dev`
Visit `http://localhost:5173` → should redirect to `/login`. Sign in with any user (create one in DB first with a script).

**Step 5: Commit**

```bash
git add web/src/context/ web/src/api/ web/src/pages/Login.jsx
git commit -m "feat(web): login page and auth context"
```

---

### Task 11: Dashboard page

**Files:**
- Create: `web/src/api/jobs.js`
- Create: `web/src/pages/Dashboard.jsx`
- Create: `web/src/components/JobCard.jsx`

**Step 1: src/api/jobs.js**

```js
import { apiFetch } from './client'

export const fetchJobs = () => apiFetch('/jobs')
export const fetchJob = (id) => apiFetch(`/jobs/${id}`)
export const createJob = (data) => apiFetch('/jobs', { method: 'POST', body: JSON.stringify(data) })
export const deleteJob = (id) => apiFetch(`/jobs/${id}`, { method: 'DELETE' })
export const fetchTargets = (id) => apiFetch(`/jobs/${id}/targets`)
export const fetchLayers = (id) => apiFetch(`/jobs/${id}/layers`)
```

**Step 2: src/components/JobCard.jsx**

```jsx
import { useNavigate } from 'react-router-dom'

const STATUS_COLOR = {
  pending: 'bg-gray-500',
  downloading: 'bg-blue-500 animate-pulse',
  preprocessing: 'bg-blue-500 animate-pulse',
  spectral: 'bg-yellow-500 animate-pulse',
  structural: 'bg-yellow-500 animate-pulse',
  prospectivity: 'bg-orange-500 animate-pulse',
  ranking: 'bg-orange-500 animate-pulse',
  complete: 'bg-emerald-500',
  failed: 'bg-red-500',
}

export default function JobCard({ job }) {
  const nav = useNavigate()
  return (
    <div
      onClick={() => job.status === 'complete' && nav(`/results/${job.id}`)}
      className={`bg-gray-900 rounded-xl p-4 cursor-pointer hover:bg-gray-800 transition border border-gray-800 ${job.status === 'complete' ? '' : 'opacity-80'}`}
    >
      <div className="flex items-center justify-between mb-2">
        <h3 className="font-semibold">{job.name}</h3>
        <span className={`text-xs px-2 py-0.5 rounded-full text-white ${STATUS_COLOR[job.status] || 'bg-gray-500'}`}>
          {job.status}
        </span>
      </div>
      <p className="text-gray-400 text-xs">{new Date(job.created_at).toLocaleString()}</p>
      {job.error && <p className="text-red-400 text-xs mt-1">{job.error}</p>}
    </div>
  )
}
```

**Step 3: src/pages/Dashboard.jsx**

```jsx
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import { useAuth } from '../context/AuthContext'
import JobCard from '../components/JobCard'
import NewAnalysisWizard from '../components/NewAnalysisWizard'

export default function Dashboard() {
  const [showWizard, setShowWizard] = useState(false)
  const { logout } = useAuth()
  const { data: jobs = [], refetch } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
    refetchInterval: 5000, // poll every 5s for running jobs
  })

  return (
    <div className="min-h-screen p-6">
      <header className="flex items-center justify-between mb-8">
        <h1 className="text-2xl font-bold text-emerald-400">GeoProspect</h1>
        <div className="flex gap-3">
          <button
            onClick={() => setShowWizard(true)}
            className="bg-emerald-600 hover:bg-emerald-500 px-4 py-2 rounded-lg font-semibold transition text-sm"
          >
            + New Analysis
          </button>
          <button onClick={logout} className="text-gray-400 hover:text-white text-sm">
            Sign out
          </button>
        </div>
      </header>

      {jobs.length === 0 && (
        <p className="text-gray-500 text-center mt-20">
          No analyses yet. Click "New Analysis" to start.
        </p>
      )}

      <div className="grid gap-4 max-w-2xl mx-auto">
        {jobs.map(job => <JobCard key={job.id} job={job} />)}
      </div>

      {showWizard && (
        <NewAnalysisWizard
          onClose={() => setShowWizard(false)}
          onCreated={() => { setShowWizard(false); refetch() }}
        />
      )}
    </div>
  )
}
```

**Step 4: Create stub NewAnalysisWizard (implemented in Task 12)**

```jsx
// web/src/components/NewAnalysisWizard.jsx
export default function NewAnalysisWizard({ onClose }) {
  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
      <div className="bg-gray-900 rounded-xl p-8 w-full max-w-lg">
        <p className="text-gray-400">Wizard coming in Task 12</p>
        <button onClick={onClose} className="mt-4 text-sm text-gray-500">Close</button>
      </div>
    </div>
  )
}
```

**Step 5: Verify manually**

With backend running, visit `/dashboard` — should show job list (empty at first).

**Step 6: Commit**

```bash
git add web/src/api/jobs.js web/src/pages/Dashboard.jsx web/src/components/JobCard.jsx web/src/components/NewAnalysisWizard.jsx
git commit -m "feat(web): dashboard with job list and status cards"
```

---

### Task 12: New Analysis Wizard

**Files:**
- Modify: `web/src/components/NewAnalysisWizard.jsx`

**Replace the stub with the full 4-step wizard:**

```jsx
// web/src/components/NewAnalysisWizard.jsx
import { useState } from 'react'
import { createJob } from '../api/jobs'

const DEFAULT = {
  name: '',
  tile: '19JCH',
  date: '2023-10-15',
  bbox: [-71.5, -31.5, -70.0, -29.5],
  ndvi_threshold: 0.3,
  weight_iron: 0.40,
  weight_clay: 0.35,
  weight_density: 0.25,
  score_threshold: 0.65,
  top_n: 10,
  min_area_ha: 1.0,
}

function WeightsStep({ form, setForm }) {
  const total = +(form.weight_iron + form.weight_clay + form.weight_density).toFixed(4)
  const ok = Math.abs(total - 1.0) < 1e-3

  function update(key, val) {
    setForm(f => ({ ...f, [key]: +val }))
  }

  return (
    <div className="space-y-4">
      {[
        ['Iron Oxide', 'weight_iron'],
        ['Clay Mineral', 'weight_clay'],
        ['Structural Density', 'weight_density'],
      ].map(([label, key]) => (
        <label key={key} className="block">
          <span className="text-sm text-gray-400">{label}: {form[key].toFixed(2)}</span>
          <input type="range" min="0" max="1" step="0.05" value={form[key]}
            onChange={e => update(key, e.target.value)}
            className="w-full mt-1 accent-emerald-500" />
        </label>
      ))}
      <p className={`text-sm font-semibold ${ok ? 'text-emerald-400' : 'text-red-400'}`}>
        Sum: {total} {ok ? '✓' : '(must be 1.00)'}
      </p>
      <label className="block">
        <span className="text-sm text-gray-400">NDVI Threshold: {form.ndvi_threshold}</span>
        <input type="range" min="0" max="1" step="0.05" value={form.ndvi_threshold}
          onChange={e => setForm(f => ({ ...f, ndvi_threshold: +e.target.value }))}
          className="w-full mt-1 accent-emerald-500" />
      </label>
      <label className="block">
        <span className="text-sm text-gray-400">Top-N Targets</span>
        <input type="number" min="1" max="50" value={form.top_n}
          onChange={e => setForm(f => ({ ...f, top_n: +e.target.value }))}
          className="w-full bg-gray-800 rounded px-3 py-1 text-sm mt-1" />
      </label>
    </div>
  )
}

export default function NewAnalysisWizard({ onClose, onCreated }) {
  const [step, setStep] = useState(0)
  const [form, setForm] = useState(DEFAULT)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const weightsOk = Math.abs(form.weight_iron + form.weight_clay + form.weight_density - 1.0) < 1e-3

  async function handleLaunch() {
    setLoading(true)
    setError('')
    try {
      await createJob(form)
      onCreated()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const steps = [
    {
      title: 'AOI',
      content: (
        <div className="space-y-3">
          <label className="block">
            <span className="text-sm text-gray-400">Project name</span>
            <input className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1"
              value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} />
          </label>
          <label className="block">
            <span className="text-sm text-gray-400">Bounding Box [lon_min, lat_min, lon_max, lat_max]</span>
            <div className="grid grid-cols-2 gap-2 mt-1">
              {['Lon min', 'Lat min', 'Lon max', 'Lat max'].map((lbl, i) => (
                <input key={i} type="number" step="0.01"
                  className="bg-gray-800 rounded px-2 py-1 text-sm"
                  placeholder={lbl} value={form.bbox[i]}
                  onChange={e => {
                    const bbox = [...form.bbox]
                    bbox[i] = +e.target.value
                    setForm(f => ({ ...f, bbox }))
                  }} />
              ))}
            </div>
          </label>
        </div>
      ),
    },
    {
      title: 'Data',
      content: (
        <div className="space-y-3">
          <label className="block">
            <span className="text-sm text-gray-400">Sentinel-2 Tile</span>
            <input className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1"
              value={form.tile} onChange={e => setForm(f => ({ ...f, tile: e.target.value }))} />
          </label>
          <label className="block">
            <span className="text-sm text-gray-400">Date</span>
            <input type="date" className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1"
              value={form.date} onChange={e => setForm(f => ({ ...f, date: e.target.value }))} />
          </label>
          <p className="text-xs text-gray-500">DEM source: SRTM (automatic)</p>
        </div>
      ),
    },
    {
      title: 'Parameters',
      content: <WeightsStep form={form} setForm={setForm} />,
    },
    {
      title: 'Confirm',
      content: (
        <div className="space-y-2 text-sm">
          <p><span className="text-gray-400">Name:</span> {form.name}</p>
          <p><span className="text-gray-400">Tile:</span> {form.tile} · {form.date}</p>
          <p><span className="text-gray-400">BBox:</span> [{form.bbox.join(', ')}]</p>
          <p><span className="text-gray-400">Weights:</span> iron {form.weight_iron} / clay {form.weight_clay} / density {form.weight_density}</p>
          <p><span className="text-gray-400">NDVI threshold:</span> {form.ndvi_threshold}</p>
          <p><span className="text-gray-400">Top-N:</span> {form.top_n}</p>
          {error && <p className="text-red-400">{error}</p>}
        </div>
      ),
    },
  ]

  const canNext = step < 3 && (step !== 2 || weightsOk) && (step !== 0 || form.name.trim())

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
      <div className="bg-gray-900 rounded-xl p-8 w-full max-w-lg shadow-2xl">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-lg font-bold">New Analysis — {steps[step].title}</h2>
          <div className="flex gap-1">
            {steps.map((s, i) => (
              <div key={i} className={`w-2 h-2 rounded-full ${i === step ? 'bg-emerald-400' : i < step ? 'bg-emerald-700' : 'bg-gray-700'}`} />
            ))}
          </div>
        </div>

        <div className="mb-6">{steps[step].content}</div>

        <div className="flex justify-between">
          <button onClick={onClose} className="text-gray-500 text-sm hover:text-gray-300">Cancel</button>
          <div className="flex gap-2">
            {step > 0 && (
              <button onClick={() => setStep(s => s - 1)}
                className="px-4 py-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-sm">
                Back
              </button>
            )}
            {step < 3 ? (
              <button onClick={() => setStep(s => s + 1)} disabled={!canNext}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm disabled:opacity-40">
                Next
              </button>
            ) : (
              <button onClick={handleLaunch} disabled={loading}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm disabled:opacity-40">
                {loading ? 'Launching…' : 'Launch Pipeline'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
```

**Verify manually:** Click "New Analysis" → 4-step wizard should appear with form controls.

**Commit:**

```bash
git add web/src/components/NewAnalysisWizard.jsx
git commit -m "feat(web): new analysis wizard with 4 steps"
```

---

### Task 13: Progress stream component + Results page skeleton

**Files:**
- Create: `web/src/components/ProgressStream.jsx`
- Create: `web/src/pages/Results.jsx`

**Step 1: src/components/ProgressStream.jsx**

```jsx
import { useEffect, useState } from 'react'
import { getToken } from '../api/client'

const STAGES = ['downloading', 'preprocessing', 'spectral', 'structural', 'prospectivity', 'ranking']

export default function ProgressStream({ jobId, onComplete }) {
  const [events, setEvents] = useState({})

  useEffect(() => {
    const es = new EventSource(`/api/jobs/${jobId}/progress?token=${getToken()}`)
    // Note: EventSource doesn't support custom headers, so pass token as query param
    // Backend should also accept ?token= for SSE (add to deps.py)

    es.onmessage = (e) => {
      const data = JSON.parse(e.data)
      setEvents(prev => ({ ...prev, [data.stage]: data.status }))
      if (data.stage === 'pipeline' && (data.status === 'complete' || data.status === 'failed')) {
        es.close()
        onComplete?.(data.status)
      }
    }
    es.onerror = () => es.close()
    return () => es.close()
  }, [jobId])

  return (
    <div className="space-y-2 p-4 bg-gray-900 rounded-xl">
      <h3 className="font-semibold text-sm text-gray-300 mb-3">Pipeline Progress</h3>
      {STAGES.map(stage => {
        const status = events[stage]
        return (
          <div key={stage} className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full flex-shrink-0 ${
              status === 'complete' ? 'bg-emerald-400' :
              status === 'running' ? 'bg-yellow-400 animate-pulse' :
              'bg-gray-700'
            }`} />
            <span className="text-sm capitalize text-gray-300">{stage}</span>
          </div>
        )
      })}
    </div>
  )
}
```

**Step 2: Update SSE deps to support ?token= query param**

Modify `geoprospect/api/deps.py` — add a version of `get_current_user` that accepts token from query:

```python
from typing import Optional
from fastapi import Query

async def get_current_user_sse(
    token_header: Optional[str] = Depends(oauth2_scheme),
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Accepts token from header OR ?token= query param (needed for EventSource)."""
    raw = token or token_header
    if not raw:
        raise HTTPException(status_code=401, detail="Not authenticated")
    credentials_exc = HTTPException(status_code=401, detail="Could not validate credentials")
    try:
        username = auth_module.decode_token(raw)
    except JWTError:
        raise credentials_exc
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise credentials_exc
    return user
```

Update `routes/progress.py` to use `get_current_user_sse` for the SSE endpoint.

**Step 3: src/pages/Results.jsx**

```jsx
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchJob } from '../api/jobs'
import ProgressStream from '../components/ProgressStream'
import MapViewer from '../components/MapViewer'
import TargetTable from '../components/TargetTable'

export default function Results() {
  const { id } = useParams()
  const nav = useNavigate()
  const { data: job, refetch } = useQuery({
    queryKey: ['job', id],
    queryFn: () => fetchJob(id),
    refetchInterval: job?.status === 'complete' || job?.status === 'failed' ? false : 3000,
  })

  if (!job) return <div className="p-8 text-gray-400">Loading…</div>

  const isRunning = !['complete', 'failed'].includes(job.status)

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center justify-between p-4 bg-gray-900 border-b border-gray-800">
        <div className="flex items-center gap-3">
          <button onClick={() => nav('/dashboard')} className="text-gray-400 hover:text-white">← Dashboard</button>
          <h1 className="font-bold">{job.name}</h1>
          <span className={`text-xs px-2 py-0.5 rounded-full ${job.status === 'complete' ? 'bg-emerald-600' : job.status === 'failed' ? 'bg-red-600' : 'bg-yellow-600'} text-white`}>
            {job.status}
          </span>
        </div>
        {job.status === 'complete' && (
          <button onClick={() => nav(`/compare/${id}/`)} className="text-sm text-emerald-400 hover:text-emerald-300">
            Compare →
          </button>
        )}
      </header>

      <div className="flex flex-1 overflow-hidden">
        {isRunning ? (
          <div className="m-auto w-80">
            <ProgressStream jobId={id} onComplete={refetch} />
          </div>
        ) : job.status === 'complete' ? (
          <>
            <MapViewer jobId={id} />
            <TargetTable jobId={id} />
          </>
        ) : (
          <div className="m-auto text-red-400 p-8">
            <p className="font-semibold">Pipeline failed</p>
            <p className="text-sm mt-2">{job.error}</p>
          </div>
        )}
      </div>
    </div>
  )
}
```

**Step 4: Create stubs for MapViewer and TargetTable (implemented in Task 14)**

```jsx
// web/src/components/MapViewer.jsx
export default function MapViewer({ jobId }) {
  return <div className="flex-1 bg-gray-800 flex items-center justify-center text-gray-500">Map — Task 14</div>
}

// web/src/components/TargetTable.jsx
export default function TargetTable({ jobId }) {
  return <div className="w-72 bg-gray-900 p-4 text-gray-500 text-sm">Targets — Task 14</div>
}
```

**Step 5: Commit**

```bash
git add web/src/components/ProgressStream.jsx web/src/pages/Results.jsx web/src/components/MapViewer.jsx web/src/components/TargetTable.jsx geoprospect/api/deps.py geoprospect/api/routes/progress.py
git commit -m "feat(web): results page with live progress stream"
```

---

### Task 14: MapViewer + TargetTable

**Files:**
- Modify: `web/src/components/MapViewer.jsx`
- Modify: `web/src/components/TargetTable.jsx`

Add to package.json deps:
```bash
cd web && npm install maplibre-gl
```

**Step 1: Full MapViewer.jsx**

```jsx
import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { fetchLayers } from '../api/jobs'
import LayerPanel from './LayerPanel'

const COLORMAP = 'viridis'  // TiTiler colormap

export default function MapViewer({ jobId, compareMode = false }) {
  const mapRef = useRef(null)
  const mapInstance = useRef(null)
  const [layers, setLayers] = useState([])
  const [activeLayer, setActiveLayer] = useState('prospectivity')
  const [opacity, setOpacity] = useState(0.8)
  const [targetsLoaded, setTargetsLoaded] = useState(false)

  // Initialize map
  useEffect(() => {
    const map = new maplibregl.Map({
      container: mapRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '© OpenStreetMap contributors',
          },
        },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
      },
      center: [-70.7, -30.5],  // Coquimbo
      zoom: 8,
    })
    mapInstance.current = map

    map.on('load', async () => {
      const available = await fetchLayers(jobId)
      setLayers(available)

      // Add raster layer source (will be updated when layer changes)
      map.addSource('geo-raster', {
        type: 'raster',
        tiles: [`/api/tiles/${jobId}/prospectivity/{z}/{x}/{y}.png`],
        tileSize: 256,
      })
      map.addLayer({ id: 'geo-raster', type: 'raster', source: 'geo-raster', paint: { 'raster-opacity': 0.8 } })

      // Add targets layer
      const targetsRes = await fetch(`/api/jobs/${jobId}/targets`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('gp_token')}` },
      })
      const geojson = await targetsRes.json()
      map.addSource('targets', { type: 'geojson', data: geojson })
      map.addLayer({
        id: 'targets-fill',
        type: 'fill',
        source: 'targets',
        paint: { 'fill-color': '#10b981', 'fill-opacity': 0.3 },
      })
      map.addLayer({
        id: 'targets-outline',
        type: 'line',
        source: 'targets',
        paint: { 'line-color': '#10b981', 'line-width': 2 },
      })
      setTargetsLoaded(true)
    })

    return () => map.remove()
  }, [jobId])

  // Update raster layer when activeLayer changes
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !map.getSource('geo-raster')) return
    map.getSource('geo-raster').setTiles([`/api/tiles/${jobId}/${activeLayer}/{z}/{x}/{y}.png`])
  }, [activeLayer, jobId])

  // Update opacity
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !map.getLayer('geo-raster')) return
    map.setPaintProperty('geo-raster', 'raster-opacity', opacity)
  }, [opacity])

  return (
    <div className="flex-1 relative">
      <div ref={mapRef} className="w-full h-full" />
      <div className="absolute top-4 left-4 z-10">
        <LayerPanel
          layers={layers}
          activeLayer={activeLayer}
          opacity={opacity}
          onLayerChange={setActiveLayer}
          onOpacityChange={setOpacity}
        />
      </div>
    </div>
  )
}
```

**Step 2: LayerPanel.jsx**

```jsx
// web/src/components/LayerPanel.jsx
const LAYER_LABELS = {
  prospectivity: 'Prospectivity',
  ndvi: 'NDVI',
  iron_oxide: 'Iron Oxide',
  clay_mineral: 'Clay Mineral',
  hillshade: 'Hillshade',
  structural_density: 'Struct. Density',
}

export default function LayerPanel({ layers, activeLayer, opacity, onLayerChange, onOpacityChange }) {
  return (
    <div className="bg-gray-900/90 backdrop-blur rounded-xl p-3 w-48 shadow-xl">
      <h3 className="text-xs font-semibold text-gray-400 mb-2 uppercase tracking-wide">Layers</h3>
      <div className="space-y-1">
        {layers.map(layer => (
          <button
            key={layer}
            onClick={() => onLayerChange(layer)}
            className={`w-full text-left text-xs px-2 py-1.5 rounded ${activeLayer === layer ? 'bg-emerald-700 text-white' : 'text-gray-300 hover:bg-gray-700'}`}
          >
            {LAYER_LABELS[layer] || layer}
          </button>
        ))}
      </div>
      <div className="mt-3 pt-3 border-t border-gray-700">
        <label className="text-xs text-gray-400">Opacity: {Math.round(opacity * 100)}%</label>
        <input type="range" min="0" max="1" step="0.05" value={opacity}
          onChange={e => onOpacityChange(+e.target.value)}
          className="w-full mt-1 accent-emerald-500" />
      </div>
    </div>
  )
}
```

**Step 3: TargetTable.jsx**

```jsx
// web/src/components/TargetTable.jsx
import { useQuery } from '@tanstack/react-query'
import { fetchTargets } from '../api/jobs'

export default function TargetTable({ jobId }) {
  const { data } = useQuery({
    queryKey: ['targets', jobId],
    queryFn: () => fetchTargets(jobId),
  })

  const features = data?.features || []

  return (
    <div className="w-72 bg-gray-900 border-l border-gray-800 flex flex-col">
      <div className="p-4 border-b border-gray-800">
        <h3 className="font-semibold text-sm">Exploration Targets</h3>
        <p className="text-xs text-gray-400 mt-1">{features.length} zones identified</p>
      </div>
      <div className="overflow-y-auto flex-1">
        {features.map((f, i) => {
          const p = f.properties
          return (
            <div key={i} className="px-4 py-3 border-b border-gray-800 hover:bg-gray-800 cursor-pointer">
              <div className="flex justify-between items-center">
                <span className="text-sm font-medium">Target #{p.rank}</span>
                <span className="text-xs bg-emerald-800 text-emerald-300 px-1.5 py-0.5 rounded">
                  {p.score_mean?.toFixed(3)}
                </span>
              </div>
              <p className="text-xs text-gray-400 mt-1">{p.area_ha?.toFixed(1)} ha</p>
              <p className="text-xs text-gray-500">
                X: {p.x_centroid?.toFixed(0)} Y: {p.y_centroid?.toFixed(0)}
              </p>
            </div>
          )
        })}
      </div>
      <div className="p-3 border-t border-gray-800">
        <a href={`/api/jobs/${jobId}/download/excel`}
           className="block w-full text-center text-xs bg-gray-700 hover:bg-gray-600 rounded py-2 transition">
          ⬇ Download Excel
        </a>
      </div>
    </div>
  )
}
```

**Step 4: Verify manually**

With a completed job, visit `/results/:id` — map should show prospectivity layer, layer panel on left, targets on right.

**Step 5: Commit**

```bash
git add web/src/components/MapViewer.jsx web/src/components/LayerPanel.jsx web/src/components/TargetTable.jsx
git commit -m "feat(web): maplibre viewer with layer panel and targets table"
```

---

### Task 15: Compare page (split-screen)

**Files:**
- Modify: `web/src/pages/Compare.jsx`
- Create: `web/src/components/SplitMap.jsx`

**Step 1: SplitMap.jsx**

```jsx
// web/src/components/SplitMap.jsx
import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'

function SinglePane({ jobId, layer }) {
  const ref = useRef(null)
  const mapRef = useRef(null)

  useEffect(() => {
    const map = new maplibregl.Map({
      container: ref.current,
      style: {
        version: 8,
        sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256 } },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
      },
      center: [-70.7, -30.5],
      zoom: 8,
    })
    mapRef.current = map
    map.on('load', () => {
      map.addSource('raster', {
        type: 'raster',
        tiles: [`/api/tiles/${jobId}/${layer}/{z}/{x}/{y}.png`],
        tileSize: 256,
      })
      map.addLayer({ id: 'raster', type: 'raster', source: 'raster', paint: { 'raster-opacity': 0.8 } })
    })
    return () => map.remove()
  }, [jobId, layer])

  return <div ref={ref} className="w-full h-full" />
}

export default function SplitMap({ jobId1, jobId2, layer1, layer2 }) {
  return (
    <div className="flex flex-1 overflow-hidden">
      <div className="flex-1 relative border-r-2 border-emerald-500">
        <SinglePane jobId={jobId1} layer={layer1} />
        <div className="absolute top-2 left-2 bg-gray-900/80 text-xs px-2 py-1 rounded text-emerald-300">
          Job A — {layer1}
        </div>
      </div>
      <div className="flex-1 relative">
        <SinglePane jobId={jobId2} layer={layer2} />
        <div className="absolute top-2 left-2 bg-gray-900/80 text-xs px-2 py-1 rounded text-emerald-300">
          Job B — {layer2}
        </div>
      </div>
    </div>
  )
}
```

**Step 2: Compare.jsx**

```jsx
// web/src/pages/Compare.jsx
import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import SplitMap from '../components/SplitMap'

const LAYERS = ['prospectivity', 'ndvi', 'iron_oxide', 'clay_mineral', 'hillshade', 'structural_density']

export default function Compare() {
  const { id1, id2 } = useParams()
  const nav = useNavigate()
  const [layer1, setLayer1] = useState('prospectivity')
  const [layer2, setLayer2] = useState('prospectivity')

  // If id2 is empty (navigated from Results with just one job), prompt to pick second job
  const hasSecond = id2 && id2.length > 10

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center justify-between p-3 bg-gray-900 border-b border-gray-800 gap-4">
        <button onClick={() => nav(-1)} className="text-gray-400 hover:text-white text-sm">←</button>
        <h1 className="font-bold text-sm">Compare</h1>
        <div className="flex gap-4 flex-1 justify-center">
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">A:</span>
            <select value={layer1} onChange={e => setLayer1(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">B:</span>
            <select value={layer2} onChange={e => setLayer2(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          </div>
        </div>
        <div className="w-16" />
      </header>

      {hasSecond
        ? <SplitMap jobId1={id1} jobId2={id2} layer1={layer1} layer2={layer2} />
        : (
          <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
            Navigate here from two different results pages to compare.
          </div>
        )
      }
    </div>
  )
}
```

**Step 3: Commit**

```bash
git add web/src/pages/Compare.jsx web/src/components/SplitMap.jsx
git commit -m "feat(web): split-screen compare page with layer selectors"
```

---

### Task 16: Backend Dockerfile

**Files:**
- Create: `Dockerfile.backend`
- Create: `geoprospect/api/create_user.py`

**Step 1: Create user helper script**

```python
# geoprospect/api/create_user.py
"""Run once to create an admin user: python -m geoprospect.api.create_user admin secret"""
import sys
from geoprospect.api.database import engine, Base, SessionLocal
from geoprospect.api.models import User
import geoprospect.api.models  # noqa
from geoprospect.api.auth import hash_password

Base.metadata.create_all(engine)

username, password = sys.argv[1], sys.argv[2]
with SessionLocal() as db:
    if db.query(User).filter(User.username == username).first():
        print(f"User '{username}' already exists")
    else:
        db.add(User(username=username, hashed_password=hash_password(password)))
        db.commit()
        print(f"Created user '{username}'")
```

**Step 2: Dockerfile.backend**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# System deps for rasterio/gdal
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgdal-dev gdal-bin libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[web]"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "geoprospect.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Note: Uses Python 3.11 (not 3.14) in Docker for full GDAL wheel compatibility.

**Step 3: Commit**

```bash
git add Dockerfile.backend geoprospect/api/create_user.py
git commit -m "feat(deploy): backend dockerfile and user creation script"
```

---

### Task 17: Frontend Dockerfile + Nginx

**Files:**
- Create: `web/Dockerfile`
- Create: `web/nginx.conf`

**Step 1: web/nginx.conf**

```nginx
server {
    listen 80;

    root /usr/share/nginx/html;
    index index.html;

    # React router — serve index.html for all routes
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Proxy API + tiles to backend
    location /api/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
        # SSE: disable buffering
        proxy_buffering off;
        proxy_read_timeout 3600s;
    }
}
```

**Step 2: web/Dockerfile**

```dockerfile
# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Serve stage
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

**Step 3: Commit**

```bash
git add web/Dockerfile web/nginx.conf
git commit -m "feat(deploy): frontend dockerfile with nginx and api proxy"
```

---

### Task 18: Docker Compose

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`

**Step 1: .env.example**

```env
SECRET_KEY=change-me-in-production-use-random-32-chars
DATABASE_URL=sqlite:////app/data/geoprospect.db
```

**Step 2: docker-compose.yml**

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    environment:
      - SECRET_KEY=${SECRET_KEY:-dev-secret}
      - DATABASE_URL=${DATABASE_URL:-sqlite:////app/data/geoprospect.db}
    volumes:
      - ./data:/app/data        # persists jobs, DB, raw/outputs
    expose:
      - "8000"
    restart: unless-stopped

  frontend:
    build:
      context: ./web
      dockerfile: Dockerfile
    ports:
      - "80:80"
    depends_on:
      - backend
    restart: unless-stopped
```

**Step 3: Add .env.example and update .gitignore**

Add to `.gitignore`:
```
.env
geoprospect.db
data/jobs/
```

**Step 4: Verify**

Run: `docker compose build`
Expected: Both images build without errors.

Run: `docker compose up -d`
Expected: App accessible at `http://localhost`

Create first user:
```bash
docker compose exec backend python -m geoprospect.api.create_user admin yourpassword
```

**Step 5: Commit**

```bash
git add docker-compose.yml .env.example .gitignore
git commit -m "feat(deploy): docker compose for one-command cloud deployment"
```

---

## Summary

| Batch | Tasks | What it builds |
|-------|-------|---------------|
| 1 | 1–4 | FastAPI skeleton, DB models, JWT auth, Job CRUD |
| 2 | 5–8 | Pipeline worker, SSE progress, tile serving, targets API |
| 3 | 9–12 | React scaffold, login, dashboard, wizard |
| 4 | 13–15 | Progress stream, MapLibre viewer, compare page |
| 5 | 16–18 | Dockerfiles, docker-compose |

**Existing Python pipeline:** 0 files modified.

**New files:** ~18 backend files + ~16 frontend files.

**To run locally (dev):**
```bash
# Backend
uvicorn geoprospect.api.main:app --reload

# Frontend (separate terminal)
cd web && npm run dev
```

**To deploy to cloud:**
```bash
docker compose build && docker compose up -d
docker compose exec backend python -m geoprospect.api.create_user admin yourpassword
```
