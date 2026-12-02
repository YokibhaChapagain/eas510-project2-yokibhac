# Product Engagement and Subscription Behavior for SaaS Churn Prediction

**EAS 510 — The Basics of AI**  

**Research question:** Does product engagement information improve next-month SaaS churn prediction and customer-risk prioritization beyond traditional subscription and billing information?

This project investigates customer-month records from a **synthetic** B2B SaaS dataset. It compares subscription/billing, product-engagement, and combined feature groups. Instead of emphasizing accuracy alone, it evaluates a decision problem: *If a customer-success team can review only the top 20% of accounts by estimated churn risk each month, how many actual future churners are identified?*

## Data and source

- Source: [arti199919/synthetic-saas-churn-sample (Hugging Face)](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample)
- Observation unit: one **customer-month**; target: `churned_next_month`.
- Original monthly table: **79,817** observations from **5,000** customers across Jan 2024–Dec 2025.
- Exclude rows already churned and the final month (future outcomes cannot be verified): **74,817** eligible records, including **1,056** next-month churn events (**1.41%**).
- Audits: zero missing values, zero duplicate customer-month keys; `mrr` duplicates `monthly_price` and is excluded from the model.

## Questions and preliminary hypotheses

1. **H1**: Usage signals add predictive information beyond subscription and billing information.
2. **H2**: Historical changes in usage may improve ranking beyond current engagement levels (not yet tested).
3. **H3**: Better predictive ranking can improve top-20%-capacity customer review compared with simple baselines.

## Approach and safeguards

**Feature groups:**

| Group | Included features |
|---|---|
| Billing | tenure, plan, monthly price, payment failures |
| Engagement | sessions, feature usage score, active seats |
| Combined | Billing + engagement |

**Models:** Dummy prior baseline, Logistic Regression, Decision Tree, Random Forest. Standardization and one-hot encoding are inside a scikit-learn `Pipeline` fitted on training months only.

**Evaluation protocol** (details and reasons in `docs/decisions.md`):
- **Primary — rolling-origin backtest:** four 3-month windows (Jul 2024–Jun 2025). Each is scored by models trained on all months up to one month before it; the gap keeps every training label (next-month churn) outside the scored window. Predictions from the 12 scored months are pooled.
- **Model choice:** per feature group, the model with the highest mean backtest AP (Logistic Regression in all three groups).
- **Later holdout:** chosen models are refit on all months up to Jun 2025, July is skipped, and Aug–Nov 2025 is scored once. This period was inspected during earlier development, so it is a later check, **not** an untouched test set.
- **Uncertainty:** 95% intervals from a bootstrap that resamples whole customers (1,000 draws), paired across feature groups.

**Metrics:** Average Precision (AP) and Recall@Top10% / Top20% (top accounts chosen within each month, captured churners pooled over months) are central; Precision@Top k%, F1 at threshold 0.5, and Brier score are supplementary. Churn is so rare that a 0.5 threshold predicts no churners (F1 = 0) even when the ranking is informative.

## Findings — original synthetic dataset

> **Not sample/demo results.** Produced by `python main.py --full`. Sources: [`results/full/intervals.csv`](results/full/intervals.csv), [`results.csv`](results/full/results.csv), [`backtest_folds.csv`](results/full/backtest_folds.csv), [`model_selection.csv`](results/full/model_selection.csv); figure [`recall_by_feature_group.png`](results/full/recall_by_feature_group.png).

Share of next-month churners captured, with 95% customer-clustered intervals:

| Features | Backtest Recall@Top10% (597 churners) | Backtest Recall@Top20% | Holdout Recall@Top10% (266 churners) | Holdout Recall@Top20% |
|---|---:|---:|---:|---:|
| Dummy prior* | 9.4% | 20.1% | 10.9% | 18.4% |
| Billing | 22.8% [19.4, 26.1] | 36.7% [33.2, 40.8] | 26.7% [21.0, 31.7] | 39.5% [33.5, 45.4] |
| Engagement | 39.5% [35.7, 43.3] | 61.8% [57.6, 65.5] | 33.8% [28.4, 39.4] | 52.6% [47.6, 58.8] |
| Combined | **43.4% [39.6, 47.9]** | **63.5% [59.2, 67.4]** | **38.3% [32.0, 44.0]** | **59.4% [53.1, 64.8]** |

\*The Dummy gives every account the same score, so its selection is a seeded random draw (expected ≈ 10% / 20%).

Paired differences (percentage points, 95% interval):

| Contrast | Backtest @10% | Backtest @20% | Holdout @10% | Holdout @20% |
|---|---:|---:|---:|---:|
| Combined − billing | +20.6 [16.9, 25.1] | +26.8 [21.4, 30.7] | +11.7 [5.2, 18.4] | +19.9 [12.4, 26.8] |
| Engagement − billing | +16.8 [11.6, 21.8] | +25.1 [19.0, 29.8] | +7.1 [−0.4, 15.4] | +13.2 [5.3, 22.1] |
| Combined − engagement | +3.9 [0.7, 7.7] | +1.7 [−1.7, 5.3] | +4.5 [−0.4, 9.1] | +6.8 [1.4, 10.3] |

