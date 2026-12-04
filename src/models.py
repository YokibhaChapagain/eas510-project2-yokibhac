"""Candidate models, the rule-based health score, and fitting/scoring."""
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from config import SEED, TARGET, FEATURE_GROUPS

BASELINE = ("none", "Dummy prior")
HEALTH_SCORE = ("health_score", "Equal-weight rank rule")
REFERENCES = (BASELINE, HEALTH_SCORE)  # not learned models; always reported


def make_pipeline(columns, estimator) -> Pipeline:
    """Scaling and one-hot encoding sit inside the Pipeline, so they learn from training rows only."""
    numeric = [c for c in columns if c != "plan_type"]
    transforms = [("numeric", StandardScaler(), numeric)]
    if "plan_type" in columns:
        transforms.append(("plan", OneHotEncoder(handle_unknown="ignore"), ["plan_type"]))
    return Pipeline([
        ("preprocess", ColumnTransformer(transforms, sparse_threshold=0)),  # dense for boosting
        ("classifier", clone(estimator)),
    ])


def model_candidates():
    return {
        "Logistic Regression": LogisticRegression(max_iter=2000, random_state=SEED),
        "Decision Tree": DecisionTreeClassifier(max_depth=6, min_samples_leaf=40, random_state=SEED),
        "Random Forest": RandomForestClassifier(n_estimators=100, max_depth=12,
                                                min_samples_leaf=20, random_state=SEED, n_jobs=1),
        # Three boosting settings fixed in advance (DECISIONS.md), not a search.
        "Gradient Boosting (default)": HistGradientBoostingClassifier(random_state=SEED),
        "Gradient Boosting (shallow)": HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=200, random_state=SEED),
        "Gradient Boosting (regularised)": HistGradientBoostingClassifier(
            max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=1.0, random_state=SEED),
    }


def health_score(df: pd.DataFrame) -> np.ndarray:
    """Rule-based churn risk a customer-success team could run without any model.

    Equal-weight mean of three within-month percentile ranks: low usage, payment
    failures, support tickets. Ranks compare accounts in the same month only, so the
    rule needs no fitting and uses no labels or other months.
    """
    def rank(col):
        return df.groupby("month")[col].rank(pct=True)
    usage_risk = 1 - (rank("sessions") + rank("feature_usage_score")) / 2
    return ((usage_risk + rank("payment_failures") + rank("support_tickets")) / 3).to_numpy()


def candidate_specs():
    """(feature group, model name) -> (unfitted model, input columns)."""
    # The Dummy ignores its input; tenure_month is only a placeholder column.
    specs = {BASELINE: (DummyClassifier(strategy="prior"), ["tenure_month"]),
             HEALTH_SCORE: None}  # a fixed rule: no model, nothing to fit
    for group, columns in FEATURE_GROUPS.items():
        for name, estimator in model_candidates().items():
            specs[group, name] = (make_pipeline(columns, estimator), columns)
    return specs


def scored_rows(test: pd.DataFrame) -> pd.DataFrame:
    """Identifiers and label of the scored rows, plus a fixed random tie-breaker."""
    rows = test[["user_id", "month", TARGET]].reset_index(drop=True)
    rows["tie_breaker"] = np.random.default_rng(SEED).random(len(rows))
    return rows


def fit_and_score(train: pd.DataFrame, test: pd.DataFrame, keys=None):
    """Fit candidates on train and score test.

    Returns (rows, scores): `rows` holds the test identifiers, label and a fixed random
    tie-breaker; `scores` maps each (group, model) key to its predicted churn risk.
    """
    specs = candidate_specs()
    rows = scored_rows(test)
    scores = {}
    for key in keys or specs:
        if key == HEALTH_SCORE:
            scores[key] = health_score(test)
            continue
        model, columns = specs[key]
        model.fit(train[columns], train[TARGET])
        scores[key] = model.predict_proba(test[columns])[:, 1]
    return rows, scores
