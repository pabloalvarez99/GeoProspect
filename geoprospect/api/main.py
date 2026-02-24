import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from geoprospect.api.database import engine, Base
import geoprospect.api.models  # noqa: F401 — registers models

app = FastAPI(title="GeoProspect API", version="0.1.0")

_origins_env = os.getenv("ALLOWED_ORIGINS", "")
_origins = [o.strip() for o in _origins_env.split(",") if o.strip()] or ["*"]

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

app.include_router(auth_routes.router)
app.include_router(jobs_routes.router)
app.include_router(progress_routes.router)
app.include_router(layers_routes.router)
app.include_router(config_routes.router)


@app.on_event("startup")
def create_tables():
    from passlib.context import CryptContext
    from geoprospect.api.database import SessionLocal
    from geoprospect.api.models import User

    Base.metadata.create_all(bind=engine)

    # Seed default admin if no users exist (credentials from env or defaults)
    admin_user = os.getenv("ADMIN_USERNAME", "admin")
    admin_pass = os.getenv("ADMIN_PASSWORD", "admin123")
    with SessionLocal() as db:
        if not db.query(User).first():
            pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
            db.add(User(username=admin_user, hashed_password=pwd.hash(admin_pass), is_active=True))
            db.commit()


@app.get("/api/health")
def health():
    return {"status": "ok"}
