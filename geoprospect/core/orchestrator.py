from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from rich.console import Console

from geoprospect.core.base import BaseProcessor, StageResult

console = Console()
logger = logging.getLogger(__name__)


class Orchestrator:
    """Runs pipeline stages with caching support."""

    def __init__(self, output_dir: Path, force: bool = False) -> None:
        self.output_dir = output_dir
        self.force = force
        self.results: dict[str, StageResult] = {}

    def run_stage(self, stage: BaseProcessor, **kwargs: Any) -> StageResult:
        """Run a stage, skipping if cached and force=False."""
        if not self.force and stage.is_cached():
            logger.info(f"[SKIP] {stage.stage_name} — cached outputs found")
            console.print(f"  [dim]~ {stage.stage_name} (cached)[/dim]")
            result = StageResult(stage_name=stage.stage_name, skipped=True)
            self.results[stage.stage_name] = result
            return result

        console.print(f"  [bold cyan]>> {stage.stage_name}[/bold cyan]")
        result = stage.process(**kwargs)
        self.results[stage.stage_name] = result
        console.print(f"  [green]+ {stage.stage_name}[/green]")
        return result

    def get_result(self, stage_name: str) -> StageResult | None:
        return self.results.get(stage_name)
