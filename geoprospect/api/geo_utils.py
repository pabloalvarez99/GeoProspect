"""Shared GeoDataFrame utilities."""
from __future__ import annotations
import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import geopandas as gpd


def add_wgs84_centroids(gdf: "gpd.GeoDataFrame") -> "gpd.GeoDataFrame":
    """Add lon/lat columns computed via UTM centroid to avoid geographic-CRS warnings.

    Reprojects to the appropriate UTM zone, computes centroids there (accurate),
    then converts coordinate values to WGS84 and returns the GDF in WGS84.
    """
    import geopandas as _gpd

    if gdf.crs is None:
        gdf = gdf.set_crs(epsg=4326)

    bounds = gdf.total_bounds  # [minx, miny, maxx, maxy]
    if gdf.crs.is_geographic:
        lon_c = (bounds[0] + bounds[2]) / 2
        lat_c = (bounds[1] + bounds[3]) / 2
    else:
        centre = _gpd.GeoSeries.from_xy(
            [(bounds[0] + bounds[2]) / 2],
            [(bounds[1] + bounds[3]) / 2],
            crs=gdf.crs,
        ).to_crs(epsg=4326)
        lon_c = centre.x.iloc[0]
        lat_c = centre.y.iloc[0]

    zone = int(math.floor((lon_c + 180) / 6)) + 1
    epsg_utm = (32600 if lat_c >= 0 else 32700) + zone
    gdf_proj = gdf.to_crs(epsg=epsg_utm)
    centroids_wgs84 = _gpd.GeoSeries(gdf_proj.geometry.centroid, crs=epsg_utm).to_crs(epsg=4326)
    gdf = gdf_proj.to_crs(epsg=4326)
    gdf["lon"] = centroids_wgs84.x
    gdf["lat"] = centroids_wgs84.y
    return gdf
