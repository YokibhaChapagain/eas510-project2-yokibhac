"""Descriptive analyses: workload arithmetic, calibration bands, and error breakdowns."""
import numpy as np
import pandas as pd

import config
from src.analysis import calibration_table, error_tables, operations_table


def test_operations_table_turns_counts_into_monthly_workload():
    base = {"period": "holdout", "scored_months": 4, "total_churners": 40,
            "recall_at_top10": 0.5, "captured_at_top10": 20, "selected_at_top10": 400,
            "recall_at_top20": 0.6, "captured_at_top20": 24, "selected_at_top20": 800}
    results = pd.DataFrame([
        {**base, "features": "all", "model": "M"},
        {**base, "features": "health_score", "model": "Rule", "captured_at_top10": 12, "recall_at_top10": 0.3},
    ])
    selection = results[["features", "model"]].assign(selected=True)
    ops = operations_table(results, selection)
    row = ops[(ops["features"] == "all") & (ops["capacity"] == "top10%")].iloc[0]
    assert row["reviews_per_month"] == 100 and row["caught_per_month"] == 5
    assert row["missed_per_month"] == 5 and row["reviews_per_churner_caught"] == 20
    assert row["lift_vs_random"] == 5.0                        # 50% recall from 10% of accounts
    assert row["extra_caught_per_month_vs_health_score"] == 2  # (20 - 12) / 4 months


def test_calibration_bands_are_equal_sized_and_ordered_by_risk():
    rng = np.random.default_rng(0)
    scores = rng.random(1000)
    rows = pd.DataFrame({config.TARGET: (rng.random(1000) < scores).astype(int)})
    table = calibration_table(rows, scores)
    assert len(table) == config.CALIBRATION_BANDS
    assert (table["customer_months"] == 100).all()
    assert table["mean_predicted"].is_monotonic_increasing
    assert np.isclose(table["share_of_all_churners"].sum(), 1.0)
    assert table["actual_rate"].iloc[-1] > table["actual_rate"].iloc[0]  # labels follow the scores here


def test_error_tables_count_selected_caught_and_missed():
    n = 20  # one month, two plans; top 10% = 2 accounts
    rows = pd.DataFrame({"user_id": [f"C{i}" for i in range(n)],
                         "month": pd.Timestamp("2024-01-01"),
                         config.TARGET: [1, 0] + [0] * 17 + [1],
                         "tie_breaker": np.zeros(n)})
    eligible = rows[["user_id", "month"]].assign(plan_type=["Pro"] * 10 + ["Starter"] * 10,
                                                 **{c: 1.0 for c in config.PROFILE_COLUMNS})
    scores = np.linspace(1, 0, n)  # C0 and C1 are selected; C19 (a churner) is missed
    by_plan, profiles = error_tables(rows, scores, eligible)
    pro = by_plan.set_index("plan_type").loc["Pro"]
    starter = by_plan.set_index("plan_type").loc["Starter"]
    assert pro["selected"] == 2 and pro["caught"] == 1 and pro["recall"] == 1.0
    assert starter["selected"] == 0 and starter["churners"] == 1 and starter["recall"] == 0.0
    counts = profiles.set_index("group")["customer_months"]
    assert counts["caught churners"] == 1 and counts["missed churners"] == 1 and counts["all accounts"] == n
