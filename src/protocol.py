"""Evaluation protocol: rolling-origin backtest (primary), later holdout, and
customer-clustered bootstrap intervals. Reasons are in DECISIONS.md.
"""
import numpy as np
import pandas as pd

from config import (SEED, TARGET, GAP_MONTHS, BACKTEST_WINDOWS, HOLDOUT_WINDOW,
                    N_BOOTSTRAP, CI_QUANTILES, CONTRASTS)
from src.data import check_split
from src.metrics import evaluate
from src.models import REFERENCES, fit_and_score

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
    """Per feature group, pick the model with the highest mean backtest AP.

    The Dummy and the health-score rule are references, so they are always kept.
    """
    summary = folds.groupby(["features", "model"], sort=False)[CI_METRICS].agg(["mean", "std"])
    summary.columns = [f"{metric}_{stat}" for metric, stat in summary.columns]
    summary = summary.reset_index()
    is_reference = summary["features"].isin([group for group, _ in REFERENCES])
    best = (summary[~is_reference]
            .sort_values(["average_precision_mean", "model"], ascending=[False, True])
            .drop_duplicates("features"))
    summary["selected"] = summary.index.isin(best.index) | is_reference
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


def interval_row(estimate, draws, share_above_zero=np.nan, **labels) -> dict:
    """One output row: point estimate plus the percentile interval of its bootstrap draws."""
    low, high = draws.quantile(CI_QUANTILES)
    return {**labels, "estimate": estimate, "ci_low": low, "ci_high": high,
            "share_above_zero": share_above_zero}


def intervals(point: pd.DataFrame, reps: pd.DataFrame, period: str) -> pd.DataFrame:
    """Intervals for each bootstrapped model and for the paired contrasts between them."""
    point = point.merge(reps[["features", "model"]].drop_duplicates()).set_index("features")
    reps = reps.set_index(["features", "replicate"])
    out = []
    for group in point.index:
        name = f"{group} ({point.loc[group, 'model']})"
        for m in CI_METRICS:
            out.append(interval_row(point.loc[group, m], reps.loc[group, m],
                                    period=period, role="model", comparison=name, metric=m))
    for a, b, role in CONTRASTS:
        for m in CI_METRICS:
            diff = reps.loc[a, m] - reps.loc[b, m]  # same draws for both models: paired
            out.append(interval_row(point.loc[a, m] - point.loc[b, m], diff, float((diff > 0).mean()),
                                    period=period, role=role, comparison=f"{a} - {b}", metric=m))
    return pd.DataFrame(out)


def backtest_stage(eligible: pd.DataFrame, rng) -> dict:
    """Primary evidence: rolling backtest, model choice, pooled metrics and intervals."""
    folds, rows, scores = run_backtest(eligible)
    selection = select_models(folds)
    chosen = list(selection.loc[selection["selected"], ["features", "model"]]
                  .itertuples(index=False, name=None))
    point = as_table(metrics_by_candidate(rows, scores), period="backtest_pooled")
    reps = bootstrap(rows, {key: scores[key] for key in chosen}, rng)
    return {"backtest_folds": folds, "model_selection": selection, "results": point,
            "intervals": intervals(point, reps, "backtest_pooled"), "chosen": chosen}


def holdout_stage(eligible: pd.DataFrame, chosen: list, rng) -> dict:
    """Later check: refit the chosen models on all months up to the gap, score once."""
    rows, scores = fit_and_score(*window_split(eligible, *HOLDOUT_WINDOW), keys=chosen)
    point = as_table(metrics_by_candidate(rows, scores), period="holdout")
    return {"results": point, "intervals": intervals(point, bootstrap(rows, scores, rng), "holdout")}


def run_protocol(eligible: pd.DataFrame) -> dict:
    """Run both stages and return every output table by file name."""
    rng = np.random.default_rng(SEED)
    backtest = backtest_stage(eligible, rng)
    holdout = holdout_stage(eligible, backtest["chosen"], rng)
    return {
        "backtest_folds": backtest["backtest_folds"],
        "model_selection": backtest["model_selection"],
        "results": pd.concat([backtest["results"], holdout["results"]], ignore_index=True),
        "intervals": pd.concat([backtest["intervals"], holdout["intervals"]], ignore_index=True),
    }
