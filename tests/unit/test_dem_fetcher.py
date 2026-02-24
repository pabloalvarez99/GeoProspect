"""Tests for geoprospect.ingestion.dem_fetcher."""
import gzip
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
from geoprospect.ingestion.dem_fetcher import DEMFetcher, latlon_to_srtm_tile
from geoprospect.core.exceptions import IngestError


# ---------------------------------------------------------------------------
# latlon_to_srtm_tile
# ---------------------------------------------------------------------------

def test_tile_name_southern_western():
    assert latlon_to_srtm_tile(-30.5, -71.2) == "S31W072"


def test_tile_name_northern_eastern():
    assert latlon_to_srtm_tile(10.2, 45.8) == "N10E045"


def test_tile_name_at_equator():
    assert latlon_to_srtm_tile(0.0, 0.0) == "N00E000"


# ---------------------------------------------------------------------------
# DEMFetcher.download_for_bbox
# ---------------------------------------------------------------------------

def test_download_for_bbox_skips_existing(tmp_path):
    fetcher = DEMFetcher(output_dir=tmp_path)
    # Pre-create ALL tiles the bbox will request so nothing needs downloading
    for tile in ["S31W072", "S31W071", "S32W072", "S32W071"]:
        (fetcher.output_dir / f"{tile}.hgt").write_bytes(b"existing")

    with patch.object(fetcher, "_download_file") as mock_dl:
        paths = fetcher.download_for_bbox((-71.5, -31.5, -71.0, -31.0))
        mock_dl.assert_not_called()

    assert len(paths) == 4


def test_download_for_bbox_downloads_missing(tmp_path):
    fetcher = DEMFetcher(output_dir=tmp_path)
    downloaded = []

    def fake_download(url, dest):
        dest.write_bytes(b"fake")
        downloaded.append(dest.name)

    def fake_decompress(gz, out):
        out.write_bytes(b"hgt_data")

    with patch.object(fetcher, "_download_file", side_effect=fake_download), \
         patch.object(fetcher, "_decompress", side_effect=fake_decompress):
        paths = fetcher.download_for_bbox((-71.5, -31.5, -71.0, -31.0))

    assert len(paths) > 0


# ---------------------------------------------------------------------------
# DEMFetcher._download_file
# ---------------------------------------------------------------------------

def test_download_file_saves_content(tmp_path):
    fetcher = DEMFetcher(output_dir=tmp_path)
    dest = tmp_path / "tile.hgt.gz"
    mock_resp = MagicMock()
    mock_resp.iter_content.return_value = [b"chunk1", b"chunk2"]
    mock_resp.raise_for_status.return_value = None

    with patch("requests.get", return_value=mock_resp):
        fetcher._download_file("http://example.com/tile.hgt.gz", dest)

    assert dest.read_bytes() == b"chunk1chunk2"


def test_download_file_raises_on_http_error(tmp_path):
    import requests
    fetcher = DEMFetcher(output_dir=tmp_path)
    dest = tmp_path / "tile.hgt.gz"

    with patch("requests.get", side_effect=requests.RequestException("timeout")):
        with pytest.raises(IngestError, match="DEM download failed"):
            fetcher._download_file("http://example.com/tile.hgt.gz", dest)


def test_download_file_removes_partial_on_error(tmp_path):
    import requests
    fetcher = DEMFetcher(output_dir=tmp_path)
    dest = tmp_path / "partial.gz"
    dest.write_bytes(b"partial")

    with patch("requests.get", side_effect=requests.RequestException("err")):
        with pytest.raises(IngestError):
            fetcher._download_file("http://example.com/x.gz", dest)

    assert not dest.exists()


# ---------------------------------------------------------------------------
# DEMFetcher._decompress
# ---------------------------------------------------------------------------

def test_decompress_extracts_gz(tmp_path):
    fetcher = DEMFetcher(output_dir=tmp_path)
    gz_path = tmp_path / "tile.hgt.gz"
    out_path = tmp_path / "tile.hgt"
    with gzip.open(gz_path, "wb") as f:
        f.write(b"hgt_content")

    fetcher._decompress(gz_path, out_path)
    assert out_path.read_bytes() == b"hgt_content"
