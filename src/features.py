"""Usage-trend features (H2), using only the same customer's current and earlier months."""
import pandas as pd

from config import TREND_SOURCES, TREND_WINDOW


def add_trend_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Add month-on-month change and gap from the customer's own recent normal.

    Computed on each customer's full history BEFORE any time split. Every value looks
    backwards only (shift(1)), so a row never sees a later month. Customers with no
    earlier month get 0 ("no change") and has_history = 0 so models can tell them apart.
    """
    df = panel.sort_values(["user_id", "month"]).copy()
    by_customer = df.groupby("user_id", sort=False)
    for col in TREND_SOURCES:
        last_month = by_customer[col].shift(1)
        prior_mean = (last_month.groupby(df["user_id"], sort=False)
                      .rolling(TREND_WINDOW, min_periods=1).mean()
                      .reset_index(level=0, drop=True))
        df[f"{col}_change_1m"] = (df[col] - last_month).fillna(0.0)
        df[f"{col}_vs_prior3m"] = (df[col] - prior_mean).fillna(0.0)
    df["has_history"] = (by_customer.cumcount() > 0).astype(int)
    return df
