from pathlib import Path

import pandas as pd
import pytest

import engine

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def harbor_view() -> pd.DataFrame:
    """Invented Harbor View Condominium fixture (not real data)."""
    return pd.read_csv(ROOT / "tests" / "fixtures" / "harbor_view.csv")


@pytest.fixture
def hv_assumptions() -> engine.Assumptions:
    return engine.Assumptions(
        starting_balance=300_000,
        inflation=0.03,
        interest=0.01,
        contribution_increase=0.03,
        years=30,
    )
