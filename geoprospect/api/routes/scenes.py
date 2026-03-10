"""Scene search — queries Element84 STAC to list available Sentinel-2 scenes."""
from __future__ import annotations

import logging
import re

import requests
from fastapi import APIRouter, Depends, HTTPException, Query

from geoprospect.api.deps import get_current_user
from geoprospect.api.models import User

logger = logging.getLogger(__name__)
router = APIRouter(tags=["scenes"])

_STAC_URL = "https://earth-search.aws.element84.com/v1/search"


@router.get("/api/scenes")
def search_scenes(
    bbox: str = Query(..., description="lon_min,lat_min,lon_max,lat_max"),
    date_from: str = Query(..., description="YYYY-MM-DD"),
    date_to: str = Query(..., description="YYYY-MM-DD"),
    cloud_max: float = Query(30.0, ge=0.0, le=100.0),
    _: User = Depends(get_current_user),
):
    """Return available Sentinel-2 L2A scenes sorted by cloud cover (ascending)."""
    try:
        parts = [float(x) for x in bbox.split(",")]
        if len(parts) != 4:
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=400, detail="bbox must be lon_min,lat_min,lon_max,lat_max")

    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": parts,
        "datetime": f"{date_from}/{date_to}",
        "query": {"eo:cloud_cover": {"lt": cloud_max}},
        "limit": 100,
        "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
    }
    try:
        resp = requests.post(_STAC_URL, json=payload, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"STAC catalog unavailable: {exc}")

    items = resp.json().get("features", [])
    seen: set[tuple[str, str]] = set()
    results = []

    for item in items:
        props = item.get("properties", {})

        # Extract tile: prefer s2:mgrs_tile, else parse item id
        tile: str = props.get("s2:mgrs_tile", "")
        if not tile:
            for part in item.get("id", "").split("_"):
                candidate = re.sub(r"^T", "", part)  # strip leading T
                if re.match(r"^\d{2}[A-Z]{3}$", candidate):
                    tile = candidate
                    break
        if not tile:
            continue

        date: str = (props.get("datetime") or "")[:10]
        if not date:
            continue

        cloud = round(float(props.get("eo:cloud_cover", 0.0)), 1)

        key = (tile, date)
        if key in seen:
            continue
        seen.add(key)
        results.append({"tile": tile, "date": date, "cloud_cover": cloud})

    return sorted(results, key=lambda x: x["cloud_cover"])[:20]
