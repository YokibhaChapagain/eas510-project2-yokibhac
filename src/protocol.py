"""Evaluation protocol: rolling-origin backtest (primary), later holdout, and
customer-clustered bootstrap intervals. Decisions are logged in docs/decisions.md.
"""
import numpy as np
import pandas as pd

from config import (SEED, TARGET, GAP_MONTHS, BACKTEST_WINDOWS, HOLDOUT_WINDOW,
                    N_BOOTSTRAP, CONTRASTS)
from src.pipeline import BASELINE, check_split, fit_and_score, evaluate

CI_METRICS = ["average_precision", "recall_at_top10", "recall_at_top20"]


def window_split(eligible: pd.DataFrame, first: str, last: str):
    """Train on every month up to GAP_MONTHS before the window; score the window."""
    first, last = pd.Timestamp(first), pd.Timestamp(last)
    cutoff = first - pd.DateOffset(months=GAP_MONTHS + 1)
    train = eligible[eligible["month"] <= cutoff]
    test = eligible[eligible["month"].between(first, last)]
    check_split(train, test)
    return train, test


def metrics_by_candidate(rows: pd.DataFrame, scores: dict, extra=True) -> dict:
    """Metrics for every candidate on the same scored rows."""
    return {key: evaluate(rows[TARGET], rows["month"], rows["tie_breaker"].to_numpy(), s, extra)
            for key, s in scores.items()}


def as_table(metrics: dict, **labels) -> pd.DataFrame:
    return pd.DataFrame([{**labels, "features": g, "model": m, **values}
                         for (g, m), values in metrics.items()])


def run_backtest(eligible: pd.DataFrame):
    """Score every candidate on each rolling window; also pool the out-of-time predictions."""
    fold_tables, all_rows, all_scores = [], [], {}
    for fold, (first, last) in enumerate(BACKTEST_WINDOWS, start=1):
        rows, scores = fit_and_score(*window_split(eligible, first, last))
        fold_tables.append(as_table(metrics_by_candidate(rows, scores),
                                    fold=fold, first_month=first, last_month=last))
        all_rows.append(rows)
        for key, s in scores.items():
            all_scores.setdefault(key, []).append(s)
    pooled_rows = pd.concat(all_rows, ignore_index=True)
    pooled_scores = {key: np.concatenate(parts) for key, parts in all_scores.items()}
    return pd.concat(fold_tables, ignore_index=True), pooled_rows, pooled_scores


def select_models(folds: pd.DataFrame) -> pd.DataFrame:
    """Per feature group, pick the model with the highest mean backtest AP."""
    summary = folds.groupby(["features", "model"], sort=False)[CI_METRICS].agg(["mean", "std"])
    summary.columns = [f"{metric}_{stat}" for metric, stat in summary.columns]
    summary = summary.reset_index()
    best = (summary[summary["features"] != BASELINE[0]]
            .sort_values(["average_precision_mean", "model"], ascending=[False, True])
            .drop_duplicates("features"))
    summary["selected"] = summary.index.isin(best.index) | (summary["features"] == BASELINE[0])
    return summary


def bootstrap(rows: pd.DataFrame, scores: dict, rng) -> pd.DataFrame:
    """Resample whole customers (their rows are not independent) and re-score all candidates.

    Every candidate is scored on the same resample, so differences between them are paired.
    """
    codes = pd.factorize(rows["user_id"])[0]
    order = np.argsort(codes, kind="stable")
    rows_of_customer = np.split(order, np.cumsum(np.bincount(codes))[:-1])
    n = len(rows_of_customer)
    y, months, ties = rows[TARGET].to_numpy(), rows["month"].to_numpy(), rows["tie_breaker"].to_numpy()
    replicates = []
    for b in range(N_BOOTSTRAP):
        idx = np.concatenate([rows_of_customer[c] for c in rng.integers(0, n, n)])
        for (group, model), s in scores.items():
            values = evaluate(y[idx], months[idx], ties[idx], s[idx], extra=False)
            replicates.append({"replicate": b, "features": group, "model": model,
                               **{m: values[m] for m in CI_METRICS}})
    return pd.DataFrame(replicates)


def intervals(point: pd.DataFrame, reps: pd.DataFrame, period: str) -> pd.DataFrame:
    """95% percentile intervals per bootstrapped model and for paired feature-group contrasts."""
    point = point.merge(reps[["features", "model"]].drop_duplicates()).set_index("features")
    reps = reps.set_index(["features", "replicate"])
    out = []
    for group in point.index:
        for m in CI_METRICS:
            low, high = reps.loc[group, m].quantile([0.025, 0.975])
            out.append({"period": period, "comparison": f"{group} ({point.loc[group, 'model']})",
                        "metric": m, "estimate": point.loc[group, m], "ci_low": low, "ci_high": high,
                        "share_above_zero": np.nan})
    for a, b in CONTRASTS:
        for m in CI_METRICS:
            diff = reps.loc[a, m] - reps.loc[b, m]
            low, high = diff.quantile([0.025, 0.975])
            out.append({"period": period, "comparison": f"{a} - {b}", "metric": m,
                        "estimate": point.loc[a, m] - point.loc[b, m], "ci_low": low,
                        "ci_high": high, "share_above_zero": float((diff > 0).mean())})
    return pd.DataFrame(out)


def run_protocol(eligible: pd.DataFrame) -> dict:
    """Run the full protocol and return every output table by file name."""
    rng = np.random.default_rng(SEED)
    folds, pooled_rows, pooled_scores = run_backtest(eligible)
    selection = select_models(folds)
    chosen = list(selection.loc[selection["selected"], ["features", "model"]].itertuples(index=False, name=None))

    # Primary: pooled out-of-time predictions from the rolling backtest.
    backtest_point = as_table(metrics_by_candidate(pooled_rows, pooled_scores), period="backtest_pooled")
    backtest_reps = bootstrap(pooled_rows, {k: pooled_scores[k] for k in chosen}, rng)
    backtest_ci = intervals(backtest_point, backtest_reps, "backtest_pooled")

    # Later holdout: refit the chosen models on all months up to the gap, score once.
    rows, scores = fit_and_score(*window_split(eligible, *HOLDOUT_WINDOW), keys=chosen)
    holdout_point = as_table(metrics_by_candidate(rows, scores), period="holdout")
    holdout_ci = intervals(holdout_point, bootstrap(rows, scores, rng), "holdout")

    return {
        "backtest_folds": folds,
        "model_selection": selection,
        "results": pd.concat([backtest_point, holdout_point], ignore_index=True),
        "intervals": pd.concat([backtest_ci, holdout_ci], ignore_index=True),
    }
