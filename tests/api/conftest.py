"""Shared fixtures for API tests."""
import pytest
from unittest.mock import patch


@pytest.fixture(autouse=True)
def stub_run_job():
    """Replace the background pipeline worker with a no-op in all API tests.

    The worker calls SessionLocal() directly (bypassing the test DB override),
    which would fail in tests because the production DB has no tables.
    The worker is integration-tested separately; here we only care about
    HTTP layer behaviour.
    """
    with patch("geoprospect.api.worker.run_job", return_value=None):
        yield
