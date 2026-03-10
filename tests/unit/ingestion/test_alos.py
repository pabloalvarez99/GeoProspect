from unittest.mock import patch, MagicMock
from pathlib import Path
from geoprospect.ingestion.alos_fetcher import AlosFetcher


def test_alos_fetcher_init(tmp_path):
    f = AlosFetcher(tmp_path)
    assert f.output_dir == tmp_path


def test_alos_returns_empty_without_credentials(tmp_path):
    f = AlosFetcher(tmp_path)
    with patch("geoprospect.ingestion.alos_fetcher.ensure_authenticated",
               side_effect=RuntimeError("No credentials")):
        result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert result == {}


def test_alos_returns_cached(tmp_path):
    (tmp_path / "HH.tif").touch()
    (tmp_path / "HV.tif").touch()
    f = AlosFetcher(tmp_path)
    result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert "HH" in result
    assert "HV" in result


def test_alos_returns_empty_when_no_scenes(tmp_path):
    f = AlosFetcher(tmp_path)
    with patch("geoprospect.ingestion.alos_fetcher.ensure_authenticated"):
        with patch("earthaccess.search_data", return_value=[]):
            result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert result == {}