Adding engagement to billing raised the share of churners captured in every comparison, and the interval excludes zero in all four. The extra value of billing on top of engagement is small and not consistent. Precision stays low: of the accounts the combined model selects at 10% capacity, only 5.5% (backtest) and 6.3% (holdout) churn the next month.

These are **predictive associations** in a simulated dataset, not evidence that an intervention will prevent churn. Previous fixed-split results are kept in `results/full/archive_fixed_split_v1/` for comparison.

## Environment and setup

Tested with **Python 3.14.7 on macOS (CPU only)** using the dependencies pinned in `requirements.txt`. Measured on 2026-12-02: `python main.py` took 17 s (peak memory 223 MB); `python main.py --full` took 112 s (296 MB), mostly the bootstrap. Tests: `python -m pytest -q`. No GPU, API key, or paid service is necessary for the offline demo. No required system packages beyond a working Python toolchain.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

**Default sample execution:** reads `data/sample/customer_months.csv` (an independent simulation, see [`data/sample/README.md`](data/sample/README.md)) without network access and runs the same protocol as `--full`. It writes `backtest_folds.csv`, `model_selection.csv`, `results.csv`, `intervals.csv` and `run_config.json` to `results/sample/`. Sample numbers demonstrate the workflow only and are never used as evidence. Scores can vary by dependency version; compare using the pinned versions and `run_config.json`.

### Full-source evaluation (network required once for download)

```bash
python data/download.py
python main.py --full
```

### Notebooks

For exploratory charts and research commentary, open `notebooks/01_data_exploration.ipynb` in VS Code, selecting your environment as its kernel. It needs `python data/download.py` and `python main.py --full` first: it shows the protocol and reads the result CSVs instead of recomputing them, so it cannot drift from `main.py`. Notebooks supplement, not replace, `main.py`.

## Project layout


```text
eas510-project2-yokibhac/
├── README.md                   # Project overview and setup instructions
├── report.md                   # Research methodology, results, and discussion
├── main.py                     # Main entry point for ML experiments
├── config.py                   # Model settings, feature groups, and random seed
├── requirements.txt            # Pinned Python dependencies
├── .gitignore                  # Files excluded from version control
│
├── src/
│   ├── __init__.py
│   ├── pipeline.py             # Data preparation, models, ranking metrics
│   └── protocol.py             # Rolling backtest, holdout, clustered bootstrap
│
├── tests/                      # pytest checks: gaps, top-k selection, bootstrap
│
├── data/
│   ├── download.py             # Download dataset from Hugging Face
│   ├── generate_sample.py      # Generate independent demonstration data
│   ├── raw/                    # Original Hugging Face files (Git-ignored)
│   │   ├── user_monthly.parquet
│   │   └── users.parquet
│   └── sample/
│       ├── customer_months.csv # Independent demo panel (same columns as raw)
│       ├── sample_manifest.json
│       └── README.md           # Sample methodology and limitations
│
├── notebooks/
│   └── 01_data_exploration.ipynb  # EDA; shows protocol and reads result CSVs
│
├── docs/
│   └── decisions.md            # Dated methodology decisions
│
└── results/
    ├── sample/                 # Demonstration outputs (never evidence)
    └── full/                   # Full-dataset metrics, tables, and figures
        ├── archive_notebook_v1/     # Superseded notebook outputs (comparison only)
        └── archive_fixed_split_v1/  # Superseded fixed-split results (comparison only)
```

## Limitations and next steps

- The data are synthetic; results should not be generalized to real businesses without external validation.
- The same customers contribute observations in multiple periods; this models future months for known accounts, not performance on entirely unseen businesses.
- An earlier fixed-split protocol was replaced by the rolling backtest; the holdout period had been inspected under that earlier protocol.
- Choosing the best of three models on the backtest makes pooled backtest numbers slightly optimistic; the holdout is the check.
- Future work: usage-trend features (H2), experience signals (tickets, NPS, incidents), gradient boosting vs a rule-based health score, error analysis by plan, and customer prioritization strategies. If time permits, develop an intelligent agent that generates personalized retention summaries, explains customer churn risks, and suggests potential actions based on customer behavior.


## Contributions and AI assistance

Analysis decisions, code execution, dataset checks, and conclusions are the student's responsibility. AI assistance (ChatGPT, and Claude Code from 2026-12-02) was used for project organization, code drafting, documentation, and debugging. Every reported result is checked against the saved CSV evidence in `results/full/`. See `report.md` for the detailed statement.
