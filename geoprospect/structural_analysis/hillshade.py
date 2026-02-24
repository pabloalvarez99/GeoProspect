import numpy as np


def compute_hillshade(
    dem: np.ndarray,
    azimuth: float = 315.0,
    altitude: float = 45.0,
    cell_size: float = 30.0,
) -> np.ndarray:
    """
    Compute hillshade from DEM array.
    azimuth: sun azimuth in degrees (0=N, 90=E)
    altitude: sun elevation angle in degrees
    cell_size: pixel size in metres
    Returns float32 array [0, 255].
    """
    dem = dem.astype(np.float32)
    az_rad = np.radians(360.0 - azimuth + 90.0)
    alt_rad = np.radians(altitude)

    dy, dx = np.gradient(dem, cell_size, cell_size)
    slope = np.arctan(np.sqrt(dx**2 + dy**2))
    aspect = np.arctan2(-dy, dx)

    shade = (
        np.cos(alt_rad) * np.cos(slope)
        + np.sin(alt_rad) * np.sin(slope) * np.cos(az_rad - aspect)
    )
    shade = np.clip(shade * 255.0, 0.0, 255.0)
    return shade.astype(np.float32)


def compute_multidirectional_hillshade(
    dem: np.ndarray,
    azimuths: list[float],
    altitude: float = 45.0,
    cell_size: float = 30.0,
) -> np.ndarray:
    """Average hillshade from multiple azimuths to enhance lineament visibility.
    Computes incrementally to avoid holding all shade arrays in memory at once.
    """
    n = len(azimuths)
    result: np.ndarray | None = None
    for az in azimuths:
        shade = compute_hillshade(dem, az, altitude, cell_size)
        if result is None:
            result = shade / n
        else:
            result += shade / n
    return result.astype(np.float32) if result is not None else np.zeros_like(dem, dtype=np.float32)
