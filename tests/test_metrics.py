"""Top-share selection and ranking metrics."""
import numpy as np

from src.metrics import top_share_masks, evaluate


def test_top_share_selects_ceiling_of_fraction_within_each_month():
    months = np.array([0] * 10 + [1] * 25)
    scores = np.arange(35, dtype=float)
    mask = top_share_masks(months, scores, np.zeros(35))[0.10]
    assert mask[:10].sum() == 1 and mask[9]          # ceil(10 * 0.1) = 1, the highest score
    assert mask[10:].sum() == 3 and mask[-3:].all()  # ceil(25 * 0.1) = 3


def test_evaluate_counts_captured_churners():
    y = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 1])
    months = np.full(10, "2024-01-01", dtype="datetime64[ns]")
    scores = np.linspace(1, 0, 10)  # first row ranked highest
    m = evaluate(y, months, np.zeros(10), scores)
    assert m["recall_at_top10"] == 0.5 and m["captured_at_top10"] == 1
    assert m["precision_at_top10"] == 1.0
