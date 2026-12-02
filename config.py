"""Reproducible EAS 510 customer-month churn experiment settings."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SEED = 42
TARGET = "churned_next_month"
DATASET_ID = "arti199919/synthetic-saas-churn-sample"
RAW_DATA = PROJECT_ROOT / "data" / "raw" / "user_monthly.parquet"
SAMPLE_DATA = PROJECT_ROOT / "data" / "sample" / "customer_months.csv"

BILLING_FEATURES = ["tenure_month", "plan_type", "monthly_price", "payment_failures"]
ENGAGEMENT_FEATURES = ["sessions", "feature_usage_score", "active_seats"]
FEATURE_GROUPS = {
    "billing": BILLING_FEATURES,
    "engagement": ENGAGEMENT_FEATURES,
    "combined": BILLING_FEATURES + ENGAGEMENT_FEATURES,
}

# Evaluation protocol (see docs/decisions.md). Windows are inclusive first/last months.
# Each window is scored by models trained on all months up to GAP_MONTHS before it,
# so no training label (next-month churn) falls inside the scored window.
GAP_MONTHS = 1
BACKTEST_WINDOWS = [  # rolling origin: primary evidence
    ("2024-07-01", "2024-09-01"),
    ("2024-10-01", "2024-12-01"),
    ("2025-01-01", "2025-03-01"),
    ("2025-04-01", "2025-06-01"),
]
HOLDOUT_WINDOW = ("2025-08-01", "2025-11-01")  # later check; inspected during development
TOP_FRACTIONS = (0.10, 0.20)  # monthly customer-success review capacity
N_BOOTSTRAP = 1000
CONTRASTS = [("combined", "billing"), ("engagement", "billing"), ("combined", "engagement")]
