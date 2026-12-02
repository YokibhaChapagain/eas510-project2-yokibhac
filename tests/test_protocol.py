"""Checks for leakage boundaries, top-share selection and the clustered bootstrap."""
import numpy as np
import pandas as pd
import pytest

import config
from src.pipeline import prepare, top_share_mask, evaluate
from src.protocol import window_split, bootstrap


def panel(months=12, customers=40, seed=0):
    """Tiny raw panel with a few churners per month."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", periods=months, freq="MS")
    df = pd.DataFrame([(f"C{c}", d) for c in range(customers) for d in dates], columns=["user_id", "month"])
    for col in config.FEATURE_GROUPS["combined"]:
        df[col] = rng.random(len(df))
    df["plan_type"] = "Pro"
    df["churned"] = 0
    df[config.TARGET] = (rng.random(len(df)) < 0.2).astype(int)
    return df


def test_prepare_drops_churned_rows_and_final_month():
    raw = panel()
    raw.loc[0, "churned"] = 1
    eligible = prepare(raw)
    assert (eligible["churned"] == 0).all()
    assert eligible["month"].max() < raw["month"].max()


def test_window_split_leaves_gap_before_scored_window():
    eligible = prepare(panel())
    train, test = window_split(eligible, "2024-07-01", "2024-09-01")
    # June is the gap: May rows carry June labels, which must not overlap July-September.
    assert train["month"].max() == pd.Timestamp("2024-05-01")
    assert test["month"].min() == pd.Timestamp("2024-07-01")
    assert test["month"].max() == pd.Timestamp("2024-09-01")


def test_holdout_trains_only_on_months_before_gap():
    eligible = prepare(panel(months=24))  # Jan 2024–Dec 2025, like the real data
    train, test = window_split(eligible, *config.HOLDOUT_WINDOW)
    assert train["month"].max() == pd.Timestamp("2025-06-01")
    assert test["month"].min() == pd.Timestamp(config.HOLDOUT_WINDOW[0])


def test_top_share_selects_ceiling_of_fraction_within_each_month():
    months = np.array([0] * 10 + [1] * 25)
    scores = np.arange(35, dtype=float)
    mask = top_share_mask(months, scores, np.zeros(35), 0.10)
    assert mask[:10].sum() == 1 and mask[9]          # ceil(10 * 0.1) = 1, the highest score
    assert mask[10:].sum() == 3 and mask[-3:].all()  # ceil(25 * 0.1) = 3


def test_evaluate_counts_captured_churners():
    y = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 1])
    months = np.full(10, "2024-01-01", dtype="datetime64[ns]")
    scores = np.linspace(1, 0, 10)  # first row ranked highest
    m = evaluate(y, months, np.zeros(10), scores)
    assert m["recall_at_top10"] == 0.5 and m["captured_at_top10"] == 1
    assert m["precision_at_top10"] == 1.0


def test_bootstrap_resamples_whole_customers(monkeypatch):
    monkeypatch.setattr("src.protocol.N_BOOTSTRAP", 1)
    rows = pd.DataFrame({"user_id": ["A", "A", "B", "B", "B"],
                         "month": pd.to_datetime(["2024-01-01", "2024-02-01"] + ["2024-01-01"] * 3),
                         config.TARGET: [1, 0, 0, 1, 0], "tie_breaker": np.zeros(5)})
    seen = []

    def fake_evaluate(y, *args, **kwargs):  # record how many rows each draw contains
        seen.append(len(y))
        return dict.fromkeys(["average_precision", "recall_at_top10", "recall_at_top20"], 0.0)

    monkeypatch.setattr("src.protocol.evaluate", fake_evaluate)
    bootstrap(rows, {("g", "m"): np.zeros(5)}, np.random.default_rng(0))
    assert seen[0] in {4, 5, 6}  # 2 customers drawn: A+A=4, A+B=5, B+B=6 rows; never split
