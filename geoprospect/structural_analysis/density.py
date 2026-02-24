import numpy as np
from scipy.ndimage import gaussian_filter


def compute_lineament_density(
    edge_mask: np.ndarray,
    bandwidth_px: float = 15.0,
) -> np.ndarray:
    """
    Estimate structural density via Gaussian KDE on edge pixels.
    bandwidth_px: sigma in pixels (convert metres / cell_size externally).
    Returns float32 density raster normalised to [0, 1].
    """
    edge_float = edge_mask.astype(np.float32)
    density = gaussian_filter(edge_float, sigma=bandwidth_px)
    max_val = density.max()
    if max_val > 0:
        density = density / max_val
    return density.astype(np.float32)
