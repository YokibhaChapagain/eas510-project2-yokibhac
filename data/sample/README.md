# Offline demo sample (not the Hugging Face data)

`customer_months.csv` is an **independently simulated** customer-month panel made by
`python data/generate_sample.py` (seed 2026, 750 customers, Jan 2024–Dec 2025). It is
**not** a subset of `arti199919/synthetic-saas-churn-sample`. It has the same columns
as `data/raw/user_monthly.parquet`, so `python main.py` runs the exact same workflow
(eligibility filter, rolling backtest, holdout, bootstrap) offline with no download.

- Churn rules are simple and hand-written, so model scores on this sample say nothing
  about the real dataset. Results go to `results/sample/` and are never used as evidence.
- Row, customer and churn counts are in `sample_manifest.json`.
