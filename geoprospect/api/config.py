from __future__ import annotations
import os
from pathlib import Path

DATA_DIR: Path = Path(os.environ.get("GEOPROSPECT_DATA_DIR", "/data/jobs"))
