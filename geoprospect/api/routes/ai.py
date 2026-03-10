"""AI Assistant endpoints — contextual chat and target interpretation powered by Claude."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user
from geoprospect.api.models import Job, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/jobs", tags=["ai"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _output_dir(job: Job) -> Path:
    return Path(job.data_dir) / "outputs"


def _to_python(v: Any) -> Any:
    """Convert numpy/pandas scalar to a native Python type for JSON serialization."""
    if hasattr(v, "item"):  # numpy scalar (int64, float64, etc.)
        return v.item()
    return v


def _require_anthropic():
    """Return Anthropic client or raise 503 if key is not configured."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise HTTPException(
            status_code=503,
            detail="ANTHROPIC_API_KEY no configurada. Configura la variable de entorno para usar el asistente IA.",
        )
    try:
        import anthropic
        return anthropic.Anthropic(api_key=key)
    except ImportError:
        raise HTTPException(status_code=503, detail="anthropic SDK no instalado")


def _build_job_context(job: Job) -> str:
    """Build geological context string from job data to inject into Claude's system prompt."""
    import geopandas as gpd

    # --- Job metadata ---
    cfg: dict[str, Any] = {}
    if job.config:
        try:
            cfg = json.loads(job.config)
        except Exception:
            pass

    project_name = cfg.get("project", {}).get("name", job.name)
    tile = cfg.get("sentinel2", {}).get("tile", "—")
    date = cfg.get("sentinel2", {}).get("date", "—")
    crs = cfg.get("project", {}).get("crs", "EPSG:32719")
    ndvi_t = cfg.get("spectral_indices", {}).get("ndvi_vegetation_threshold", 0.3)
    weights = cfg.get("prospectivity", {}).get("weights", {})
    w_iron = weights.get("iron_oxide", "—")
    w_clay = weights.get("clay_mineral", "—")
    w_str = weights.get("structural_density", "—")
    score_t = cfg.get("prospectivity", {}).get("score_threshold", 0.65)
    bbox = cfg.get("aoi", {}).get("bbox", None)

    lines = [
        f"JOB: {project_name}  |  TILE Sentinel-2: {tile}  |  FECHA: {date}  |  CRS: {crs}",
        f"AOI bbox (WGS84): {bbox}" if bbox else "",
        f"Umbral NDVI (vegetación): {ndvi_t}  |  Umbral score: {score_t}",
        f"Pesos prospectividad — Óxido Fe: {w_iron}  |  Arcilla-mineral: {w_clay}  |  Densidad estructural: {w_str}",
    ]

    # --- Targets ---
    gpkg = _output_dir(job) / "targets.gpkg"
    target_lines = []
    if gpkg.exists():
        try:
            gdf = gpd.read_file(gpkg)
            # Compute centroid in native (projected) CRS, then convert coordinates to WGS84
            centroids = gdf.geometry.centroid
            if gdf.crs and gdf.crs.to_epsg() != 4326:
                centroids_wgs84 = gpd.GeoSeries(centroids, crs=gdf.crs).to_crs(epsg=4326)
                gdf["lon"] = centroids_wgs84.x
                gdf["lat"] = centroids_wgs84.y
                gdf = gdf.to_crs(epsg=4326)
            else:
                gdf["lon"] = centroids.x
                gdf["lat"] = centroids.y

            for _, row in gdf.iterrows():
                parts = [
                    f"  Cluster {int(row.get('cluster_id', row.get('rank', '?')))}:",
                    f"score_medio={row.get('score_mean', row.get('score', '?')):.3f}",
                    f"score_max={row.get('score_max', '?'):.3f}" if 'score_max' in row else "",
                    f"área={row.get('area_ha', '?'):.2f} ha",
                    f"lat={row['lat']:.4f}° lon={row['lon']:.4f}°",
                ]
                # Optional spectral index columns
                for col in ("iron_oxide_mean", "clay_mineral_mean", "ndvi_mean", "structural_density_mean"):
                    if col in row and row[col] is not None:
                        label = col.replace("_mean", "").replace("_", " ")
                        parts.append(f"{label}={row[col]:.3f}")
                target_lines.append("  ".join(p for p in parts if p))

        except Exception as exc:
            logger.warning("No se pudo leer targets.gpkg: %s", exc)
            target_lines.append("  (datos de targets no disponibles)")
    else:
        target_lines.append("  (targets.gpkg aún no generado)")

    targets_block = "\n".join(target_lines) if target_lines else "  (sin targets)"

    return "\n".join(l for l in lines if l) + f"\n\nTARGETS ENCONTRADOS:\n{targets_block}"


