"""Coverage for geoprospect.api.create_user CLI script."""
import sys
import importlib
from unittest.mock import patch
import pytest


def _run_script(argv, db_session):
    """Import create_user with mocked argv and SessionLocal."""
    from geoprospect.api import database as db_mod

    with patch.object(sys, "argv", argv):
        with patch.object(db_mod, "SessionLocal", return_value=db_session):
            import geoprospect.api.create_user as mod
            importlib.reload(mod)


def test_create_user_new(db_session, capsys):
    _run_script(["create_user", "testadmin", "pass1234"], db_session)
    out = capsys.readouterr().out
    assert "Created" in out


def test_create_user_already_exists(db_session, capsys):
    # First creation
    _run_script(["create_user", "testadmin", "pass1234"], db_session)
    # Second attempt — same username
    _run_script(["create_user", "testadmin", "pass1234"], db_session)
    out = capsys.readouterr().out
    assert "already exists" in out
