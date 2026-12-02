# Offline demo sample (not the Hugging Face data)

`train.csv`, `validation.csv` and `test.csv` are an **independently simulated**
dataset made by `python data/generate_sample.py` (seed 2026, 750 customers). They are
**not** rows from `arti199919/synthetic-saas-churn-sample`. They have the same columns,
so `python main.py` can run the full workflow offline, with no download or API key.

- Same customer-month layout and target (`churned_next_month`) as the source data.
- Already filtered to eligible rows (not yet churned, not the final month) and split into
  the same calendar periods as `config.py`.
- Churn rules are simple and hand-written, so model scores on this sample say nothing
  about the real dataset. Results go to `results/sample/` and are never used as evidence.

Row and event counts per split are in `sample_manifest.json`.
