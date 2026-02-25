from __future__ import annotations
import io
import json
import zipfile
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user, get_current_user_sse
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
    current_user: User = Depends(get_current_user_sse),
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
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="Tile serving unavailable: install geoprospect[tiles] to enable",
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))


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
