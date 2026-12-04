"""Decision layer: three ways to order the monthly review list, and why accounts are on it.

The strategies, the profile rule and the comparisons were fixed before running (see
DECISIONS.md). Everything here describes the selected full model. A "reason" says what
pushes the model's risk estimate up for an account; it is not a cause of churn, and
nothing here shows that contacting an account would keep it.
"""
import numpy as np
import pandas as pd

from config import (SEED, TARGET, RAW_FEATURES, FEATURE_GROUPS, TOP_FRACTIONS, BACKTEST_WINDOWS,
                    HOLDOUT_WINDOW, N_BOOTSTRAP, ANALYSIS_FEATURES, ANALYSIS_FRACTION,
                    REVENUE_COLUMN, STRATEGY_CONTRASTS, SIGNAL_GROUPS, PROFILE_DOMINANCE, N_REASONS)
from src.analysis import LOGISTIC, feature_names
from src.data import window_split
from src.metrics import customer_resamples, month_index, top_share_masks
from src.models import HEALTH_SCORE, candidate_specs

OUTCOMES = ["recall", "revenue_share"]
NO_SIGNAL = "account traits only"  # risk comes from plan, price or tenure, not behaviour
PROFILE_SIGNALS = ["sessions", "feature_usage_score", "payment_failures", "support_tickets"]


def strategy_scores(detail: pd.DataFrame, risk: np.ndarray, rule: np.ndarray) -> dict:
    """The three orderings compared. Revenue-weighting is expected monthly revenue at risk."""
    return {"risk_only": risk,
            "revenue_weighted": risk * detail[REVENUE_COLUMN].to_numpy(),
            "health_rule": rule}


def outcomes(selected, churner, revenue) -> dict:
    """Share of churners, and of churning monthly revenue, that the list reaches."""
    caught = selected & churner
    return {"recall": caught.sum() / churner.sum(),
            "revenue_share": revenue[caught].sum() / revenue[churner].sum()}


def strategy_table(detail: pd.DataFrame, strategies: dict) -> pd.DataFrame:
    """What each ordering catches at each capacity, in accounts and in monthly revenue."""
    months, ties = month_index(detail["month"]), detail["tie_breaker"].to_numpy()
    churner = (detail[TARGET] == 1).to_numpy()
    revenue = detail[REVENUE_COLUMN].to_numpy()
    n_months = len(np.unique(months))
    out = []
    for name, scores in strategies.items():
        for fraction, selected in top_share_masks(months, scores, ties).items():
            caught = selected & churner
            plan_mix = detail.loc[selected, "plan_type"].value_counts(normalize=True)
            out.append({
                "strategy": name, "capacity": f"top{round(fraction * 100)}%",
                "reviews_per_month": selected.sum() / n_months,
                "caught_per_month": caught.sum() / n_months,
                "revenue_caught_per_month": revenue[caught].sum() / n_months,
                "churning_revenue_per_month": revenue[churner].sum() / n_months,
                **outcomes(selected, churner, revenue),
                "mean_price_on_list": revenue[selected].mean(),
                **{f"list_share_{plan}": share for plan, share in plan_mix.sort_index().items()},
            })
    return pd.DataFrame(out)


def strategy_intervals(detail: pd.DataFrame, strategies: dict, rng) -> pd.DataFrame:
    """Customer-clustered bootstrap intervals for each ordering and the paired differences."""
    months, ties = month_index(detail["month"]), detail["tie_breaker"].to_numpy()
    churner = (detail[TARGET] == 1).to_numpy()
    revenue = detail[REVENUE_COLUMN].to_numpy()

    def measure(idx):
        values = {}
        for name, scores in strategies.items():
            masks = top_share_masks(months[idx], scores[idx], ties[idx])
            for fraction, selected in masks.items():
                for metric, value in outcomes(selected, churner[idx], revenue[idx]).items():
                    values[name, f"top{round(fraction * 100)}%", metric] = value
        return values

    point = pd.Series(measure(np.arange(len(detail))))
    draws = pd.DataFrame([measure(idx) for idx in
                          customer_resamples(detail["user_id"], rng, N_BOOTSTRAP)])
    out = []
    for capacity in (f"top{round(f * 100)}%" for f in TOP_FRACTIONS):
        for metric in OUTCOMES:
            for name in strategies:
                key = (name, capacity, metric)
                low, high = draws[key].quantile([0.025, 0.975])
                out.append({"capacity": capacity, "metric": metric, "comparison": name,
                            "estimate": point[key], "ci_low": low, "ci_high": high,
                            "share_above_zero": np.nan})
            for a, b in STRATEGY_CONTRASTS:
                diff = draws[a, capacity, metric] - draws[b, capacity, metric]  # paired draws
                low, high = diff.quantile([0.025, 0.975])
                out.append({"capacity": capacity, "metric": metric, "comparison": f"{a} - {b}",
                            "estimate": point[a, capacity, metric] - point[b, capacity, metric],
                            "ci_low": low, "ci_high": high,
                            "share_above_zero": float((diff > 0).mean())})
    return pd.DataFrame(out)


