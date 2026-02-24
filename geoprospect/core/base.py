from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class StageResult:
    """Result produced by a pipeline stage."""

    stage_name: str
    output_paths: dict[str, Path] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    skipped: bool = False


class BaseProcessor(ABC):
    """Abstract base for all pipeline stages."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def stage_name(self) -> str:
        """Unique identifier for this stage."""
        ...

    @abstractmethod
    def expected_outputs(self) -> list[Path]:
        """List of files this stage produces."""
        ...

    @abstractmethod
    def process(self, **kwargs: Any) -> StageResult:
        """Execute this stage and return result."""
        ...

    def is_cached(self) -> bool:
        """Return True if all expected outputs exist on disk."""
        return all(p.exists() for p in self.expected_outputs())


class BaseExporter(ABC):
    """Abstract base for all exporters."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def format_name(self) -> str:
        """Exporter identifier (e.g. 'qgis', 'datamine')."""
        ...

    @abstractmethod
    def export(self, **kwargs: Any) -> list[Path]:
        """Run export and return list of created files."""
        ...
