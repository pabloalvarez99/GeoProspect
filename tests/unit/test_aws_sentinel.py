from geoprospect.ingestion.aws_sentinel import Sentinel2Downloader, build_band_url


def test_build_band_url_b04():
    url = build_band_url(tile="19JCH", date="2023-10-15", band="B04", resolution="R10m")
    assert "19/J/CH" in url
    assert "2023/10/15" in url
    assert "B04.jp2" in url


def test_build_band_url_b11():
    url = build_band_url(tile="19JCH", date="2023-10-15", band="B11", resolution="R20m")
    assert "R20m/B11.jp2" in url


def test_build_band_url_strips_leading_zeros_from_month_day():
    url = build_band_url(tile="19JCH", date="2023-01-05", band="B04", resolution="R10m")
    # AWS uses integer month/day (no leading zeros)
    assert "/1/5/" in url


def test_tile_parsing():
    dl = Sentinel2Downloader(output_dir="/tmp", tile="19JCH", date="2023-10-15")
    assert dl.zone == "19"
    assert dl.lat_band == "J"
    assert dl.grid_square == "CH"


def test_tile_parsing_single_char_grid():
    dl = Sentinel2Downloader(output_dir="/tmp", tile="33TUN", date="2023-10-15")
    assert dl.zone == "33"
    assert dl.lat_band == "T"
    assert dl.grid_square == "UN"


def test_download_skips_existing_file(tmp_path):
    """If file already exists, download_all_bands should skip the HTTP call."""
    dl = Sentinel2Downloader(output_dir=tmp_path, tile="19JCH", date="2023-10-15")
    tile_dir = tmp_path / "sentinel" / "19JCH" / "2023-10-15"
    tile_dir.mkdir(parents=True)
    # Pre-create all band files
    from geoprospect.ingestion.aws_sentinel import REQUIRED_BANDS
    for band in REQUIRED_BANDS:
        (tile_dir / f"{band}.jp2").write_bytes(b"fake")
    # Should return paths without network call
    paths = dl.download_all_bands()
    assert set(paths.keys()) == set(REQUIRED_BANDS.keys())
    for p in paths.values():
        assert p.exists()
