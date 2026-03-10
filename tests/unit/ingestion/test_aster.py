import os
from unittest.mock import patch, MagicMock
from pathlib import Path
from geoprospect.ingestion.aster_fetcher import AsterFetcher

def test_aster_fetcher_init(tmp_path):
    f = AsterFetcher(tmp_path)
    assert f.output_dir == tmp_path

def test_aster_returns_empty_without_credentials(tmp_path):
    f = AsterFetcher(tmp_path)
    with patch.dict(os.environ, {}, clear=True):
        # Remove credentials if present
        env = {k: v for k, v in os.environ.items()
               if k not in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD")}
        with patch.dict(os.environ, env, clear=True):
            # Mock ensure_authenticated to raise RuntimeError
            with patch("geoprospect.ingestion.aster_fetcher.ensure_authenticated",
                       side_effect=RuntimeError("No credentials")):
                result = f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2005-06-15")
    assert result == []

def test_aster_swir_cutoff_warning(tmp_path, caplog):
    import logging
    f = AsterFetcher(tmp_path)
    with patch("geoprospect.ingestion.aster_fetcher.ensure_authenticated"):
        with patch("earthaccess.search_data", return_value=[]):
            with caplog.at_level(logging.WARNING):
                f.download_for_bbox([-71.5, -31.0, -70.5, -30.0], "2023-06-15")
    assert "SWIR detector failed" in caplog.text
