# Product Engagement and Subscription Behavior for SaaS Churn Prediction

**EAS 510 — The Basics of AI**  

**Research question:** Does product engagement information improve next-month SaaS churn prediction and customer-risk prioritization beyond traditional subscription and billing information?

This project investigates customer-month records from a **synthetic** B2B SaaS dataset. It compares subscription/billing, product-engagement, and combined feature groups. Instead of emphasizing accuracy alone, it evaluates a decision problem: *If a customer-success team can review only the top 10% or 20% of accounts by estimated churn risk each month, how many actual future churners are identified, and is a learned model better than a simple health-score rule?*

## Data and source

- Source: [arti199919/synthetic-saas-churn-sample (Hugging Face)](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample)
- Observation unit: one **customer-month**; target: `churned_next_month`.
- Original monthly table: **79,817** observations from **5,000** customers across Jan 2024–Dec 2025.
- Exclude rows already churned and the final month (future outcomes cannot be verified): **74,817** eligible records, including **1,056** next-month churn events (**1.41%**).
- Audits: zero missing values, zero duplicate customer-month keys; `mrr` duplicates `monthly_price` and is excluded from the model.

## Questions and hypotheses

All four tests were fixed in `docs/decisions.md` before the models were run.

1. **H1**: Engagement signals add predictive information beyond subscription and billing data.
2. **H2**: Changes in usage over time add information beyond current usage levels.
3. **H3**: Experience signals (support tickets, NPS, incidents) add information beyond usage.
4. **Model vs rule**: A learned model ranks churn risk better than a simple health-score rule.

## Approach and safeguards

**Feature ladder** (each step adds one source of information):

| Step | Added features |
|---|---|
| Billing | tenure, plan, monthly price, payment failures |
| Billing + engagement | sessions, feature usage score, active seats |
| + usage trends | for sessions and feature usage: change from last month; current value minus the customer's own prior 3-month average; a flag for customers with no history |
| + experience signals | support tickets, NPS score, product incident (current month) |

Trend features use only the same customer's current and earlier months and are built before any time split (`src/features.py`).

**Health-score rule (no machine learning):** the average of three within-month percentile ranks: low usage, payment failures, support tickets. Equal weights, nothing fitted. This is the baseline a customer-success team could run today.

**Models:** Dummy prior, Logistic Regression, Decision Tree, Random Forest, and gradient boosting with three settings fixed in advance. Standardization and one-hot encoding are inside a scikit-learn `Pipeline` fitted on training months only. No class rebalancing.

**Evaluation protocol** (details and reasons in `docs/decisions.md`):
- **Primary: rolling-origin backtest.** Four 3-month windows (Jul 2024–Jun 2025). Each is scored by models trained on all months up to one month before it; the gap keeps every training label (next-month churn) outside the scored window. Predictions from the 12 scored months are pooled (597 churners).
- **Model choice:** per feature set, the model with the highest mean backtest AP. Logistic Regression won in every feature set; every boosting setting lost to it.
- **Previously inspected later-period evaluation:** chosen models are refit on all months up to Jun 2025, July is skipped, and Aug–Nov 2025 is scored (266 churners). This period was inspected during earlier development, so it is **not** an untouched holdout. All choices were made on the backtest before it was scored again. (Result files label it `holdout`.)
- **Uncertainty:** 95% intervals from a bootstrap that resamples whole customers (1,000 draws), paired across models.

**Metrics:** Recall@Top10% / Top20% (top accounts chosen within each month, captured churners pooled over months) and Average Precision are central; Precision@Top k%, F1 at threshold 0.5, and Brier score are supplementary. Churn is so rare that a 0.5 threshold predicts no churners (F1 = 0) even when the ranking is informative.

## Findings — original synthetic dataset

> **Not sample/demo results.** Produced by `python main.py --full`. Sources: [`results/full/intervals.csv`](results/full/intervals.csv), [`results.csv`](results/full/results.csv), [`backtest_folds.csv`](results/full/backtest_folds.csv), [`model_selection.csv`](results/full/model_selection.csv); figure [`recall_by_feature_group.png`](results/full/recall_by_feature_group.png).

Share of next-month churners captured, with 95% customer-clustered intervals (all learned models are Logistic Regression):

