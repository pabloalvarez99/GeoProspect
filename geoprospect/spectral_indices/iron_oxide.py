import numpy as np


def compute_iron_oxide(b04: np.ndarray, b02: np.ndarray) -> np.ndarray:
    """Iron Oxide Ratio = B04 / B02. Higher = more iron oxides."""
    b04 = b04.astype(np.float32)
    b02 = b02.astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(b02 == 0, 0.0, b04 / b02)
    return result.astype(np.float32)
