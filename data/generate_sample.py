"""Generate a NEW, independently simulated offline demo dataset (not Hugging Face data).

Usage: python data/generate_sample.py
Eligibility and calendar splits reuse src/pipeline.py, so they always match config.py.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # allow `from src...` when run as a script
from src.pipeline import prepare, split_periods  # noqa: E402

OUT = ROOT / "data" / "sample"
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
    splits = dict(zip(("train", "validation", "test"), split_periods(prepare(generate()))))
    manifest = {"origin": "original independent simulation; NOT Hugging Face data",
                "seed": 2026, "model_evidence": False, "splits": {}}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, part in splits.items():
        part = part.reset_index(drop=True)
        events = int(part.churned_next_month.sum())
        if part.churned_next_month.nunique() != 2:
            raise RuntimeError(f"Demo {name} has only one class")
        part.to_csv(OUT / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        manifest["splits"][name] = {"rows": len(part), "events": events,
                                    "first_month": part.month.min().strftime("%Y-%m-%d"),
                                    "last_month": part.month.max().strftime("%Y-%m-%d")}
        print(f"{name}: {len(part):,} rows, {events} churn events")
    (OUT / "sample_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