| Features | Backtest @10% | Backtest @20% | Later period @10% | Later period @20% |
|---|---:|---:|---:|---:|
| Random (Dummy)* | 9.4% | 20.1% | 10.9% | 18.4% |
| Health-score rule (no ML) | 40.5% [36.7, 44.8] | 62.0% [58.2, 66.3] | 42.1% [35.6, 48.2] | 62.4% [56.1, 68.3] |
| Billing | 22.8% [19.4, 26.1] | 36.7% [33.2, 40.8] | 26.7% [21.0, 31.7] | 39.5% [33.5, 45.4] |
| Engagement only (reference) | 39.5% [35.7, 43.3] | 61.8% [57.6, 65.5] | 33.8% [28.4, 39.4] | 52.6% [47.6, 58.8] |
| Billing + engagement | 43.4% [39.6, 47.9] | 63.5% [59.2, 67.4] | 38.3% [32.0, 44.0] | 59.4% [53.1, 64.8] |
| + usage trends | 44.6% [40.3, 48.4] | 65.5% [61.3, 69.3] | 38.7% [32.5, 44.6] | 60.2% [53.9, 65.1] |
| + experience signals (all) | 47.7% [43.3, 51.6] | 65.8% [62.0, 70.0] | 43.2% [36.2, 48.6] | 65.4% [59.8, 70.5] |

\*The Dummy gives every account the same score, so its selection is a seeded random draw (expected ≈ 10% / 20%).

Paired differences in percentage points (95% interval). An interval that excludes zero indicates a difference beyond customer-level sampling noise:

| Test | Backtest @10% | Backtest @20% | Later period @10% | Later period @20% |
|---|---:|---:|---:|---:|
| H1: engagement adds to billing | +20.6 [16.9, 25.1] | +26.8 [21.4, 30.7] | +11.7 [5.2, 18.4] | +19.9 [12.4, 26.8] |
| H2: usage trends add | +1.2 [−1.2, 3.0] | +2.0 [0.2, 4.0] | +0.4 [−2.7, 3.9] | +0.8 [−2.2, 3.5] |
| H3: experience signals add | +3.2 [0.0, 5.9] | +0.3 [−2.1, 3.5] | +4.5 [−0.4, 9.1] | +5.3 [2.2, 9.1] |
| Full model − health-score rule | +7.2 [2.7, 10.3] | +3.9 [0.2, 7.6] | +1.1 [−4.4, 5.7] | +3.0 [−2.4, 8.8] |
| *Exploratory:* experience without NPS | +1.7 [−1.1, 5.1] | +1.5 [−1.2, 4.6] | +4.9 [−0.4, 9.4] | +4.9 [1.4, 9.0] |

**What the evidence supports**

- **H1 supported.** Adding engagement to billing raised the share of churners captured in both periods and at both capacities. The gain was smaller in the later period (+11.7 points at 10%) than in the backtest (+20.6).
- **H2 not supported.** Usage trends added two points or less; three of four intervals include zero.
- **H3 mixed.** Experience signals helped in some comparisons but not consistently: in the backtest only at 10% capacity (borderline), in the later period only at 20%. Whether the gain needs NPS is also inconsistent between periods (exploratory row).
- **A simple rule comes close to the model.** The health-score rule captured 40.5% (backtest) and 42.1% (later period) of churners at 10% capacity with no training. The full model beat it by 7.2 points in the backtest, but in the later period the difference (+1.1 points) is indistinguishable from zero.
- **Simple beats complex.** Logistic Regression beat the Decision Tree, Random Forest and all three boosting settings in every feature set.
- **Precision is low.** Of the accounts the full model selects at 10% capacity, 6.1% (backtest) and 7.1% (later period) churn the next month.

These are **predictive associations** in a simulated dataset, not evidence that any intervention prevents churn. Earlier results are kept in `results/full/archive_*/` for comparison.

## Environment and setup

Tested with **Python 3.14.7 on macOS (CPU only)** using the dependencies pinned in `requirements.txt`. Measured on 2026-12-02: `python main.py` took 39 s; `python main.py --full` took 164 s (peak memory 355 MB), mostly the bootstrap. Tests: `python -m pytest -q`. No GPU, API key, or paid service is necessary for the offline demo. No required system packages beyond a working Python toolchain.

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
│   ├── data.py                 # Eligibility filter and split checks
│   ├── features.py             # Usage-trend features (past months only)
│   ├── models.py               # Candidate models and the health-score rule
│   ├── metrics.py              # Recall/Precision@Top k%, Average Precision
│   └── protocol.py             # Rolling backtest, later-period check, clustered bootstrap
│
├── tests/                      # pytest, one file per src module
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
- An earlier fixed-split protocol was replaced by the rolling backtest; the later period had been inspected under that earlier protocol.
- Choosing the best of six model settings on the backtest makes pooled backtest numbers slightly optimistic; the later period is the check, and it had been inspected before.
- Next: calibration table, operational workload table, error analysis by plan, predictor interpretation, and customer prioritization strategies. If time permits, develop an intelligent agent that generates personalized retention summaries, explains customer churn risks, and suggests potential actions based on customer behavior.


## Contributions and AI assistance

Analysis decisions, code execution, dataset checks, and conclusions are the student's responsibility. AI assistance (ChatGPT, and Claude Code from 2026-12-02) was used for project organization, code drafting, documentation, and debugging. Every reported result is checked against the saved CSV evidence in `results/full/`. See `report.md` for the detailed statement.
