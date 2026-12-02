"""Eligibility filter and usage-trend features: nothing may come from the future."""
import pandas as pd

import config
from src.data import prepare
from src.features import add_trend_features


def test_prepare_drops_churned_rows_and_final_month(make_panel):
    raw = make_panel()
    raw.loc[0, "churned"] = 1
    eligible = prepare(raw)
    assert (eligible["churned"] == 0).all()
    assert eligible["month"].max() < raw["month"].max()


def test_trend_features_never_use_later_months(make_panel):
    raw = make_panel()
    before = add_trend_features(raw)
    changed = raw.copy()
    future = changed["month"] >= "2024-07-01"
    changed.loc[future, config.TREND_SOURCES] = 999.0  # rewrite every later month
    after = add_trend_features(changed)
    earlier = before["month"] < "2024-07-01"
    pd.testing.assert_frame_equal(before.loc[earlier, config.TREND_FEATURES],
                                  after.loc[earlier, config.TREND_FEATURES])


def test_trend_features_match_hand_calculation(make_panel):
    raw = make_panel(months=5, customers=1)
    raw["sessions"] = [10.0, 20.0, 30.0, 40.0, 20.0]
    out = add_trend_features(raw)
    assert out["has_history"].tolist() == [0, 1, 1, 1, 1]
    assert out["sessions_change_1m"].tolist() == [0.0, 10.0, 10.0, 10.0, -20.0]
    # last month: 20 minus the mean of the prior three months (20, 30, 40) = -10
    assert out["sessions_vs_prior3m"].tolist() == [0.0, 10.0, 15.0, 20.0, -10.0]
