"""Train and evaluate next-month churn models on fixed calendar periods.

Main results use the original Hugging Face data; the bundled demo runs the same
workflow on separately simulated records.
"""
import math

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

from config import (SEED, TARGET, FEATURE_GROUPS, TOP_FRACTION, TRAIN_END,
                    VALIDATION_START, VALIDATION_END, TEST_START, TEST_END)

REQUIRED_COLUMNS = {"user_id", "month", TARGET, *FEATURE_GROUPS["combined"]}
PERIODS = {  # inclusive (first, last) month; train has no lower bound
    "train": (None, TRAIN_END),
    "validation": (VALIDATION_START, VALIDATION_END),
    "test": (TEST_START, TEST_END),
}


def require_columns(df: pd.DataFrame, name: str, extra=()):
    missing = REQUIRED_COLUMNS.union(extra) - set(df.columns)
    if missing:
        raise ValueError(f"{name} missing columns: {sorted(missing)}")


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep active customer-months whose next-month outcome is observed.

    Already-churned rows cannot churn again, and the final month has no next month.
    """
    df = raw.copy()
    df["month"] = pd.to_datetime(df["month"])
    require_columns(df, "raw data", extra={"churned"})
    if df.duplicated(["user_id", "month"]).any():
        raise ValueError("Duplicate customer-month records")
    if df[TARGET].isna().any():
        raise ValueError("Missing target values")
    df = df[(df["churned"] == 0) & (df["month"] < df["month"].max())]
    return df.sort_values(["month", "user_id"]).reset_index(drop=True)


def split_periods(eligible: pd.DataFrame):
    """Split by calendar month. Feb and Jul 2025 are gaps between the periods."""
    month = eligible["month"]
    train = eligible[month <= TRAIN_END]
    validation = eligible[month.between(VALIDATION_START, VALIDATION_END)]
    test = eligible[month.between(TEST_START, TEST_END)]
    return train.copy(), validation.copy(), test.copy()


def check_splits(train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame):
    """Fail loudly if splits overlap, leave their periods, or lack a class."""
    parts = {"train": train, "validation": validation, "test": test}
    if pd.concat(parts.values()).duplicated(["user_id", "month"]).any():
        raise ValueError("Duplicate customer-month records across splits")
    for name, df in parts.items():
        require_columns(df, name)
        if df[TARGET].nunique() < 2:
            raise ValueError(f"{name} must contain two target classes")
        first, last = PERIODS[name]
        if first and df["month"].min() < pd.Timestamp(first):
            raise ValueError(f"{name} begins before {first}")
        if df["month"].max() > pd.Timestamp(last):
            raise ValueError(f"{name} extends beyond {last}")
        if "churned" in df and df["churned"].any():
            raise ValueError(f"{name} contains already-churned customer-months")
    if not train.month.max() < validation.month.min() < test.month.min():
        raise ValueError("Splits are not chronological")


def make_pipeline(columns, estimator) -> Pipeline:
    """Scaling and one-hot encoding sit inside the Pipeline, so they learn from training data only."""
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


def select_top(df: pd.DataFrame, scores: np.ndarray) -> np.ndarray:
    """Flag the highest-risk TOP_FRACTION of accounts within each month.

    Customer success has a fixed review capacity per month. Ties are broken by a
    seeded random order so equal scores (e.g. the Dummy) give a reproducible draw.
    """
    chosen = np.zeros(len(df), dtype=bool)
    for month, idx in df.groupby("month").indices.items():
        month = pd.Timestamp(month)
        tie_breaker = np.random.default_rng(SEED + month.month + month.year).random(len(idx))
        ranked = np.lexsort((tie_breaker, -scores[idx]))
        chosen[idx[ranked[:math.ceil(len(idx) * TOP_FRACTION)]]] = True
    return chosen


def evaluate(data: pd.DataFrame, scores) -> dict:
    """Ranking metrics for rare churn; F1 at 0.5 is kept only to show it is uninformative."""
    df = data.reset_index(drop=True)
    y = df[TARGET].to_numpy(dtype=int)
    scores = np.asarray(scores, dtype=float)
    if len(y) != len(scores) or not np.isfinite(scores).all():
        raise ValueError("Invalid probability vector")
    chosen = select_top(df, scores)
    captured = int((chosen & (y == 1)).sum())
    positives = int(y.sum())
    return {
        "average_precision": float(average_precision_score(y, scores)),
        "recall_at_top20": captured / positives if positives else np.nan,
        "precision_at_top20": captured / int(chosen.sum()),
        "captured_churners": captured,
        "total_churners": positives,
        "selected_customer_months": int(chosen.sum()),
        "f1_at_threshold_0_5": float(f1_score(y, (scores >= 0.5).astype(int), zero_division=0)),
        "brier_score": float(brier_score_loss(y, scores)),
    }


def run_comparison(train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame):
    """Fit on train, pick each feature group's best model by validation AP, score it once on test."""
    train, validation, test = (df.assign(month=pd.to_datetime(df["month"]))
                               for df in (train, validation, test))
    check_splits(train, validation, test)

    # The Dummy ignores its input; tenure_month is only a placeholder column.
    dummy = DummyClassifier(strategy="prior").fit(train[["tenure_month"]], train[TARGET])
    fitted = {("none", "Dummy prior"): (dummy, ["tenure_month"])}
    for group, columns in FEATURE_GROUPS.items():
        for name, estimator in model_candidates().items():
            model = make_pipeline(columns, estimator).fit(train[columns], train[TARGET])
            fitted[group, name] = (model, columns)

    def score(data, key):
        model, columns = fitted[key]
        return {"features": key[0], "model": key[1],
                **evaluate(data, model.predict_proba(data[columns])[:, 1])}

    val_table = pd.DataFrame([score(validation, key) for key in fitted])
    winners = (val_table[val_table.features != "none"]
               .sort_values(["average_precision", "model"], ascending=[False, True])
               .drop_duplicates("features"))
    test_keys = [("none", "Dummy prior"), *zip(winners.features, winners.model)]
    test_table = pd.DataFrame([score(test, key) for key in test_keys])
    return val_table, test_table
