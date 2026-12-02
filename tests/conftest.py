"""Shared test setup: project imports and a tiny synthetic panel."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # import config and src

import config  # noqa: E402


@pytest.fixture
def make_panel():
    """Factory for a small raw customer-month panel with a few churners per month."""
    def panel(months=12, customers=40, seed=0):
        """Tiny raw panel with a few churners per month."""
        rng = np.random.default_rng(seed)
        dates = pd.date_range("2024-01-01", periods=months, freq="MS")
        df = pd.DataFrame([(f"C{c}", d) for c in range(customers) for d in dates], columns=["user_id", "month"])
        for col in config.RAW_FEATURES:
            df[col] = rng.random(len(df))
        df["plan_type"] = "Pro"
        df["churned"] = 0
        df[config.TARGET] = (rng.random(len(df)) < 0.2).astype(int)
        return df
    return panel
