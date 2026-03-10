"""Centralized NASA EarthData authentication via earthaccess."""
from __future__ import annotations
import logging
import os

logger = logging.getLogger(__name__)
_authenticated = False


def ensure_authenticated() -> None:
    """Authenticate with NASA EarthData using EARTHDATA_USERNAME/PASSWORD env vars."""
    global _authenticated
    if _authenticated:
        return
    username = os.environ.get("EARTHDATA_USERNAME")
    password = os.environ.get("EARTHDATA_PASSWORD")
    if not username or not password:
        raise RuntimeError(
            "NASA EarthData credentials not set. "
            "Set EARTHDATA_USERNAME and EARTHDATA_PASSWORD environment variables."
        )
    import earthaccess
    earthaccess.login(strategy="environment")
    _authenticated = True
    logger.info("NASA EarthData authenticated (user=%s)", username)
