"""AlOH (alunite/kaolinite) index from ASTER SWIR bands."""
import numpy as np


def compute_aloh(band5: np.ndarray, band6: np.ndarray) -> np.ndarray:
    """Al-OH index: ASTER B5/B6.

    Detects Al-OH bearing minerals: alunite, kaolinite, sericite, muscovite.
    High ratio = strong Al-OH absorption at 2185nm relative to 2205nm.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(band6 > 0, band5 / band6, 0.0)
    return ratio.astype(np.float32)
