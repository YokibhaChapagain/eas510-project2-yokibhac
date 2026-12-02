"""Rule-based health score."""
import numpy as np
import pandas as pd

from src.models import health_score


def test_health_score_ranks_within_month_and_flags_unhealthy_accounts():
    df = pd.DataFrame({
        "month": pd.to_datetime(["2024-01-01"] * 3 + ["2024-02-01"] * 3),
        "sessions": [1, 20, 40, 1000, 2000, 3000],          # February values are far larger
        "feature_usage_score": [5, 50, 90, 500, 600, 700],
        "payment_failures": [2, 0, 0, 2, 0, 0],
        "support_tickets": [5, 1, 0, 5, 1, 0],
    })
    risk = health_score(df)
    assert risk[0] > risk[1] > risk[2]            # low usage, failures, tickets => higher risk
    assert np.allclose(risk[:3], risk[3:])         # same ordering within month => same scores