_SYSTEM_PROMPT = """\
Eres un asistente especializado en exploración minera y teledetección satelital. \
Trabajas con geólogos de la Región de Coquimbo, Chile — especialmente en la \
franja metalogénica andina costera, que incluye depósitos de tipo Fe-Cu, \
IOCG (Iron Oxide Copper-Gold), skarns y pórfidos de Cu-Au.

Tienes acceso a los resultados cuantitativos de un análisis de prospectividad \
geoespacial realizado con imágenes Sentinel-2 y DEM SRTM. El análisis combina \
índices espectrales (Óxido de Hierro, Arcilla-Mineral, NDVI) con densidad de \
lineamientos estructurales para producir un score de prospectividad por píxel.

DATOS DEL ANÁLISIS ACTUAL:
{job_context}

INSTRUCCIONES:
- Responde en español, con terminología geológica precisa pero accesible.
- Interpreta los scores y firmas espectrales en términos de posible mineralización.
- Cuando el contexto lo permita, menciona unidades geológicas o estilos de \
  mineralización típicos de la Región de Coquimbo.
- Si no tienes información suficiente para responder con rigor, dilo claramente.
- Sé conciso pero completo. Estructura tus respuestas con secciones cuando sea útil.
"""

_INTERPRET_PROMPT = """\
Genera una ficha de interpretación geológica para el siguiente target de exploración. \
Responde en español con 3-5 oraciones. Estructura: (1) descripción del score y \
firma espectral, (2) hipótesis de mineralización, (3) prioridad de seguimiento.

DATOS DEL TARGET:
{target_data}

CONTEXTO DEL JOB:
{job_context}
"""

_REPORT_PROMPT = """\
Eres un experto en exploración minera en la Región de Coquimbo, Chile. \
Genera un informe técnico-geológico profesional basado en los resultados del análisis de prospectividad.

El informe debe tener las siguientes secciones:

## 1. Resumen Ejecutivo
Síntesis de 2-3 párrafos sobre los resultados, targets identificados y recomendaciones clave.

## 2. Metodología
Descripción del análisis realizado (Sentinel-2, índices espectrales, análisis estructural, scoring de prospectividad).

## 3. Resultados — Targets de Exploración
Para cada target identificado, incluye:
- Coordenadas y área
- Score de prospectividad e índices espectrales dominantes
- Hipótesis de mineralización (tipo de depósito, estilo)
- Nivel de prioridad (Alta / Media / Baja)

## 4. Interpretación Geológica Regional
Contexto metalogénico de la Región de Coquimbo. Correlación con unidades geológicas conocidas, \
sistemas de fallas y targets históricos de la zona.

## 5. Recomendaciones y Próximos Pasos
Trabajos de terreno sugeridos, orden de visita, estudios complementarios \
(geoquímica, magnetometría, muestreo), y áreas de seguimiento.

DATOS DEL ANÁLISIS:
{job_context}

Genera el informe completo con terminología geológica precisa y profesional. \
Usa formato Markdown con headers (##), listas y énfasis donde corresponda.
"""

# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/{job_id}/ai/status")
def ai_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return whether AI features are available for this job."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)
    api_key_set = bool(os.getenv("ANTHROPIC_API_KEY", ""))
    targets_ready = (_output_dir(job) / "targets.gpkg").exists()
    return {
        "available": api_key_set,
        "targets_ready": targets_ready,
        "message": None if api_key_set else "ANTHROPIC_API_KEY no configurada",
    }


@router.post("/{job_id}/chat")
def job_chat(
    job_id: str,
    body: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream a Claude response for a contextual chat message about job results."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)

    client = _require_anthropic()
    job_context = _build_job_context(job)
    system = _SYSTEM_PROMPT.format(job_context=job_context)

    messages = [{"role": m.role, "content": m.content} for m in body.messages]

    def generate():
        import anthropic
        try:
            with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                system=system,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    # Send as SSE data
                    yield f"data: {json.dumps({'text': text})}\n\n"
            yield "data: [DONE]\n\n"
        except anthropic.APIError as exc:
            logger.error("Claude API error: %s", exc)
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering on Railway
        },
    )


@router.post("/{job_id}/targets/{cluster_id}/interpret")
def interpret_target(
    job_id: str,
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate a one-shot geological interpretation card for a specific target."""
    import geopandas as gpd

    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)

    client = _require_anthropic()
    gpkg = _output_dir(job) / "targets.gpkg"
    if not gpkg.exists():
        raise HTTPException(status_code=404, detail="targets.gpkg no disponible")

    gdf = gpd.read_file(gpkg)
    centroids = gdf.geometry.centroid
    if gdf.crs and gdf.crs.to_epsg() != 4326:
        centroids_wgs84 = gpd.GeoSeries(centroids, crs=gdf.crs).to_crs(epsg=4326)
        gdf["lon"] = centroids_wgs84.x
        gdf["lat"] = centroids_wgs84.y
        gdf = gdf.to_crs(epsg=4326)
    else:
        gdf["lon"] = centroids.x
        gdf["lat"] = centroids.y

    # Find the target row
    id_col = next((c for c in ("cluster_id", "rank") if c in gdf.columns), None)
    if id_col is None:
        raise HTTPException(status_code=422, detail="No se encontró columna cluster_id o rank")

    matches = gdf[gdf[id_col] == cluster_id]
    if matches.empty:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} no encontrado")

    row = matches.iloc[0]
    target_parts = [
        f"Cluster ID: {cluster_id}",
        f"Score medio: {row.get('score_mean', row.get('score', '?')):.3f}",
        f"Área: {row.get('area_ha', '?'):.2f} ha",
        f"Coordenadas: lat={row['lat']:.4f}° lon={row['lon']:.4f}°",
    ]
    for col in ("iron_oxide_mean", "clay_mineral_mean", "ndvi_mean", "structural_density_mean"):
        if col in row and row[col] is not None:
            label = col.replace("_mean", "").replace("_", " ")
            target_parts.append(f"{label}: {row[col]:.3f}")

    target_data = "\n".join(target_parts)
    job_context = _build_job_context(job)
    prompt = _INTERPRET_PROMPT.format(target_data=target_data, job_context=job_context)

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",  # fast + cheap for one-shot cards
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    interpretation = message.content[0].text

    return {
        "cluster_id": cluster_id,
        "interpretation": interpretation,
        "target_data": {k: _to_python(v) for k, v in dict(row.drop("geometry")).items()},
    }


@router.post("/{job_id}/report")
def generate_report(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream a full geological prospecting report as Markdown, powered by Claude Sonnet."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404)

    client = _require_anthropic()
    job_context = _build_job_context(job)
    prompt = _REPORT_PROMPT.format(job_context=job_context)

    def generate():
        import anthropic
        try:
            with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                for text in stream.text_stream:
                    yield f"data: {json.dumps({'text': text})}\n\n"
            yield "data: [DONE]\n\n"
        except anthropic.APIError as exc:
            logger.error("Claude API error in report generation: %s", exc)
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering on Railway
        },
    )
