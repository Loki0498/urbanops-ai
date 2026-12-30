"""Every test uses its own temporary database, never the developer's."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from utils import database

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_DIR", tmp_path / "database")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "database" / "urbanops.db")
    return tmp_path / "database" / "urbanops.db"


@pytest.fixture
def open_page():
    """Start the real app and open one of its pages."""
    def _open(name):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        app.sidebar.radio[0].set_value(name).run()
        assert not app.exception
        return app
    return _open
