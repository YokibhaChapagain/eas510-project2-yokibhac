"""Data preparation, candidate models and ranking metrics for next-month churn."""
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from config import SEED, TARGET, FEATURE_GROUPS, GAP_MONTHS, TOP_FRACTIONS

REQUIRED_COLUMNS = {"user_id", "month", "churned", TARGET, *FEATURE_GROUPS["combined"]}
BASELINE = ("none", "Dummy prior")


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


def make_pipeline(columns, estimator) -> Pipeline:
    """Scaling and one-hot encoding sit inside the Pipeline, so they learn from training rows only."""
    numeric = [c for c in columns if c != "plan_type"]
    transforms = [("numeric", StandardScaler(), numeric)]
    if "plan_type" in columns:
        transforms.append(("plan", OneHotEncoder(handle_unknown="ignore"), ["plan_type"]))
    return Pipeline([
        ("preprocess", ColumnTransformer(transforms)),
        ("classifier", clone(estimator)),
    ])


def model_candidates():
    return {
        "Logistic Regression": LogisticRegression(max_iter=2000, random_state=SEED),
        "Decision Tree": DecisionTreeClassifier(max_depth=6, min_samples_leaf=40, random_state=SEED),
        "Random Forest": RandomForestClassifier(n_estimators=100, max_depth=12,
                                                min_samples_leaf=20, random_state=SEED, n_jobs=1),
    }


def candidate_specs():
    """(feature group, model name) -> (unfitted model, input columns)."""
    # The Dummy ignores its input; tenure_month is only a placeholder column.
    specs = {BASELINE: (DummyClassifier(strategy="prior"), ["tenure_month"])}
    for group, columns in FEATURE_GROUPS.items():
        for name, estimator in model_candidates().items():
            specs[group, name] = (make_pipeline(columns, estimator), columns)
    return specs


def fit_and_score(train: pd.DataFrame, test: pd.DataFrame, keys=None):
    """Fit candidates on train and score test.

    Returns (rows, scores): `rows` holds the test identifiers, label and a fixed random
    tie-breaker; `scores` maps each (group, model) key to its predicted churn risk.
    """
    specs = candidate_specs()
    rows = test[["user_id", "month", TARGET]].reset_index(drop=True)
    rows["tie_breaker"] = np.random.default_rng(SEED).random(len(rows))
    scores = {}
    for key in keys or specs:
        model, columns = specs[key]
        model.fit(train[columns], train[TARGET])
        scores[key] = model.predict_proba(test[columns])[:, 1]
    return rows, scores


def top_share_mask(months, scores, tie_breaker, fraction) -> np.ndarray:
    """Flag the highest-risk `fraction` of accounts within each month.

    Customer success has a fixed review capacity per month. Equal scores (e.g. the
    Dummy) are ordered by a fixed random tie-breaker, so the draw is reproducible.
    """
    order = np.lexsort((tie_breaker, -scores, months))
    sorted_months = months[order]
    starts = np.flatnonzero(np.r_[True, sorted_months[1:] != sorted_months[:-1]])
    sizes = np.diff(np.r_[starts, len(order)])
    rank_in_month = np.arange(len(order)) - np.repeat(starts, sizes)
    capacity = np.ceil(np.round(sizes * fraction, 9)).astype(int)  # round avoids 38.0000001
    mask = np.zeros(len(order), dtype=bool)
    mask[order[rank_in_month < np.repeat(capacity, sizes)]] = True
    return mask


def evaluate(y, months, tie_breaker, scores, extra=True) -> dict:
    """Ranking metrics for rare churn.

    Recall@k pools captured churners over all scored months. F1 at the default 0.5
    threshold and the Brier score are `extra`: kept to show why thresholds mislead.
    """
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=float)
    months = np.asarray(months).astype("datetime64[M]").astype(int)
    positives = int(y.sum())
    out = {"average_precision": float(average_precision_score(y, scores))}
    for fraction in TOP_FRACTIONS:
        chosen = top_share_mask(months, scores, tie_breaker, fraction)
        captured = int((chosen & (y == 1)).sum())
        pct = round(fraction * 100)
        out[f"recall_at_top{pct}"] = captured / positives
        out[f"precision_at_top{pct}"] = captured / int(chosen.sum())
        if extra:
            out[f"captured_at_top{pct}"] = captured
    if extra:
        out["total_churners"] = positives
        out["customer_months"] = len(y)
        out["f1_at_threshold_0_5"] = float(f1_score(y, (scores >= 0.5).astype(int), zero_division=0))
        out["brier_score"] = float(brier_score_loss(y, scores))
    return out
