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


# --------------------------------------------------------------------------
# Saved datasets (written to a temporary folder, never to data/user/)
# --------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("RESERVE_DASHBOARD_USER_DIR", str(tmp_path / "user"))
    return tmp_path / "user"


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_new_dataset_starts_blank():
    import ui

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert ui.NEW_DATASET in at.selectbox(key="dataset").options
    at.selectbox(key="dataset").set_value(ui.NEW_DATASET).run()
    assert not at.exception
    assert len(at.session_state["components"]) == 0
    assert any("New dataset" in m.value for m in at.info)
    at.switch_page("views/baseline.py").run()
    assert any("component table is empty" in e.value for e in at.error)


def test_save_reopen_and_delete(user_folder):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="dataset").set_value(DATASETS[1]).run()
    at.number_input(key="inflation").set_value(2.5).run()
    at.text_input(key="save_name").input("Oak Ridge Test").run()
    _button(at, "Save as new dataset").click().run()
    assert not at.exception
    assert (user_folder / "Oak Ridge Test.csv").exists() and (user_folder / "Oak Ridge Test.json").exists()
    assert at.selectbox(key="dataset").value == "Oak Ridge Test"
    assert any("Saved" in s.value for s in at.success)

    # a fresh session (dashboard reopened) lists and reloads it
    at2 = AppTest.from_file(APP, default_timeout=60).run()
    assert "Oak Ridge Test" in at2.selectbox(key="dataset").options
    at2.selectbox(key="dataset").set_value("Oak Ridge Test").run()
    assert at2.number_input(key="inflation").value == 2.5
    assert len(at2.session_state["components"]) == 9
    at2.switch_page("views/compare.py").run()
    assert not at2.exception and not at2.error

    at2.switch_page("views/components.py").run()
    _button(at2, "Yes, delete it").click().run()
    assert not (user_folder / "Oak Ridge Test.csv").exists()
    assert "Oak Ridge Test" not in at2.selectbox(key="dataset").options


def test_built_in_name_is_refused(user_folder):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_input(key="save_name").input(DATASETS[0]).run()
    _button(at, "Save as new dataset").click().run()
    assert any("built-in name" in e.value for e in at.error)
    assert not user_folder.exists() or not any(user_folder.iterdir())


@pytest.mark.parametrize("name", ["", "a/b", "bad?name", "ends with dot."])
def test_dataset_name_rules(name):
    import ui

    assert ui.dataset_name_error(name)


def test_saved_dataset_with_blank_text_columns_reopens(user_folder):
    """Regression: a text column saved blank reads back as numbers and broke the editor."""
    import pandas as pd

    import ui

    df = pd.read_csv(ROOT / "tests" / "fixtures" / "harbor_view.csv")
    df["category"] = None
    df["unit"] = None
    df["notes"] = None
    ui.save_dataset("Blank Text Columns", df, ui.DEFAULT_SETTINGS)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="dataset").set_value("Blank Text Columns").run()
    assert not at.exception
    for page in PAGES:
        at.switch_page(page).run()
        assert not at.exception, page


def test_delete_and_restore_built_in_datasets(user_folder):
    at = AppTest.from_file(APP, default_timeout=60).run()
    for name in DATASETS:
        at.selectbox(key="dataset").set_value(name).run()
        _button(at, "Yes, delete it").click().run()
        assert not at.exception
        assert name not in at.selectbox(key="dataset").options
    # only "New dataset" is left, and the built-in files are untouched
    import ui

    assert at.selectbox(key="dataset").options == [ui.NEW_DATASET]
    assert (ROOT / "data" / "components.csv").exists() and (ROOT / "tests" / "fixtures" / "harbor_view.csv").exists()

    at2 = AppTest.from_file(APP, default_timeout=60).run()  # still removed after reopening
    assert at2.selectbox(key="dataset").value == ui.NEW_DATASET and not at2.exception
    _button(at2, "Restore built-in datasets (2 removed)").click().run()
    assert at2.selectbox(key="dataset").options[:2] == DATASETS
