"""Smoke test: every page of the Streamlit app renders without exceptions."""
from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def test_all_pages_render():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    options = at.sidebar.radio(key="nav").options
    assert len(options) == 6
    for option in options:
        at.sidebar.radio(key="nav").set_value(option).run()
        assert not at.exception, option
