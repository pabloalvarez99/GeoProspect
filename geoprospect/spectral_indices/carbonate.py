"""Carbonate index from ASTER TIR bands."""
import numpy as np


def compute_carbonate(band13: np.ndarray, band14: np.ndarray) -> np.ndarray:
    """Carbonate index: ASTER B13/B14.

    Detects carbonate rocks: limestone, marble, skarn (contact metasomatism).
    Important for IOCG and skarn deposit identification in Coquimbo belt.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(band14 > 0, band13 / band14, 0.0)
    return ratio.astype(np.float32)
