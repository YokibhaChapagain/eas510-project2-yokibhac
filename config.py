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
EXPERIENCE_FEATURES = ["support_tickets", "nps_score", "product_incident"]
RAW_FEATURES = BILLING_FEATURES + ENGAGEMENT_FEATURES + EXPERIENCE_FEATURES

# Usage trends (H2), built in src/features.py from the same customer's earlier months.
TREND_SOURCES = ["sessions", "feature_usage_score"]
TREND_WINDOW = 3  # months in the customer's own "normal" level
TREND_FEATURES = [f"{col}_{kind}" for col in TREND_SOURCES
                  for kind in ("change_1m", "vs_prior3m")] + ["has_history"]

# Ladder: each step adds one source of information to the previous one.
_COMBINED = BILLING_FEATURES + ENGAGEMENT_FEATURES
FEATURE_GROUPS = {
    "billing": BILLING_FEATURES,
    "engagement": ENGAGEMENT_FEATURES,  # reference, not a ladder step
    "combined": _COMBINED,
    "combined_trends": _COMBINED + TREND_FEATURES,
    "all": _COMBINED + TREND_FEATURES + EXPERIENCE_FEATURES,
    # Sensitivity: monthly NPS for every account is unrealistic in practice.
    "all_no_nps": _COMBINED + TREND_FEATURES + ["support_tickets", "product_incident"],
}

# Evaluation protocol (see DECISIONS.md). Windows are inclusive first/last months.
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
CI_QUANTILES = (0.025, 0.975)  # 95% percentile interval
# Paired comparisons (a - b). "declared" ones were fixed before running; see DECISIONS.md.
CONTRASTS = [
    ("combined", "billing", "declared"),          # H1: engagement adds to billing
    ("combined_trends", "combined", "declared"),  # H2: usage trends add to current levels
    ("all", "combined_trends", "declared"),       # H3: experience signals add
    ("all", "health_score", "declared"),          # is a learned model worth it over a rule?
    ("engagement", "billing", "exploratory"),
    ("combined", "engagement", "exploratory"),
    ("all_no_nps", "combined_trends", "exploratory"),
]

# Descriptive analyses of the selected full model (src/analysis.py). Nothing here feeds
# back into model or feature choices.
ANALYSIS_FEATURES = "all"
ANALYSIS_FRACTION = 0.10
CALIBRATION_BANDS = 10
N_PERMUTATIONS = 10
PROFILE_COLUMNS = ["sessions", "feature_usage_score", "active_seats", "payment_failures",
                   "support_tickets", "nps_score", "tenure_month", "monthly_price"]

# Decision layer (src/decisions.py): how the review list is ordered, and why an account
# is on it. Fixed before running (see DECISIONS.md); nothing here changes the models.
REVENUE_COLUMN = "monthly_price"
STRATEGY_CONTRASTS = [("revenue_weighted", "risk_only"), ("risk_only", "health_rule"),
                      ("revenue_weighted", "health_rule")]
SIGNAL_GROUPS = {  # which inputs count towards each customer health profile
    "low usage": ENGAGEMENT_FEATURES + [f for f in TREND_FEATURES if f != "has_history"],
    "payment trouble": ["payment_failures"],
    "support friction": EXPERIENCE_FEATURES,
}
PROFILE_DOMINANCE = 0.5  # one group must explain at least half of the added risk
N_REASONS = 3

# Retention copilot (copilot.py): an opt-in extension that runs an open-weight model
# locally through Ollama (no API key, no data leaves the machine). main.py never imports it.
PLAYBOOK = PROJECT_ROOT / "playbook" / "plays.md"
COPILOT_MODEL = "qwen3:8b"   # pulled with `ollama pull qwen3:8b`
COPILOT_THINK = True         # the model reasons before answering: slower, fewer errors in trials
COPILOT_OPTIONS = {"temperature": 0, "seed": SEED, "num_ctx": 16384,
                   "num_predict": 6000}  # caps a reply, so a looping model fails fast
COPILOT_PLAYS = 3            # plays retrieved per account (fixed workflow and each agent search)
COPILOT_REVISIONS = 1        # times a blocked draft is sent back with the reasons
COPILOT_AGENT_STEPS = 6      # most tool-calling turns the agent may take before it must write
COPILOT_HISTORY_MONTHS = 6   # most past months the agent's history tool returns
COPILOT_EVAL_ACCOUNTS = 24   # accounts drafted in one evaluation run
COPILOT_DEV_ACCOUNTS = 6     # separate accounts used only while developing the prompts
