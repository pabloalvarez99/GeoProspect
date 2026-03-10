from geoprospect.ingestion.emit_fetcher import EmitFetcher, find_band_index, MINERAL_BANDS


def test_find_band_index_exact():
    wl = [400.0, 500.0, 700.0, 2200.0, 2350.0]
    assert find_band_index(wl, 2200.0) == 3


def test_find_band_index_closest():
    wl = [400.0, 500.0, 2195.0, 2210.0]
    # 2200 is equidistant between 2195 and 2210; min picks first
    idx = find_band_index(wl, 2200.0)
    assert idx in (2, 3)


def test_find_band_index_single():
    assert find_band_index([850.0], 850.0) == 0


def test_mineral_bands_keys():
    assert "emit_clay2200" in MINERAL_BANDS
    assert "emit_carbonate2340" in MINERAL_BANDS
    assert "emit_iron1000" in MINERAL_BANDS


def test_emit_fetcher_init(tmp_path):
    f = EmitFetcher(tmp_path)
    assert f.output_dir == tmp_path


def test_emit_returns_empty_without_credentials(tmp_path):
    from unittest.mock import patch
    f = EmitFetcher(tmp_path)
    with patch("geoprospect.ingestion.emit_fetcher.ensure_authenticated",
               side_effect=RuntimeError("No credentials")):
        result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert result == []


def test_emit_extract_returns_empty_without_netcdf4(tmp_path):
    import sys
    from unittest.mock import patch
    f = EmitFetcher(tmp_path)
    # Simulate missing netCDF4
    with patch.dict(sys.modules, {"netCDF4": None}):
        nc_path = tmp_path / "fake.nc"
        nc_path.touch()
        result = f.extract_mineral_bands(nc_path, tmp_path / "indices")
    assert result == {}
