"""Tests never use the developer's database, saved API key or Gemini quota."""
from pathlib import Path

import pytest
import streamlit as st
from streamlit.runtime.secrets import Secrets
from streamlit.testing.v1 import AppTest

from modules import ai_assistant
from utils import database

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_DIR", tmp_path / "database")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "database" / "urbanops.db")
    return tmp_path / "database" / "urbanops.db"


@pytest.fixture(autouse=True)
def no_saved_key_and_no_real_gemini(monkeypatch):
    """Without this, a key in .streamlit/secrets.toml leads to real requests."""
    empty = Secrets()
    empty._secrets = {}
    monkeypatch.setattr(st, "secrets", empty)

    def refuse(**_):
        raise AssertionError("A test tried to contact the real Gemini service.")

    monkeypatch.setattr(ai_assistant.genai, "Client", refuse)


@pytest.fixture
def open_page():
    """Start the real app and open one of its pages."""
    def _open(name):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        app.sidebar.radio[0].set_value(name).run()
        assert not app.exception
        return app
    return _open
