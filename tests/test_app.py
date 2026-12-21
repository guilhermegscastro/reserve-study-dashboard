"""Smoke tests: every page of the Streamlit app runs without errors."""

import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import ROOT

APP = str(ROOT / "app.py")

PAGES = ["views/baseline.py", "views/cushion.py", "views/funding_goal.py", "views/compare.py", "views/notes.py"]
DATASETS = ["Sample Waterfront Condominium", "Harbor View Condominium (invented test fixture)"]


@pytest.mark.parametrize("dataset", DATASETS)
def test_all_pages_render(dataset):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="dataset").set_value(dataset).run()
    assert not at.exception
    for page in PAGES:
        at.switch_page(page).run()
        assert not at.exception, page
        assert not at.error, page


def test_invalid_rate_shows_message():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.number_input(key="inflation").set_value(25.0).run()
    at.switch_page("views/baseline.py").run()
    assert any("between 0% and 20%" in e.value for e in at.error)


def test_full_funding_goal_toggle():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio(key="goal_type").set_value("Minimum percent funded every year").run()
    at.switch_page("views/funding_goal.py").run()
    assert not at.exception
    assert any("percent funded at or above 30%" in m.value for m in at.markdown)
