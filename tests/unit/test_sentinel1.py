from unittest.mock import patch, MagicMock
import sys
from geoprospect.ingestion.sentinel1_fetcher import Sentinel1Fetcher


def test_sentinel1_init(tmp_path):
    f = Sentinel1Fetcher(tmp_path)
    assert f.output_dir == tmp_path


def test_sentinel1_returns_empty_on_stac_failure(tmp_path):
    f = Sentinel1Fetcher(tmp_path)
    mock_client = MagicMock()
    mock_client.open.side_effect = Exception("STAC down")
    mock_module = MagicMock()
    mock_module.Client = mock_client
    with patch.dict(sys.modules, {"pystac_client": mock_module}):
        result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert result == {}


def test_sentinel1_returns_cached(tmp_path):
    (tmp_path / "VV.tif").touch()
    (tmp_path / "VH.tif").touch()
    f = Sentinel1Fetcher(tmp_path)
    result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert "VV" in result and "VH" in result


def test_sentinel1_returns_empty_when_pystac_not_installed(tmp_path):
    f = Sentinel1Fetcher(tmp_path)
    with patch.dict(sys.modules, {"pystac_client": None}):
        result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert result == {}
