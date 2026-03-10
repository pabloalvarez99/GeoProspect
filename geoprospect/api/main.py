import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from geoprospect.api.database import engine, Base
import geoprospect.api.models  # noqa: F401 — registers models

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _startup()
    yield


def _startup():
    from geoprospect.api.database import SessionLocal
    from geoprospect.api.models import User
    from geoprospect.api.auth import hash_password

    Base.metadata.create_all(bind=engine)

    admin_user = os.getenv("ADMIN_USERNAME", "admin")
    admin_pass = os.getenv("ADMIN_PASSWORD", "admin123")
    with SessionLocal() as db:
        if not db.query(User).first():
            db.add(User(username=admin_user, hashed_password=hash_password(admin_pass)))
            db.commit()

    _schedule_cleanup()


app = FastAPI(title="GeoProspect API", version="0.1.0", lifespan=lifespan)

_origins_env = os.getenv("ALLOWED_ORIGINS", "")
_origins = [o.strip() for o in _origins_env.split(",") if o.strip()] or ["*"]
# Always allow Capacitor WebView (androidScheme: 'https' → origin is https://localhost)
if _origins != ["*"] and "https://localhost" not in _origins:
    _origins.append("https://localhost")
if _origins == ["*"]:
    logger.warning("ALLOWED_ORIGINS not set — CORS is open to all origins.")
else:
    logger.info("CORS allowed origins: %s", _origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


from geoprospect.api.routes import auth as auth_routes
from geoprospect.api.routes import jobs as jobs_routes
from geoprospect.api.routes import progress as progress_routes
from geoprospect.api.routes import layers as layers_routes
from geoprospect.api.routes import config as config_routes
from geoprospect.api.routes import ai as ai_routes
from geoprospect.api.routes import scenes as scenes_routes

app.include_router(auth_routes.router)
app.include_router(jobs_routes.router)
app.include_router(progress_routes.router)
app.include_router(layers_routes.router)
app.include_router(config_routes.router)
app.include_router(ai_routes.router)
app.include_router(scenes_routes.router)



def _schedule_cleanup() -> None:
    """Delete jobs older than JOB_MAX_AGE_DAYS (default 30) in a background thread."""
    import threading
    import shutil
    from datetime import datetime, timedelta, timezone
    from geoprospect.api.database import SessionLocal
    from geoprospect.api.models import Job

    max_age_days = int(os.getenv("JOB_MAX_AGE_DAYS", "30"))
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)

    def _run():
        try:
            with SessionLocal() as db:
                old_jobs = db.query(Job).filter(Job.created_at < cutoff).all()
                for job in old_jobs:
                    if job.data_dir:
                        shutil.rmtree(job.data_dir, ignore_errors=True)
                    db.delete(job)
                if old_jobs:
                    db.commit()
                    logger.info(f"Cleaned up {len(old_jobs)} jobs older than {max_age_days} days")
        except Exception as e:
            logger.warning(f"Cleanup failed (non-fatal): {e}")

    threading.Thread(target=_run, daemon=True).start()


@app.get("/api/health")
@app.head("/api/health")
def health():
    from geoprospect.api.database import SessionLocal
    from geoprospect.api.models import Job
    info: dict = {"status": "ok"}
    try:
        with SessionLocal() as db:
            info["jobs"] = db.query(Job).count()
    except Exception:
        pass  # DB unavailable — still report ok (app is up)
    return info
