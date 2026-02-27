from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import geopandas as gpd
from shapely.geometry import shape
import rasterio
from rasterio import features
from rasterio.transform import Affine
from rasterio.warp import transform as warp_transform
from scipy.ndimage import label
from geoprospect.core.base import BaseProcessor, StageResult

logger = logging.getLogger(__name__)


def cluster_high_score_pixels(
    score: np.ndarray,
    threshold: float,
) -> np.ndarray:
    """Label contiguous regions above threshold. Returns integer label array."""
    binary = score >= threshold
    labeled, _ = label(binary)
    return labeled


def rank_targets(
    score: np.ndarray,
    transform: Affine,
    crs: str,
    top_n: int,
    min_area_ha: float,
    threshold: float = 0.5,
) -> gpd.GeoDataFrame:
    """
    Find, score and rank exploration targets.
    Returns GeoDataFrame sorted by score_mean descending.
    threshold: minimum score to include a pixel in a cluster.
    """
    labeled = cluster_high_score_pixels(score, threshold=threshold)
    pixel_area_m2 = abs(transform.a * transform.e)
    pixel_area_ha = pixel_area_m2 / 10_000.0

    records = []
    for cluster_id in range(1, labeled.max() + 1):
        mask = labeled == cluster_id
        n_pixels = mask.sum()
        area_ha = n_pixels * pixel_area_ha
        if area_ha < min_area_ha:
            continue
        cluster_scores = score[mask]
        shapes = list(features.shapes(
            mask.astype(np.uint8), mask=mask, transform=transform
        ))
        if not shapes:
            continue
        geom = shape(shapes[0][0])
        centroid = geom.centroid
        records.append({
            "cluster_id": cluster_id,
            "score_mean": float(cluster_scores.mean()),
            "score_max": float(cluster_scores.max()),
            "area_ha": float(area_ha),
            "n_pixels": int(n_pixels),
            "x_centroid": centroid.x,
            "y_centroid": centroid.y,
            "geometry": geom,
        })

    if not records:
        return gpd.GeoDataFrame(
            columns=["rank", "score_mean", "score_max", "area_ha", "geometry"], crs=crs
        )

    gdf = gpd.GeoDataFrame(records, crs=crs)
    gdf = gdf.sort_values("score_mean", ascending=False).head(top_n).reset_index(drop=True)
    gdf["rank"] = gdf.index + 1
    return gdf


def sample_index_values(
    index_paths: dict[str, Path],
    points: list[tuple[float, float]],
    src_crs,
) -> dict[str, list[float]]:
    """
    Sample each index raster at the given points (in src_crs coordinates).
    Returns {layer_name: [value_per_point]}.
    Missing/unreadable files are silently skipped.
    """
    result: dict[str, list[float]] = {}
    for name, path in index_paths.items():
        if not path or not Path(path).exists():
            continue
        try:
            with rasterio.open(str(path)) as src:
                if src.crs and src_crs and src.crs != src_crs:
                    xs = [p[0] for p in points]
                    ys = [p[1] for p in points]
                    xs, ys = warp_transform(src_crs, src.crs, xs, ys)
                    pts = list(zip(xs, ys))
                else:
                    pts = points
                vals = [v[0] for v in src.sample(pts)]
                result[name] = [float(v) for v in vals]
        except Exception as e:
            logger.warning(f"Could not sample {name}: {e}")
    return result


class RankingStage(BaseProcessor):
    """Clusters prospectivity raster and produces ranked target polygons."""

    stage_name = "ranking"

    def __init__(
        self,
        output_dir: Path,
        prospectivity_path: Path,
        config,
        indices_dir=None,
        structural_dir=None,
    ) -> None:
        super().__init__(output_dir)
        self.prospectivity_path = prospectivity_path
        self.config = config  # AppConfig
        self.indices_dir = indices_dir
        self.structural_dir = structural_dir

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "targets.gpkg",
            self.output_dir / "ranking.csv",
        ]

    def process(self, **kwargs) -> StageResult:
        with rasterio.open(self.prospectivity_path) as src:
            score = src.read(1).astype(np.float32)
            transform = src.transform
            crs = src.crs.to_string()

        gdf = rank_targets(
            score=score,
            transform=transform,
            crs=crs,
            top_n=self.config.ranking.top_n,
            min_area_ha=self.config.ranking.min_area_ha,
            threshold=self.config.prospectivity.score_threshold,
        )

        # Sample per-index values at each target centroid
        if len(gdf) > 0 and (self.indices_dir or self.structural_dir):
            index_paths = {}
            if self.indices_dir:
                index_paths["iron_oxide"] = Path(self.indices_dir) / "iron_oxide.tif"
                index_paths["clay_mineral"] = Path(self.indices_dir) / "clay_mineral.tif"
                index_paths["ndvi"] = Path(self.indices_dir) / "ndvi.tif"
            if self.structural_dir:
                index_paths["structural_density"] = Path(self.structural_dir) / "structural_density.tif"
            centroids = gdf.geometry.centroid
            points_utm = [(c.x, c.y) for c in centroids]
            scores = sample_index_values(index_paths, points_utm, src_crs=gdf.crs)
            for col, vals in scores.items():
                if len(vals) == len(gdf):
                    gdf[col] = vals

        targets_path = self.output_dir / "targets.gpkg"
        gdf.to_file(targets_path, driver="GPKG")

        csv_path = self.output_dir / "ranking.csv"
        gdf.drop(columns=["geometry"]).to_csv(csv_path, index=False)

        logger.info(f"Ranking complete: {len(gdf)} targets identified")
        return StageResult(
            stage_name=self.stage_name,
            output_paths={"targets": targets_path, "ranking_csv": csv_path},
            metadata={"target_count": len(gdf)},
        )
