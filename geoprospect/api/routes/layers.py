from __future__ import annotations
import io
import json
import struct
import zipfile
import zlib
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user, get_current_user_sse
from geoprospect.api.models import Job, User

router = APIRouter(tags=["layers"])


def _make_transparent_png() -> bytes:
    """Generate a minimal 1×1 transparent RGBA PNG."""
    def chunk(name: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(name + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", crc)

    ihdr_data = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)  # 1×1, 8-bit RGBA
    idat_data = zlib.compress(b"\x00\x00\x00\x00\x00")         # filter=0, RGBA=(0,0,0,0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr_data)
        + chunk(b"IDAT", idat_data)
        + chunk(b"IEND", b"")
    )


_TRANSPARENT_PNG = _make_transparent_png()


def _empty_png() -> Response:
    return Response(content=_TRANSPARENT_PNG, media_type="image/png")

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
        from rio_tiler.errors import TileOutsideBoundsError
    except ImportError:
        raise HTTPException(status_code=503, detail="rio-tiler not installed")

    try:
        with COGReader(str(tif_path)) as cog:
            img = cog.tile(x, y, z, tilesize=256)
    except TileOutsideBoundsError:
        return _empty_png()
    except Exception as exc:
        return _empty_png()

    # Rescale float32 → uint8 so browsers can decode the PNG
    arr_min = float(img.array.min())
    arr_max = float(img.array.max())
    img.rescale(in_range=[(arr_min, arr_max if arr_max > arr_min else arr_min + 1)])

    return Response(content=img.render(img_format="PNG"), media_type="image/png")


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
    # Reproject to WGS84 so GeoJSON geometry is in lon/lat (required by spec)
    if gdf.crs and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    gdf["lon"] = gdf.geometry.centroid.x
    gdf["lat"] = gdf.geometry.centroid.y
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
