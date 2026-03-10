from __future__ import annotations
import io
import json
import logging
import struct
import zipfile
import zlib
from pathlib import Path
import numpy as np
import rasterio
from rasterio.enums import Resampling
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user, get_current_user_sse
from geoprospect.api.models import Job, User

logger = logging.getLogger(__name__)
router = APIRouter(tags=["layers"])

# Cache global min/max per file path so all tiles use consistent rescaling
_stats_cache: dict[str, tuple[float, float]] = {}
def _lerp_cmap(stops: list[tuple[int, int, int, int]]) -> dict[int, tuple]:
    """Interpolate a list of RGBA stop colors into a 256-entry colormap dict."""
    n = len(stops) - 1
    result = {}
    for i in range(256):
        t = i / 255.0 * n
        lo = min(int(t), n - 1)
        frac = t - lo
        c0, c1 = stops[lo], stops[lo + 1]
        result[i] = tuple(int(c0[j] + frac * (c1[j] - c0[j])) for j in range(4))
    return result


# Pre-built colormaps — no matplotlib needed, zero extra RAM on import
_COLORMAPS: dict[str, dict | None] = {
    # Prospectivity: green(low) → yellow → red(high) — RdYlGn reversed
    "prospectivity": _lerp_cmap([
        (26, 150, 65, 255), (166, 217, 106, 255), (255, 255, 191, 255),
        (253, 174, 97, 255), (215, 25, 28, 255),
    ]),
    # NDVI: red(bare) → yellow → green(vegetation) — RdYlGn
    "ndvi": _lerp_cmap([
        (215, 25, 28, 255), (253, 174, 97, 255), (255, 255, 191, 255),
        (166, 217, 106, 255), (26, 150, 65, 255),
    ]),
    # Iron Oxide: yellow → orange → red — YlOrRd
    "iron_oxide": _lerp_cmap([
        (255, 255, 204, 255), (254, 204, 92, 255),
        (253, 141, 60, 255), (240, 59, 32, 255), (189, 0, 38, 255),
    ]),
    # Clay Mineral: yellow → orange → brown — YlOrBr
    "clay_mineral": _lerp_cmap([
        (255, 255, 212, 255), (254, 217, 142, 255),
        (254, 153, 41, 255), (204, 76, 2, 255), (102, 37, 6, 255),
    ]),
    # Hillshade: explicit black → white grayscale (ensures RGBA output with proper transparency)
    "hillshade": _lerp_cmap([(0, 0, 0, 255), (255, 255, 255, 255)]),
    # Structural Density: white → steel blue → dark navy — Blues
    "structural_density": _lerp_cmap([
        (247, 251, 255, 255), (198, 219, 239, 255),
        (107, 174, 214, 255), (33, 113, 181, 255), (8, 48, 107, 255),
    ]),
}


def _get_colormap(layer: str) -> dict | None:
    return _COLORMAPS.get(layer)


def _get_raster_range(path: str) -> tuple[float, float]:
    """Return (p2, p98) percentile range of raster values, cached per file."""
    if path in _stats_cache:
        return _stats_cache[path]
    with rasterio.open(path) as src:
        data = src.read(1, out_shape=(512, 512), masked=True, resampling=Resampling.nearest)
        valid = data.compressed()
        if valid.size == 0:
            return (0.0, 1.0)
        vmin = float(np.percentile(valid, 2))
        vmax = float(np.percentile(valid, 98))
        if vmax <= vmin:
            vmax = vmin + 1.0
    _stats_cache[path] = (vmin, vmax)
    return vmin, vmax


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


@router.get("/api/jobs/{job_id}/quality")
def get_quality(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return quality metrics saved after pipeline completion."""
    import json as _json
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    q_path = _output_dir(job) / "quality.json"
    if not q_path.exists():
        raise HTTPException(status_code=404, detail="Quality report not yet available")
    return _json.loads(q_path.read_text())


@router.get("/api/jobs/{job_id}/stats")
def get_layer_stats(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return p2/p98 raster range for each available layer."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    result = {}
    for layer, rel in LAYER_PATHS.items():
        p = _output_dir(job) / rel
        if p.exists():
            vmin, vmax = _get_raster_range(str(p))
            result[layer] = {"vmin": round(float(vmin), 4), "vmax": round(float(vmax), 4)}
    return result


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
        from rio_tiler.errors import TileOutsideBounds
    except ImportError:
        raise HTTPException(status_code=503, detail="rio-tiler not installed")

    try:
        with COGReader(str(tif_path)) as cog:
            img = cog.tile(x, y, z, tilesize=256)
    except TileOutsideBounds:
        return _empty_png()
    except Exception as exc:
        logger.warning("tile %s/%s/%s/%s/%s failed: %s", job_id, layer, z, x, y, exc)
        return _empty_png()

    # Rescale float32 → uint8 using global file range so tiles are consistent
    vmin, vmax = _get_raster_range(str(tif_path))
    img.rescale(in_range=[(vmin, vmax)])

    colormap = _get_colormap(layer)
    return Response(content=img.render(img_format="PNG", colormap=colormap), media_type="image/png")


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
    # Compute centroid in native CRS, then reproject to WGS84 for correct lon/lat
    centroids = gdf.geometry.centroid
    if gdf.crs and gdf.crs.to_epsg() != 4326:
        centroids_wgs84 = gpd.GeoSeries(centroids, crs=gdf.crs).to_crs(epsg=4326)
        gdf["lon"] = centroids_wgs84.x
        gdf["lat"] = centroids_wgs84.y
        gdf = gdf.to_crs(epsg=4326)
    else:
        gdf["lon"] = centroids.x
        gdf["lat"] = centroids.y
    return Response(content=gdf.to_json(), media_type="application/json")


@router.get("/api/jobs/{job_id}/download/report.pdf")
async def download_pdf(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_sse),
):
    """Stream the executive PDF report."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    pdf_path = _output_dir(job) / "report.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF report not yet generated")

    def _stream():
        with open(pdf_path, "rb") as f:
            yield f.read()

    safe_name = job.name.replace(" ", "_")
    return StreamingResponse(
        _stream(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_report.pdf"},
    )


@router.get("/api/jobs/{job_id}/download/{fmt}")
async def download_export(
    job_id: str,
    fmt: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_sse),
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
