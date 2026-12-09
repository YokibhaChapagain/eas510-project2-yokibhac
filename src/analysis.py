"""Planned descriptive analyses of the selected full model (see DECISIONS.md).

They describe how one model behaves: workload, calibration, who it misses, and which
signals it relies on. Nothing here is used to change models or features, and none of it
shows that acting on a signal would prevent churn.
"""
import numpy as np
import pandas as pd

from config import (SEED, TARGET, FEATURE_GROUPS, TOP_FRACTIONS, BACKTEST_WINDOWS, HOLDOUT_WINDOW,
                    ANALYSIS_FEATURES, ANALYSIS_FRACTION, CALIBRATION_BANDS, N_PERMUTATIONS,
                    PROFILE_COLUMNS)
from src.data import window_split
from src.metrics import capacity_label, evaluate, month_index, top_share_masks
from src.models import HEALTH_SCORE, candidate_specs, scored_rows

LOGISTIC = "Logistic Regression"
COLUMNS = FEATURE_GROUPS[ANALYSIS_FEATURES]


def analysed_model(selection: pd.DataFrame) -> str:
    """The model selected for the full feature set: the one every analysis describes."""
    is_analysed = selection["selected"] & (selection["features"] == ANALYSIS_FEATURES)
    return selection.loc[is_analysed, "model"].iloc[0]


def fit_on_window(eligible: pd.DataFrame, first: str, last: str, model_name: str = LOGISTIC):
    """Fit the full-feature model on the window's training months; return it and the scored rows."""
    train, test = window_split(eligible, first, last)
    model, _ = candidate_specs()[ANALYSIS_FEATURES, model_name]
    return model.fit(train[COLUMNS], train[TARGET]), test


def operations_table(results: pd.DataFrame, selection: pd.DataFrame) -> pd.DataFrame:
    """Turn metrics into the monthly workload a customer-success team would see."""
    chosen = results.merge(selection.loc[selection["selected"], ["features", "model"]])
    out = []
    for row in chosen.to_dict("records"):
        health = chosen[(chosen["period"] == row["period"])
                        & (chosen["features"] == HEALTH_SCORE[0])].iloc[0]
        months = row["scored_months"]
        for fraction in TOP_FRACTIONS:
            pct = round(fraction * 100)
            caught, reviewed = row[f"captured_at_top{pct}"], row[f"selected_at_top{pct}"]
            out.append({
                "period": row["period"], "features": row["features"], "model": row["model"],
                "capacity": capacity_label(fraction),
                "reviews_per_month": reviewed / months,
                "churners_per_month": row["total_churners"] / months,
                "caught_per_month": caught / months,
                "missed_per_month": (row["total_churners"] - caught) / months,
                "reviews_per_churner_caught": reviewed / caught if caught else np.nan,
                "lift_vs_random": row[f"recall_at_top{pct}"] / fraction,
                "extra_caught_per_month_vs_health_score":
                    (caught - health[f"captured_at_top{pct}"]) / months,
            })
    return pd.DataFrame(out)


def calibration_table(rows: pd.DataFrame, scores: np.ndarray) -> pd.DataFrame:
    """Compare predicted and actual churn in equal-sized risk bands (1 = lowest risk).

    Answers "when the model says 5%, do about 5% churn?" and shows how concentrated risk is.
    """
    df = pd.DataFrame({"predicted": scores, "churned": rows[TARGET].to_numpy()})
    df["risk_band"] = pd.qcut(df["predicted"].rank(method="first"), CALIBRATION_BANDS,
                              labels=range(1, CALIBRATION_BANDS + 1))
    table = df.groupby("risk_band", observed=True).agg(
        customer_months=("churned", "size"), churners=("churned", "sum"),
        mean_predicted=("predicted", "mean"), actual_rate=("churned", "mean")).reset_index()
    table["share_of_all_churners"] = table["churners"] / table["churners"].sum()
    return table


def error_tables(rows: pd.DataFrame, scores: np.ndarray, eligible: pd.DataFrame):
    """Who is selected, caught and missed at ANALYSIS_FRACTION capacity.

    Returns (by plan, churner profiles). Small groups are shown with counts so they are
    not over-read.
    """
    detail = rows.merge(eligible[["user_id", "month", "plan_type", *PROFILE_COLUMNS]],
                        on=["user_id", "month"], how="left", validate="one_to_one")
    selected = top_share_masks(month_index(rows["month"]), scores,
                               rows["tie_breaker"].to_numpy())[ANALYSIS_FRACTION]
    detail["selected"] = selected
    detail["churner"] = detail[TARGET] == 1
    detail["caught"] = detail["selected"] & detail["churner"]

    by_plan = detail.groupby("plan_type", observed=True).agg(
        customer_months=("selected", "size"), selected=("selected", "sum"),
        churners=("churner", "sum"), caught=("caught", "sum")).reset_index()
    by_plan["share_of_accounts"] = by_plan["customer_months"] / by_plan["customer_months"].sum()
    by_plan["share_of_selected"] = by_plan["selected"] / by_plan["selected"].sum()
    by_plan["recall"] = by_plan["caught"] / by_plan["churners"]

    groups = {"caught churners": detail["caught"],
              "missed churners": detail["churner"] & ~detail["selected"],
              "all accounts": pd.Series(True, index=detail.index)}
    profiles = pd.DataFrame([{"group": name, "customer_months": int(mask.sum()),
                              **detail.loc[mask, PROFILE_COLUMNS].mean().to_dict()}
                             for name, mask in groups.items()])
    return by_plan, profiles


