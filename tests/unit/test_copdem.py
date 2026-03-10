"""Tests for COP-DEM GLO-30 fetcher."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from geoprospect.ingestion.dem_fetcher import copdem_tile_name, CopDEMFetcher


# ---------------------------------------------------------------------------
# copdem_tile_name
# ---------------------------------------------------------------------------

def test_tile_southern_western():
    # lat=-30.5 → floor=-31 → S31. lon=-71.2 → floor=-72 → W072
    assert copdem_tile_name(-30.5, -71.2) == "S31_00_W072_00"


def test_tile_northern_eastern():
    # lat=45.3 → floor=45 → N45. lon=10.7 → floor=10 → E010
    assert copdem_tile_name(45.3, 10.7) == "N45_00_E010_00"


def test_tile_at_equator_prime_meridian():
    # lat=0.0 → floor=0 → N00. lon=0.0 → floor=0 → E000
    assert copdem_tile_name(0.0, 0.0) == "N00_00_E000_00"


def test_tile_southern_eastern():
    # lat=-1.5 → floor=-2 → S02. lon=15.3 → floor=15 → E015
    assert copdem_tile_name(-1.5, 15.3) == "S02_00_E015_00"


def test_tile_northern_western():
    # lat=51.5 → floor=51 → N51. lon=-0.1 → floor=-1 → W001
    assert copdem_tile_name(51.5, -0.1) == "N51_00_W001_00"


# ---------------------------------------------------------------------------
# CopDEMFetcher._tiles_for_bbox
# ---------------------------------------------------------------------------

def test_tiles_for_bbox_single_tile(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    tiles = fetcher._tiles_for_bbox([-71.5, -30.9, -71.1, -30.1])
    # lat range: floor(-30.9)=-31 to floor(-30.1)=-31 → one lat row
    # lon range: floor(-71.5)=-72 to floor(-71.1)=-72 → one lon col
    # center of tile at lat=-31+0.5=-30.5, lon=-72+0.5=-71.5 → S31_00_W072_00
    assert tiles == ["S31_00_W072_00"]


def test_tiles_for_bbox_two_lon_tiles(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    tiles = fetcher._tiles_for_bbox([-72.1, -30.5, -71.1, -30.1])
    # lon: floor(-72.1)=-73 to floor(-71.1)=-72 → two lon cols
    assert len(tiles) == 2
    assert "S31_00_W073_00" in tiles
    assert "S31_00_W072_00" in tiles


def test_tiles_for_bbox_no_duplicates(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    tiles = fetcher._tiles_for_bbox([-71.5, -30.5, -71.0, -30.0])
    assert len(tiles) == len(set(tiles))


# ---------------------------------------------------------------------------
# CopDEMFetcher.download_for_bbox — skips existing files
# ---------------------------------------------------------------------------

def test_download_skips_existing(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    # Pre-create the expected tile file
    name = "Copernicus_DSM_COG_10_S31_00_W072_00_DEM"
    (tmp_path / f"{name}.tif").write_bytes(b"existing")

    with patch.object(fetcher, "_download_file") as mock_dl:
        paths = fetcher.download_for_bbox([-71.5, -30.9, -71.1, -30.1])
        mock_dl.assert_not_called()

    assert len(paths) == 1
    assert paths[0].name == f"{name}.tif"


def test_download_calls_download_file_for_missing(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    downloaded_urls = []

    def fake_download(url, dest):
        downloaded_urls.append(url)
        dest.write_bytes(b"tif_data")

    with patch.object(fetcher, "_download_file", side_effect=fake_download):
        paths = fetcher.download_for_bbox([-71.5, -30.9, -71.1, -30.1])

    assert len(downloaded_urls) == 1
    assert "S31_00_W072_00" in downloaded_urls[0]
    assert downloaded_urls[0].startswith("https://copernicus-dem-30m.s3.amazonaws.com")
    assert len(paths) == 1


def test_download_warns_and_skips_on_404(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)

    def fake_download(url, dest):
        # Simulate 404 — file not created
        pass

    with patch.object(fetcher, "_download_file", side_effect=fake_download):
        paths = fetcher.download_for_bbox([-71.5, -30.9, -71.1, -30.1])

    # File was never written, so it shouldn't appear in paths
    assert paths == []


def test_download_warns_and_continues_on_exception(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)

    def fake_download(url, dest):
        raise RuntimeError("network error")

    with patch.object(fetcher, "_download_file", side_effect=fake_download):
        # Should not raise — just log warning and return empty list
        paths = fetcher.download_for_bbox([-71.5, -30.9, -71.1, -30.1])

    assert paths == []


# ---------------------------------------------------------------------------
# CopDEMFetcher._download_file — HTTP logic
# ---------------------------------------------------------------------------

def test_download_file_saves_chunks(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    dest = tmp_path / "tile.tif"
    mock_resp = MagicMock()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.status_code = 200
    mock_resp.raise_for_status.return_value = None
    mock_resp.iter_content.return_value = [b"chunk1", b"chunk2"]

    with patch("requests.get", return_value=mock_resp):
        fetcher._download_file("http://example.com/tile.tif", dest)

    assert dest.read_bytes() == b"chunk1chunk2"


def test_download_file_skips_on_404(tmp_path):
    fetcher = CopDEMFetcher(tmp_path)
    dest = tmp_path / "tile.tif"
    mock_resp = MagicMock()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.status_code = 404

    with patch("requests.get", return_value=mock_resp):
        fetcher._download_file("http://example.com/missing.tif", dest)

    # 404 → file not created, no exception
    assert not dest.exists()
