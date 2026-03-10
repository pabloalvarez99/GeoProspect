"""Hydroxyl/clay mineral index from Landsat SWIR bands."""
import numpy as np

def compute_hydroxyl(swir1: np.ndarray, swir2: np.ndarray) -> np.ndarray:
    """Hydroxyl index: SWIR1/SWIR2 (Landsat B6/B7).

    Sensitive to OH-bearing minerals: kaolinite, alunite, sericite, muscovite.
    High values indicate strong Al-OH absorption at 2200nm.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(swir2 > 0, swir1 / swir2, 0.0)
    return ratio.astype(np.float32)
