"""Ranking metrics for rare churn under a fixed monthly review capacity."""
import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score

from config import TOP_FRACTIONS


def top_share_masks(months, scores, tie_breaker, fractions=TOP_FRACTIONS) -> dict:
    """For each capacity, flag the highest-risk share of accounts within each month.

    Customer success has a fixed review capacity per month. Equal scores (e.g. the
    Dummy) are ordered by a fixed random tie-breaker, so the draw is reproducible.
    """
    order = np.lexsort((tie_breaker, -scores, months))
    sorted_months = months[order]
    starts = np.flatnonzero(np.r_[True, sorted_months[1:] != sorted_months[:-1]])
    sizes = np.diff(np.r_[starts, len(order)])
    rank_in_month = np.arange(len(order)) - np.repeat(starts, sizes)
    masks = {}
    for fraction in fractions:
        capacity = np.ceil(np.round(sizes * fraction, 9)).astype(int)  # round avoids 38.0000001
        mask = np.zeros(len(order), dtype=bool)
        mask[order[rank_in_month < np.repeat(capacity, sizes)]] = True
        masks[fraction] = mask
    return masks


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
    for fraction, chosen in top_share_masks(months, scores, tie_breaker).items():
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
