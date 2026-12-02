"""Checks for leakage boundaries, top-share selection and the clustered bootstrap."""
import numpy as np
import pandas as pd
import pytest

import config
from src.pipeline import prepare, top_share_masks, evaluate, health_score
from src.features import add_trend_features
from src.protocol import window_split, bootstrap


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
    mask = top_share_masks(months, scores, np.zeros(35))[0.10]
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


def test_trend_features_never_use_later_months():
    raw = panel()
    before = add_trend_features(raw)
    changed = raw.copy()
    future = changed["month"] >= "2024-07-01"
    changed.loc[future, config.TREND_SOURCES] = 999.0  # rewrite every later month
    after = add_trend_features(changed)
    earlier = before["month"] < "2024-07-01"
    pd.testing.assert_frame_equal(before.loc[earlier, config.TREND_FEATURES],
                                  after.loc[earlier, config.TREND_FEATURES])


def test_trend_features_match_hand_calculation():
    raw = panel(months=5, customers=1)
    raw["sessions"] = [10.0, 20.0, 30.0, 40.0, 20.0]
    out = add_trend_features(raw)
    assert out["has_history"].tolist() == [0, 1, 1, 1, 1]
    assert out["sessions_change_1m"].tolist() == [0.0, 10.0, 10.0, 10.0, -20.0]
    # last month: 20 minus the mean of the prior three months (20, 30, 40) = -10
    assert out["sessions_vs_prior3m"].tolist() == [0.0, 10.0, 15.0, 20.0, -10.0]


def test_health_score_ranks_within_month_and_flags_unhealthy_accounts():
    df = pd.DataFrame({
        "month": pd.to_datetime(["2024-01-01"] * 3 + ["2024-02-01"] * 3),
        "sessions": [1, 20, 40, 1000, 2000, 3000],          # February values are far larger
        "feature_usage_score": [5, 50, 90, 500, 600, 700],
        "payment_failures": [2, 0, 0, 2, 0, 0],
        "support_tickets": [5, 1, 0, 5, 1, 0],
    })
    risk = health_score(df)
    assert risk[0] > risk[1] > risk[2]            # low usage, failures, tickets => higher risk
    assert np.allclose(risk[:3], risk[3:])         # same ordering within month => same scores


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
