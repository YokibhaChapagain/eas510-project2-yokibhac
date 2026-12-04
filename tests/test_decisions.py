"""Decision layer: list orderings, revenue arithmetic, profile rule and the priority list."""
import numpy as np
import pandas as pd

import config
from src.decisions import (NO_SIGNAL, assign_profiles, priority_list, strategy_scores,
                           strategy_table, top_reasons)


def one_month(n=20):
    """One month, top 10% = 2 accounts. C0 is a cheap churner, C19 an expensive one."""
    detail = pd.DataFrame({"user_id": [f"C{i}" for i in range(n)],
                           "month": pd.Timestamp("2024-01-01"),
                           config.TARGET: [1] + [0] * (n - 2) + [1],
                           "tie_breaker": np.zeros(n),
                           **{c: 1.0 for c in config.RAW_FEATURES}})
    detail["plan_type"] = "Pro"
    detail[config.REVENUE_COLUMN] = [100.0] * (n - 1) + [2500.0]
    risk = np.linspace(0.20, 0.01, n)  # C0 is riskiest, C19 least risky
    return detail, strategy_scores(detail, risk, rule=risk[::-1].copy())


def test_revenue_weighting_trades_churners_for_revenue():
    detail, strategies = one_month()
    table = strategy_table(detail, strategies)
    top10 = table[table["capacity"] == "top10%"].set_index("strategy")
    # Risk only reaches the cheap churner: 1 of 2 churners, 100 of 2,600 churning revenue.
    assert top10.loc["risk_only", "recall"] == 0.5
    assert np.isclose(top10.loc["risk_only", "revenue_share"], 100 / 2600)
    # Weighting by price lifts C19 (0.01 * 2500 = 25) above C0 (0.20 * 100 = 20) and the rest.
    assert top10.loc["revenue_weighted", "recall"] == 1.0
    assert top10.loc["revenue_weighted", "revenue_share"] == 1.0
    assert top10.loc["revenue_weighted", "mean_price_on_list"] == 1300.0
    assert (top10["reviews_per_month"] == 2).all()  # same workload for every ordering


def contributions(**values):
    columns = [c for group in config.SIGNAL_GROUPS.values() for c in group] + ["tenure_month"]
    return pd.DataFrame([{**dict.fromkeys(columns, 0.0), **values}])


def test_profile_needs_one_dominant_signal_group():
    assert assign_profiles(contributions(sessions=2.0, payment_failures=0.5))[0] == "low usage"
    assert assign_profiles(contributions(support_tickets=3.0, nps_score=-1.0, sessions=1.0))[0] == "support friction"
    # Three groups each add a third of the risk: none reaches PROFILE_DOMINANCE.
    assert assign_profiles(contributions(sessions=1.0, payment_failures=1.0, support_tickets=1.0))[0] == "mixed"
    # Risk that comes only from tenure, plan or price is not a behaviour profile.
    assert assign_profiles(contributions(tenure_month=2.0, sessions=-1.0))[0] == NO_SIGNAL


def test_top_reasons_lists_only_inputs_that_raise_risk():
    row = contributions(sessions=0.5, payment_failures=1.5, support_tickets=-2.0).assign(plan_type_Pro=9.0)
    assert top_reasons(row)[0] == "payment_failures (+1.50); sessions (+0.50)"


def test_priority_list_is_latest_month_without_the_outcome():
    first, strategies = one_month()
    detail = pd.concat([first, first.assign(month=pd.Timestamp("2024-02-01"))], ignore_index=True)
    strategies = {name: np.tile(s, 2) for name, s in strategies.items()}
    contrib = pd.concat([contributions(sessions=1.0)] * len(detail), ignore_index=True)
    table = priority_list(detail, strategies, contrib, assign_profiles(contrib))
    assert (table["month"] == pd.Timestamp("2024-02-01")).all()
    assert config.TARGET not in table.columns  # a team would not know the outcome yet
    assert table["risk_rank"].tolist() == sorted(table["risk_rank"])
    assert table.filter(like="on_").any(axis=1).all()
    assert set(table.loc[table["on_risk_only_list"], "user_id"]) == {"C0", "C1"}