def feature_names(pipeline) -> list:
    """Readable names after preprocessing, e.g. 'sessions' or 'plan_type_Pro'."""
    return [name.split("__", 1)[1] for name in pipeline["preprocess"].get_feature_names_out()]


def coefficient_table(eligible: pd.DataFrame) -> pd.DataFrame:
    """Standardised Logistic Regression coefficients for every training window.

    Numeric inputs are scaled, so a coefficient is the change in log-odds of churn per
    one standard deviation. Showing each fit tells whether a signal's direction is stable.
    """
    windows = {f"backtest_fold_{i}": w for i, w in enumerate(BACKTEST_WINDOWS, start=1)}
    windows["later_period"] = HOLDOUT_WINDOW
    fits = {}
    for label, (first, last) in windows.items():
        model, _ = fit_on_window(eligible, first, last)
        fits[label] = pd.Series(model["classifier"].coef_[0], index=feature_names(model))
    table = pd.DataFrame(fits)
    table["mean"] = table[list(windows)].mean(axis=1)
    signs = np.sign(table[list(windows)])
    table["same_sign_in_all_fits"] = signs.eq(signs.iloc[:, 0], axis=0).all(axis=1)
    return (table.sort_values("mean", key=np.abs, ascending=False)
            .rename_axis("feature").reset_index())


def permutation_table(eligible: pd.DataFrame, model_name: str) -> pd.DataFrame:
    """How much the pooled backtest ranking worsens when one input is shuffled.

    Each window's model is fitted once; one column of its scored rows is then shuffled
    and the rows re-scored. A larger drop means the ranking leans more on that signal.
    """
    rng = np.random.default_rng(SEED)
    fitted, parts = [], []
    for first, last in BACKTEST_WINDOWS:
        model, test = fit_on_window(eligible, first, last, model_name)
        fitted.append((model, test[COLUMNS]))
        parts.append(scored_rows(test))
    rows = pd.concat(parts, ignore_index=True)

    def pooled_metrics(shuffled=None):
        scores = np.concatenate([
            model.predict_proba(test if shuffled is None
                                else test.assign(**{shuffled: rng.permutation(test[shuffled].to_numpy())}))[:, 1]
            for model, test in fitted])
        return pd.Series(evaluate(rows[TARGET], rows["month"], rows["tie_breaker"].to_numpy(),
                                  scores, extra=False))

    base = pooled_metrics()
    out = []
    for column in COLUMNS:
        drops = pd.DataFrame([base - pooled_metrics(column) for _ in range(N_PERMUTATIONS)])
        out.append({"feature": column, "model": model_name,
                    **{f"drop_in_{m}_mean": drops[m].mean() for m in drops},
                    "drop_in_recall_at_top10_std": drops["recall_at_top10"].std()})
    return pd.DataFrame(out).sort_values("drop_in_recall_at_top10_mean", ascending=False)


def run_analysis(eligible: pd.DataFrame, selection: pd.DataFrame, results: pd.DataFrame,
                 scored: dict) -> dict:
    """All analysis tables by file name. `scored` maps period -> (rows, scores by candidate)."""
    model_name = analysed_model(selection)
    key = (ANALYSIS_FEATURES, model_name)
    calibration, by_plan, profiles = [], [], []
    for period, (rows, scores) in scored.items():
        labels = {"period": period, "model": model_name}
        plan, profile = error_tables(rows, scores[key], eligible)
        calibration.append(calibration_table(rows, scores[key]).assign(**labels))
        by_plan.append(plan.assign(**labels))
        profiles.append(profile.assign(**labels))
    return {
        "operations": operations_table(results, selection),
        "calibration": pd.concat(calibration, ignore_index=True),
        "errors_by_plan": pd.concat(by_plan, ignore_index=True),
        "churner_profiles": pd.concat(profiles, ignore_index=True),
        "coefficients": coefficient_table(eligible),
        "permutation_importance": permutation_table(eligible, model_name),
    }
