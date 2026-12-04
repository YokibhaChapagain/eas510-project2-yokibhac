"""Eligibility filter and split checks for the customer-month panel."""
import pandas as pd

from config import TARGET, RAW_FEATURES, GAP_MONTHS
from src.features import add_trend_features

REQUIRED_COLUMNS = {"user_id", "month", "churned", TARGET, *RAW_FEATURES}


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep active customer-months whose next-month outcome is observed.

    Already-churned rows cannot churn again, and the final month has no next month.
    """
    missing = REQUIRED_COLUMNS - set(raw.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    df = raw.assign(month=pd.to_datetime(raw["month"]))
    if df.duplicated(["user_id", "month"]).any():
        raise ValueError("Duplicate customer-month records")
    if df[TARGET].isna().any():
        raise ValueError("Missing target values")
    df = add_trend_features(df)  # on full history, before any filtering or splitting
    df = df[(df["churned"] == 0) & (df["month"] < df["month"].max())]
    return df.sort_values(["month", "user_id"]).reset_index(drop=True)


def check_split(train: pd.DataFrame, test: pd.DataFrame):
    """Fail loudly if a training label could fall inside the scored window."""
    gap_ok = train["month"].max() + pd.DateOffset(months=GAP_MONTHS) < test["month"].min()
    if not gap_ok:
        raise ValueError("Training months must end GAP_MONTHS before the scored window")
    for name, df in (("train", train), ("test", test)):
        if df[TARGET].nunique() < 2:
            raise ValueError(f"{name} must contain both target classes")


def window_split(eligible: pd.DataFrame, first: str, last: str):
    """Train on every month up to GAP_MONTHS before the window; score the window."""
    first, last = pd.Timestamp(first), pd.Timestamp(last)
    cutoff = first - pd.DateOffset(months=GAP_MONTHS + 1)
    train = eligible[eligible["month"] <= cutoff]
    test = eligible[eligible["month"].between(first, last)]
    check_split(train, test)
    return train, test
