import numpy as np


def compute_clay_mineral(b11: np.ndarray, b12: np.ndarray) -> np.ndarray:
    """Clay Mineral Ratio = B11 / B12 (SWIR1/SWIR2). Higher = more clay/alunite."""
    b11 = b11.astype(np.float32)
    b12 = b12.astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(b12 == 0, 0.0, b11 / b12)
    return result.astype(np.float32)
