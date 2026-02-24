from __future__ import annotations
import numpy as np
from skimage.feature import canny
from skimage.morphology import skeletonize
import geopandas as gpd
from shapely.geometry import LineString
import rasterio
from rasterio.transform import AffineTransformer


def detect_lineaments_array(
    image: np.ndarray,
    sigma: float = 2.0,
    low_threshold: float = 0.1,
    high_threshold: float = 0.3,
) -> np.ndarray:
    """Run Canny edge detection on a 2D array. Returns bool edge mask."""
    normalized = (image - image.min()) / ((image.max() - image.min()) + 1e-10)
    edges = canny(
        normalized.astype(np.float64),
        sigma=sigma,
        low_threshold=low_threshold,
        high_threshold=high_threshold,
    )
    return edges


def edges_to_geodataframe(
    edges: np.ndarray,
    transform: rasterio.transform.Affine,
    crs: str,
    min_length_px: int = 5,
) -> gpd.GeoDataFrame:
    """
    Convert edge pixels to LineString GeoDataFrame.
    Groups connected edge pixels into line segments.
    """
    from skimage.measure import label, regionprops

    skeleton = skeletonize(edges)
    labeled = label(skeleton)
    lines = []
    transformer = AffineTransformer(transform)

    for region in regionprops(labeled):
        coords = region.coords  # (row, col)
        if len(coords) < min_length_px:
            continue
        xy = [transformer.xy(r, c) for r, c in coords]
        if len(xy) >= 2:
            lines.append(LineString(xy))

    return gpd.GeoDataFrame(
        {"id": range(len(lines)), "geometry": lines},
        crs=crs,
    )
