import json
import math
import shutil
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from geoprospect.api.config import DATA_DIR
from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import Job, User
from geoprospect.api.schemas import JobCreate, JobResponse
from geoprospect.api.tasks import dispatch_job, cancel_job

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _build_config_dict(req: JobCreate) -> dict:
    """Convert wizard request to AppConfig-compatible dict."""
    lon_c = (req.bbox[0] + req.bbox[2]) / 2
    lat_c = (req.bbox[1] + req.bbox[3]) / 2
    zone = math.floor((lon_c + 180) / 6) + 1
    epsg = (32600 if lat_c >= 0 else 32700) + zone
    crs = f"EPSG:{epsg}"
    return {
        "project": {"name": req.name, "crs": crs},
        "aoi": {"bbox": req.bbox},
        "sentinel2": {"tile": req.tile, "date": req.date, "cloud_cover_max": 15},
        "dem": {"source": "copdem"},
        "data_sources": list(req.data_sources),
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
    config_dict = _build_config_dict(req)
    job_id = str(uuid4())
    data_dir = str(DATA_DIR / job_id)
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    job = Job(
        id=job_id,
        name=req.name,
        config=json.dumps(config_dict),
        data_dir=data_dir,
        owner_id=current_user.id,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(dispatch_job, job.id, job.config, job.data_dir)
    return job


@router.get("", response_model=list[JobResponse])
def list_jobs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Job).filter(Job.owner_id == current_user.id).order_by(Job.created_at.desc()).all()


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.owner_id and job.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your job")
    return job


@router.post("/{job_id}/retry", status_code=status.HTTP_201_CREATED, response_model=JobResponse)
def retry_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new job with the same config as a previous one."""
    original = db.get(Job, job_id)
    if not original:
        raise HTTPException(status_code=404, detail="Job not found")
    if original.owner_id and original.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your job")

    new_id = str(uuid4())
    new_dir = str(DATA_DIR / new_id)
    Path(new_dir).mkdir(parents=True, exist_ok=True)

    config_dict = json.loads(original.config)
    config_dict["export"]["output_dir"] = "outputs"

    new_job = Job(
        id=new_id,
        name=f"{original.name} (retry)",
        config=json.dumps(config_dict),
        data_dir=new_dir,
        owner_id=current_user.id,
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)
    background_tasks.add_task(dispatch_job, new_job.id, new_job.config, new_job.data_dir)
    return new_job


@router.post("/{job_id}/image", status_code=204)
async def upload_job_image(
    job_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a reference photo for a job."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.owner_id and job.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your job")
    img_path = Path(job.data_dir) / "photo.jpg"
    Path(job.data_dir).mkdir(parents=True, exist_ok=True)
    with open(img_path, "wb") as f:
        shutil.copyfileobj(file.file, f)


@router.get("/{job_id}/image")
def get_job_image(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the reference photo for a job."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.owner_id and job.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your job")
    img_path = Path(job.data_dir) / "photo.jpg"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail="No image")
    return FileResponse(str(img_path), media_type="image/jpeg")


@router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.owner_id and job.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your job")
    cancel_job(job_id)  # Signal worker to stop if running
    db.delete(job)
    db.commit()
