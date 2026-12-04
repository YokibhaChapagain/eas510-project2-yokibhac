"""Leakage gaps around scored windows and the customer-clustered bootstrap."""
import numpy as np
import pandas as pd

import config
from src.data import prepare, window_split
from src.protocol import bootstrap


def test_window_split_leaves_gap_before_scored_window(make_panel):
    eligible = prepare(make_panel())
    train, test = window_split(eligible, "2024-07-01", "2024-09-01")
    # June is the gap: May rows carry June labels, which must not overlap July-September.
    assert train["month"].max() == pd.Timestamp("2024-05-01")
    assert test["month"].min() == pd.Timestamp("2024-07-01")
    assert test["month"].max() == pd.Timestamp("2024-09-01")


def test_holdout_trains_only_on_months_before_gap(make_panel):
    eligible = prepare(make_panel(months=24))  # Jan 2024–Dec 2025, like the real data
    train, test = window_split(eligible, *config.HOLDOUT_WINDOW)
    assert train["month"].max() == pd.Timestamp("2025-06-01")
    assert test["month"].min() == pd.Timestamp(config.HOLDOUT_WINDOW[0])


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


def test_bootstrap_keeps_each_customer_whole_across_pooled_folds(monkeypatch):
    """A customer scored in several folds must be drawn with ALL of their pooled rows."""
    monkeypatch.setattr("src.protocol.N_BOOTSTRAP", 50)
    rows_per_customer = {"A": 6, "B": 1, "C": 3, "D": 4}  # e.g. A appears in two folds
    ids = np.repeat(list(rows_per_customer), list(rows_per_customer.values()))
    rows = pd.DataFrame({"user_id": ids,
                         "month": pd.date_range("2024-01-01", periods=len(ids), freq="MS"),
                         config.TARGET: np.tile([1, 0], len(ids))[:len(ids)],
                         "tie_breaker": np.zeros(len(ids))})
    customer_code = pd.factorize(ids)[0].astype(float)  # pass identity through as the "score"
    draws = []

    def fake_evaluate(y, months, ties, scores, extra=True):
        draws.append(np.bincount(scores.astype(int), minlength=4))
        return dict.fromkeys(["average_precision", "recall_at_top10", "recall_at_top20"], 0.0)

    monkeypatch.setattr("src.protocol.evaluate", fake_evaluate)
    bootstrap(rows, {("g", "m"): customer_code}, np.random.default_rng(0))

    sizes = np.array(list(rows_per_customer.values()))
    draws = np.array(draws)
    assert (draws % sizes == 0).all()              # never a partial customer
    assert ((draws / sizes).sum(axis=1) == 4).all()  # each draw picks 4 customers, with replacement
    assert (draws == 0).any() and (draws > sizes).any()  # some left out, some drawn twice
