"""Tests for ingestion modules (Sentinel-2 downloader, DEM fetcher)."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
from geoprospect.ingestion.aws_sentinel import (
    Sentinel2Downloader, build_band_url, REQUIRED_BANDS,
)
from geoprospect.core.exceptions import IngestError


# ---------------------------------------------------------------------------
# build_band_url
# ---------------------------------------------------------------------------

def test_build_band_url_format():
    url = build_band_url("19HBB", "2023-06-01", "B02", "R10m")
    assert "19/H/BB" in url
    assert "2023/6/1" in url
    assert "R10m/B02.jp2" in url


def test_build_band_url_strips_leading_zeros():
    url = build_band_url("19HBB", "2023-09-05", "B04", "R10m")
    assert "/2023/9/5/" in url


# ---------------------------------------------------------------------------
# Sentinel2Downloader
# ---------------------------------------------------------------------------

def test_downloader_skips_existing_bands(tmp_path):
    """Bands that already exist on disk are not re-downloaded."""
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19HBB", date="2023-01-01")
    tile_dir = tmp_path / "sentinel" / "19HBB" / "2023-01-01"
    tile_dir.mkdir(parents=True)
    for band in REQUIRED_BANDS:
        (tile_dir / f"{band}.jp2").write_bytes(b"fake")

    with patch.object(dl, "_download_file") as mock_dl:
        paths = dl.download_all_bands()
        mock_dl.assert_not_called()

    assert set(paths.keys()) == set(REQUIRED_BANDS.keys())


def test_downloader_calls_download_for_missing_band(tmp_path):
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19HBB", date="2023-01-01")

    def fake_download(url, dest):
        dest.write_bytes(b"fake")

    with patch.object(dl, "_download_file", side_effect=fake_download):
        paths = dl.download_all_bands()

    assert len(paths) == len(REQUIRED_BANDS)


def test_downloader_raises_ingest_error_on_http_failure(tmp_path):
    import requests
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19HBB", date="2023-01-01")

    with patch("requests.get", side_effect=requests.RequestException("timeout")):
        with pytest.raises(IngestError, match="Failed to download"):
            dl._download_file("http://example.com/B02.jp2", tmp_path / "B02.jp2")


def test_downloader_removes_partial_file_on_error(tmp_path):
    import requests
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19HBB", date="2023-01-01")
    dest = tmp_path / "partial.jp2"
    dest.write_bytes(b"partial")

    with patch("requests.get", side_effect=requests.RequestException("err")):
        with pytest.raises(IngestError):
            dl._download_file("http://example.com/B02.jp2", dest)

    assert not dest.exists()


def test_downloader_saves_file_on_success(tmp_path):
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19HBB", date="2023-01-01")
    dest = tmp_path / "B02.jp2"

    mock_response = MagicMock()
    mock_response.iter_content.return_value = [b"data1", b"data2"]
    mock_response.raise_for_status.return_value = None
    mock_response.stat.return_value = MagicMock(st_size=10)

    with patch("requests.get", return_value=mock_response):
        dl._download_file("http://example.com/B02.jp2", dest)

    assert dest.exists()
    assert dest.read_bytes() == b"data1data2"
