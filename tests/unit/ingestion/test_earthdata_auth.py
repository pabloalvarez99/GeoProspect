import os
from unittest.mock import patch
import pytest
from geoprospect.ingestion import earthdata_auth

def test_raises_without_credentials():
    earthdata_auth._authenticated = False  # reset
    with patch.dict(os.environ, {}, clear=True):
        with patch("geoprospect.ingestion.earthdata_auth.os.environ.get", return_value=None):
            with pytest.raises(RuntimeError, match="EARTHDATA_USERNAME"):
                earthdata_auth.ensure_authenticated()

def test_authenticates_with_credentials():
    earthdata_auth._authenticated = False
    with patch.dict(os.environ, {"EARTHDATA_USERNAME": "user", "EARTHDATA_PASSWORD": "pass"}):
        with patch("earthaccess.login") as mock_login:
            earthdata_auth.ensure_authenticated()
            mock_login.assert_called_once_with(strategy="environment")
    earthdata_auth._authenticated = False  # reset after test
