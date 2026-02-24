from pathlib import Path
from unittest.mock import MagicMock

from geoprospect.core.base import StageResult
from geoprospect.core.orchestrator import Orchestrator


def test_orchestrator_skips_cached_stage(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=False)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = True
    result = orch.run_stage(mock_stage)
    assert result.skipped is True
    mock_stage.process.assert_not_called()


def test_orchestrator_runs_uncached_stage(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=False)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = False
    mock_stage.process.return_value = StageResult(stage_name="test_stage")
    result = orch.run_stage(mock_stage)
    assert result.skipped is False
    mock_stage.process.assert_called_once()


def test_orchestrator_force_reruns_cached(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=True)
    mock_stage = MagicMock()
    mock_stage.stage_name = "test_stage"
    mock_stage.is_cached.return_value = True
    mock_stage.process.return_value = StageResult(stage_name="test_stage")
    result = orch.run_stage(mock_stage)
    assert result.skipped is False
    mock_stage.process.assert_called_once()


def test_orchestrator_stores_results(tmp_path):
    orch = Orchestrator(output_dir=tmp_path, force=False)
    mock_stage = MagicMock()
    mock_stage.stage_name = "my_stage"
    mock_stage.is_cached.return_value = False
    expected = StageResult(stage_name="my_stage", metadata={"x": 1})
    mock_stage.process.return_value = expected
    orch.run_stage(mock_stage)
    assert orch.get_result("my_stage") is expected
