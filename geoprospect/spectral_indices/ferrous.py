"""Ferrous iron index from Landsat NIR and SWIR bands."""
import numpy as np

def compute_ferrous(nir: np.ndarray, swir1: np.ndarray) -> np.ndarray:
    """Ferrous iron index: NIR/SWIR1 (Landsat B5/B6).

    Detects ferrous iron minerals: pyrite, chlorite, biotite, amphibole.
    High values indicate ferrous iron content.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(swir1 > 0, nir / swir1, 0.0)
    return ratio.astype(np.float32)
