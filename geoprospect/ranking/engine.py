from __future__ import annotations
import logging
from pathlib import Path
import numpy as np
import geopandas as gpd
from shapely.geometry import shape
from rasterio import features
from rasterio.transform import Affine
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


class RankingStage(BaseProcessor):
    """Clusters prospectivity raster and produces ranked target polygons."""

    stage_name = "ranking"

    def __init__(self, output_dir: Path, prospectivity_path: Path, config) -> None:
        super().__init__(output_dir)
        self.prospectivity_path = prospectivity_path
        self.config = config  # AppConfig

    def expected_outputs(self) -> list[Path]:
        return [
            self.output_dir / "targets.gpkg",
            self.output_dir / "ranking.csv",
        ]

    def process(self, **kwargs) -> StageResult:
        import rasterio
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
        )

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