def signal_contributions(eligible: pd.DataFrame, windows: list) -> pd.DataFrame:
    """How much each input moves an account's log-odds of churn away from the average account.

    Coefficient times the account's standardised value, from the Logistic Regression
    fitted on the same training months as the scores. Rows follow the scored rows.
    """
    columns = FEATURE_GROUPS[ANALYSIS_FEATURES]
    parts = []
    for first, last in windows:
        train, test = window_split(eligible, first, last)
        model, _ = candidate_specs()[ANALYSIS_FEATURES, LOGISTIC]
        model.fit(train[columns], train[TARGET])
        scaled = model["preprocess"].transform(test[columns])
        parts.append(pd.DataFrame(scaled * model["classifier"].coef_[0], columns=feature_names(model)))
    return pd.concat(parts, ignore_index=True)


def assign_profiles(contributions: pd.DataFrame) -> pd.Series:
    """Label each account by the signal group that adds most risk.

    A group names the profile only if it explains at least PROFILE_DOMINANCE of the risk
    added by all groups; otherwise the account is "mixed". A fixed rule, not a clustering,
    so it cannot be tuned and a team can read it.
    """
    added = pd.DataFrame({group: contributions[columns].sum(axis=1)
                          for group, columns in SIGNAL_GROUPS.items()}).clip(lower=0)
    total = added.sum(axis=1)
    dominant = added.max(axis=1) >= PROFILE_DOMINANCE * total
    profile = added.idxmax(axis=1).where(dominant, "mixed")
    return profile.where(total > 0, NO_SIGNAL)


def top_reasons(contributions: pd.DataFrame) -> pd.Series:
    """The N_REASONS inputs that raise each account's risk most, e.g. 'sessions (+0.8)'.

    Plan is left out: it is a baseline level, not a departure from the average account.
    """
    numeric = contributions.loc[:, ~contributions.columns.str.startswith("plan_type_")]

    def describe(row):
        top = row[row > 0].nlargest(N_REASONS)
        return "; ".join(f"{name} ({value:+.2f})" for name, value in top.items())
    return numeric.apply(describe, axis=1)


def priority_list(detail: pd.DataFrame, strategies: dict, contributions: pd.DataFrame,
                  profiles: pd.Series) -> pd.DataFrame:
    """The latest month's review list: every account any strategy would select.

    This is what a team would see, so the outcome label is deliberately left out.
    """
    months, ties = month_index(detail["month"]), detail["tie_breaker"].to_numpy()
    table = detail[["month", "user_id", *RAW_FEATURES]].copy()
    table["churn_risk"] = strategies["risk_only"]
    table["revenue_at_risk"] = strategies["revenue_weighted"]
    for name, scores in strategies.items():
        table[f"on_{name}_list"] = top_share_masks(months, scores, ties)[ANALYSIS_FRACTION]
    table["profile"] = profiles
    latest = (table["month"] == table["month"].max()).to_numpy()
    listed = table.filter(like="on_").any(axis=1).to_numpy() & latest
    table["risk_rank"] = table.loc[latest, "churn_risk"].rank(ascending=False, method="first")
    table = table[listed].assign(top_reasons=top_reasons(contributions[listed]))
    return table.sort_values("risk_rank").astype({"risk_rank": int})


def profile_table(detail: pd.DataFrame, risk: np.ndarray, profiles: pd.Series) -> pd.DataFrame:
    """Size, observed churn and typical signals of each profile on the risk-only list."""
    selected = top_share_masks(month_index(detail["month"]), risk,
                               detail["tie_breaker"].to_numpy())[ANALYSIS_FRACTION]
    listed = detail[selected].assign(profile=profiles[selected])
    measures = dict(accounts=(TARGET, "size"), churners=(TARGET, "sum"), churn_rate=(TARGET, "mean"),
                    **{f"mean_{c}": (c, "mean") for c in [REVENUE_COLUMN, *PROFILE_SIGNALS]})
    table = listed.groupby("profile").agg(**measures).reset_index()
    table["share_of_list"] = table["accounts"] / len(listed)
    everyone = detail.assign(profile="all accounts (reference)").groupby("profile").agg(**measures)
    return pd.concat([table.sort_values("accounts", ascending=False), everyone.reset_index()],
                     ignore_index=True)


def run_decisions(eligible: pd.DataFrame, selection: pd.DataFrame, scored: dict) -> dict:
    """All decision-layer tables by file name. `scored` maps period -> (rows, scores)."""
    is_analysed = selection["selected"] & (selection["features"] == ANALYSIS_FEATURES)
    key = (ANALYSIS_FEATURES, selection.loc[is_analysed, "model"].iloc[0])
    windows = {"backtest_pooled": BACKTEST_WINDOWS, "holdout": [HOLDOUT_WINDOW]}
    rng = np.random.default_rng(SEED)
    tables = {"strategies": [], "strategy_intervals": [], "health_profiles": []}
    for period, (rows, scores) in scored.items():
        detail = rows.merge(eligible[["user_id", "month", *RAW_FEATURES]],
                            on=["user_id", "month"], how="left", validate="one_to_one")
        strategies = strategy_scores(detail, scores[key], scores[HEALTH_SCORE])
        contributions = signal_contributions(eligible, windows[period])
        profiles = assign_profiles(contributions)
        tables["strategies"].append(strategy_table(detail, strategies))
        tables["strategy_intervals"].append(strategy_intervals(detail, strategies, rng))
        tables["health_profiles"].append(profile_table(detail, strategies["risk_only"], profiles))
        for table in tables.values():
            table[-1].insert(0, "period", period)
    out = {name: pd.concat(parts, ignore_index=True) for name, parts in tables.items()}
    # The list a team would work from: the most recent scored month.
    out["priority_list"] = priority_list(detail, strategies, contributions, profiles)
    return out
