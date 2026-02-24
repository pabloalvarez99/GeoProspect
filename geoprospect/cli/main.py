from __future__ import annotations
import logging
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.logging import RichHandler

app = typer.Typer(name="geo-prospect", help="GeoProspect – Industrial Exploration Intelligence Tool")
console = Console()

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)


def _load_cfg(config: Path):
    from geoprospect.config.loader import load_config
    return load_config(config)


@app.command()
def download(
    tile: str = typer.Option(..., help="Sentinel-2 tile ID, e.g. 19JCH"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD"),
    output_dir: Path = typer.Option(Path("data/raw"), help="Output directory"),
):
    """Download Sentinel-2 bands and DEM for a tile/date."""
    from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader
    console.print(f"[bold]Downloading Sentinel-2 tile {tile} for {date}[/bold]")
    dl = Sentinel2Downloader(output_dir=output_dir, tile=tile, date=date)
    paths = dl.download_all_bands()
    for band, path in paths.items():
        console.print(f"  [green]✓[/green] {band} → {path}")


@app.command()
def run(
    config: Path = typer.Option(Path("config/default.yaml"), help="Path to config.yaml"),
    from_stage: Optional[str] = typer.Option(None, help="Resume from this stage"),
    force: bool = typer.Option(False, help="Force re-run all stages"),
):
    """Run the full prospectivity pipeline."""
    cfg = _load_cfg(config)
    console.print(f"[bold cyan]GeoProspect Pipeline — {cfg.project.name}[/bold cyan]")
    _run_pipeline(cfg, from_stage=from_stage, force=force)


def _run_pipeline(cfg, from_stage: str | None = None, force: bool = False):
    from geoprospect.core.orchestrator import Orchestrator
    from geoprospect.spectral_indices.index_stage import SpectralIndexStage
    from geoprospect.structural_analysis.structural_stage import StructuralAnalysisStage
    from geoprospect.prospectivity.model import ProspectivityStage
    from geoprospect.ranking.engine import RankingStage

    out = Path(cfg.export.output_dir)
    orch = Orchestrator(output_dir=out, force=force)

    raw_dir = Path("data/raw")
    interim_dir = Path("data/interim")
    interim_dir.mkdir(parents=True, exist_ok=True)
    band_stack_path = interim_dir / "bands_stack.tif"
    dem_path = raw_dir / "dem" / "dem_merged.tif"
    indices_dir = out / "indices"
    structural_dir = out / "structural"

    skip_until = from_stage
    skipping = skip_until is not None

    if not skipping or skip_until == "spectral_indices":
        skipping = False
        orch.run_stage(SpectralIndexStage(output_dir=indices_dir, band_stack_path=band_stack_path))

    if not skipping or skip_until == "structural_analysis":
        skipping = False
        orch.run_stage(StructuralAnalysisStage(
            output_dir=structural_dir, dem_path=dem_path, config=cfg.structural
        ))

    if not skipping or skip_until == "prospectivity":
        skipping = False
        orch.run_stage(ProspectivityStage(
            output_dir=out, indices_dir=indices_dir, structural_dir=structural_dir, config=cfg
        ))

    if not skipping or skip_until == "ranking":
        skipping = False
        orch.run_stage(RankingStage(
            output_dir=out, prospectivity_path=out / "prospectivity.tif", config=cfg
        ))

    console.print("\n[bold green]Pipeline complete.[/bold green]")


@app.command()
def export(
    config: Path = typer.Option(Path("config/default.yaml")),
    format: list[str] = typer.Option(["qgis", "datamine"], help="Export formats"),
):
    """Export results to specified formats."""
    cfg = _load_cfg(config)
    _run_exports(cfg, formats=format)


def _run_exports(cfg, formats: list[str]):
    import geopandas as gpd
    from geoprospect.export.qgis import QGISExporter
    from geoprospect.export.leapfrog import LeapfrogExporter
    from geoprospect.export.datamine import DatamineExporter
    from geoprospect.export.vulcan import VulcanExporter
    from geoprospect.export.excel import ExcelExporter

    out = Path(cfg.export.output_dir)
    targets_path = out / "targets.gpkg"
    if not targets_path.exists():
        console.print("[red]targets.gpkg not found. Run pipeline first.[/red]")
        raise typer.Exit(1)

    targets = gpd.read_file(targets_path)
    export_base = out / "export"

    exporter_map = {
        "qgis": QGISExporter,
        "leapfrog": LeapfrogExporter,
        "datamine": DatamineExporter,
        "vulcan": VulcanExporter,
        "excel": ExcelExporter,
    }

    for fmt in formats:
        if fmt not in exporter_map:
            console.print(f"[yellow]Unknown format: {fmt}[/yellow]")
            continue
        exp = exporter_map[fmt](output_dir=export_base / fmt)
        files = exp.export(
            targets=targets,
            prospectivity_path=out / "prospectivity.tif",
            lineaments_path=out / "structural" / "lineaments.gpkg",
        )
        console.print(f"[green]✓ {fmt}[/green]: {len(files)} files exported")


@app.command()
def report(
    config: Path = typer.Option(Path("config/default.yaml")),
):
    """Generate executive PDF report."""
    cfg = _load_cfg(config)
    import geopandas as gpd
    from geoprospect.reporting.pdf_report import build_executive_report

    out = Path(cfg.export.output_dir)
    targets = gpd.read_file(out / "targets.gpkg")
    report_path = out / "report" / f"{cfg.project.name}_Report.pdf"
    build_executive_report(
        output_path=report_path,
        project_name=cfg.project.name,
        targets=targets,
        stats={
            "targets_found": len(targets),
            "top_score": float(targets["score_mean"].max()) if len(targets) else 0,
        },
        logo_path=cfg.reporting.logo_path,
    )
    console.print(f"[bold green]Report saved to {report_path}[/bold green]")


@app.command()
def status(
    config: Path = typer.Option(Path("config/default.yaml")),
):
    """Show which pipeline stages have completed outputs."""
    cfg = _load_cfg(config)
    out = Path(cfg.export.output_dir)
    checks = {
        "Band stack": Path("data/interim/bands_stack.tif"),
        "NDVI": out / "indices/ndvi.tif",
        "Iron Oxide": out / "indices/iron_oxide.tif",
        "Clay Mineral": out / "indices/clay_mineral.tif",
        "Hillshade": out / "structural/hillshade.tif",
        "Lineaments": out / "structural/lineaments.gpkg",
        "Struct. Density": out / "structural/structural_density.tif",
        "Prospectivity": out / "prospectivity.tif",
        "Targets": out / "targets.gpkg",
        "Ranking CSV": out / "ranking.csv",
    }
    console.print("\n[bold]Pipeline Status[/bold]")
    for name, path in checks.items():
        icon = "[green]✓[/green]" if path.exists() else "[red]✗[/red]"
        console.print(f"  {icon} {name}")


if __name__ == "__main__":
    app()
