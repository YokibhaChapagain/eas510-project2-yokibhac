"""Generate a NEW, independently simulated offline demo dataset (not Hugging Face data).

Usage: python data/generate_sample.py
Writes the full simulated panel (like data/raw/user_monthly.parquet); main.py applies
the same eligibility filter and evaluation windows to both.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
RNG = np.random.default_rng(2026)
MONTHS = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
PLANS = ["Starter", "Pro", "Business", "Enterprise"]
PRICES = {"Starter": 50., "Pro": 120., "Business": 240., "Enterprise": 600.}
SEATS = {"Starter": 2, "Pro": 4, "Business": 7, "Enterprise": 12}


def generate() -> pd.DataFrame:
    """Simulate monthly records; churn hazard rises with low usage and payment failures."""
    rows = []
    for i in range(750):
        customer = f"DEMO{i:05d}"
        plan = str(RNG.choice(PLANS, p=[0.4, 0.35, 0.2, 0.05]))
        base = float(RNG.uniform(8, 55))
        start = int(RNG.integers(0, 9))
        for tenure, month in enumerate(MONTHS[start:]):
            sessions = int(RNG.poisson(max(1, base + 4 * np.sin(tenure / 4) + RNG.normal(0, 4))))
            usage = float(np.clip(10 + 1.1 * sessions + RNG.normal(0, 12), 0, 100))
            payment_failures = int(RNG.binomial(2, 0.10))
            seats = int(max(1, RNG.poisson(SEATS[plan])))
            support_tickets = int(RNG.poisson(0.6 + int(sessions < 15)))
            incident = int(RNG.random() < 0.06)
            nps_score = int(np.clip(round(4 + usage/20 + RNG.normal(0, 1.8)), 0, 10))
            hazard = float(np.clip(0.014 + 0.027 * (sessions < 18) +
                                   0.016 * payment_failures + 0.015 * (usage < 35), 0.002, 0.17))
            churn = int(RNG.random() < hazard)
            rows.append({"user_id": customer, "month": month,
                         "tenure_month": tenure, "plan_type": plan,
                         "monthly_price": PRICES[plan], "mrr": PRICES[plan],
                         "sessions": sessions, "feature_usage_score": round(usage, 3),
                         "support_tickets": support_tickets,
                         "payment_failures": payment_failures, "churned": churn,
                         "nps_score": nps_score, "product_incident": incident,
                         "active_seats": seats})
            if churn:
                break
    df = pd.DataFrame(rows).sort_values(["user_id", "month"]).reset_index(drop=True)
    df["churned_next_month"] = (df.groupby("user_id")["churned"].shift(-1)
                                .fillna(0).astype(int))
    return df


def main():
    df = generate()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "customer_months.csv", index=False, date_format="%Y-%m-%d")
    manifest = {"origin": "original independent simulation; NOT Hugging Face data",
                "seed": 2026, "model_evidence": False, "rows": len(df),
                "customers": int(df.user_id.nunique()), "churn_events": int(df.churned.sum()),
                "first_month": df.month.min().strftime("%Y-%m-%d"),
                "last_month": df.month.max().strftime("%Y-%m-%d")}
    (OUT / "sample_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{len(df):,} customer-months, {manifest['churn_events']} churn events")


if __name__ == "__main__":
    main()
