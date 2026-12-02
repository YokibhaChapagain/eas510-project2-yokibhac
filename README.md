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
2. **H2**: Historical changes in usage may improve ranking beyond current engagement levels (not yet tested in the baseline notebook).
3. **H3**: Better predictive ranking can improve top-20%-capacity customer review compared with simple baselines.

## Approach and safeguards

**Feature groups:**

| Group | Included features |
|---|---|
| Billing | tenure, plan, monthly price, payment failures |
| Engagement | sessions, feature usage score, active seats |
| Combined | Billing + engagement |

**Models:** Dummy prior baseline, Logistic Regression, Decision Tree, Random Forest. Standardization and one-hot encoding are inside a scikit-learn `Pipeline` fitted on the training period only.

**Fixed calendar periods:** training Jan 2024–Jan 2025, validation Mar–Jun 2025, later evaluation Aug–Nov 2025; Feb and July act as gap months. The final observed month Dec 2025 is excluded. Model selection uses **validation Average Precision**. The later period was inspected during development and should **not** be described as a never-seen test set.

**Metrics:** Average Precision (AP) and per-month Recall@Top20% are central; Precision@Top20%, F1 at threshold 0.5, and Brier score are supplementary. Extremely rare churn means a 0.5 classifier threshold can generate all-negative predictions even when ranking is informative.

## Preliminary findings — original synthetic dataset

> **Not sample/demo results.** Produced by `python main.py --full` on the original Hugging Face data with the chronological periods above. Source: [`results/full/cli_model_comparison.csv`](results/full/cli_model_comparison.csv) (validation: [`cli_validation_model_comparison.csv`](results/full/cli_validation_model_comparison.csv)). The notebook calls the same code and reproduces these numbers.

| Features | Later-period Average Precision | Later-period Recall@Top20% (captured / 266) |
|---|---:|---:|
| Dummy prior | 0.016 | 20.7% (55)* |
| Billing | 0.031 | 38.0% (101) |
| Engagement | 0.050 | 53.0% (141) |
| Combined | **0.053** | **58.6% (156)** |

\*The Dummy model gives every account the same score, so its top 20% is a seeded random draw; its expected recall is about 20% by construction.

Recall@Top20% is pooled: the top 20% is chosen within each month, then captured churners are summed over Aug–Nov 2025. Logistic Regression was selected for each feature group using validation Average Precision. Adding engagement to billing increased top-20% recall by **20.7 percentage points** on this later period (single split; no confidence interval yet). Engagement alone performed much better than billing alone. Combined-model Precision@Top20% was **4.8%**, so most reviewed accounts would not actually churn—an important limitation.

These are **exploratory** associations in a simulated dataset, not evidence that an intervention will prevent churn. No causal effect of engagement, billing, or contact has been established.

## Environment and setup

Tested with **Python 3.14.7 on macOS (CPU only)** using the dependencies pinned in `requirements.txt`. Measured on 2026-12-02: `python main.py` took 2.8 s (peak memory 225 MB); `python main.py --full` took 4.3 s (277 MB). No GPU, API key, or paid service is necessary for the offline demo. No required system packages beyond a working Python toolchain.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

**Default sample execution:** reads `data/sample/{train,validation,test}.csv` (an independent simulation, see [`data/sample/README.md`](data/sample/README.md)) without network access. It trains and evaluates models end-to-end, prints metrics, and writes `results/sample/cli_model_comparison.csv`, `cli_validation_model_comparison.csv`, and `cli_run_config.json`. Sample numbers demonstrate the workflow only and are never used as evidence. Scores can vary by dependency version; compare using the pinned versions and configuration in `cli_run_config.json` rather than requiring universal bitwise identity.

### Full-source evaluation (network required once for download)

```bash
python data/download.py
python main.py --full
```

### Notebooks

For exploratory charts and research commentary, open `notebooks/01_data_exploration.ipynb` in VS Code, selecting your environment as its kernel. It needs `python data/download.py` first and imports its modelling code from `src/pipeline.py`, so it cannot drift from `main.py`. Notebooks supplement, not replace, `main.py`.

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
│   └── pipeline.py             # Preprocessing, training, and evaluation
│
├── data/
│   ├── download.py             # Download dataset from Hugging Face
│   ├── generate_sample.py      # Generate independent demonstration data
│   ├── raw/                    # Original Hugging Face files (Git-ignored)
│   │   ├── user_monthly.parquet
│   │   └── users.parquet
│   └── sample/
│       ├── train.csv           # Demonstration training data
│       ├── validation.csv      # Demonstration validation data
│       ├── test.csv            # Demonstration evaluation data
│       ├── sample_manifest.json
│       └── README.md           # Sample methodology and limitations
│
├── notebooks/
│   └── 01_data_exploration.ipynb  # EDA; modelling cells call src/pipeline.py
│
├── docs/
│   └── decisions.md            # Dated methodology decisions
│
└── results/
    ├── sample/                 # Demonstration outputs (never evidence)
    └── full/                   # Full-dataset metrics, tables, and figures
        └── archive_notebook_v1/  # Superseded outputs, kept for comparison only
```

## Limitations and next steps

- The data are synthetic; results should not be generalized to real businesses without external validation.
- The same customers contribute observations in multiple periods; this models future months for known accounts, not performance on entirely unseen businesses.
- Multiple protocols were explored. Final reporting will choose one clearly defined primary comparison and document later-period inspection during development.
- Future work: Explore historical engagement trends, strengthen time-based validation, compare customer prioritization strategies, measure model uncertainty, and analyze prediction errors. If time permits, develop an intelligent agent that generates personalized retention summaries, explains customer churn risks, and suggests potential actions based on customer behavior.


## Contributions and AI assistance

Analysis decisions, code execution, dataset checks, and conclusions are the student's responsibility. AI assistance (ChatGPT, and Claude Code from 2026-12-02) was used for project organization, code drafting, documentation, and debugging. Every reported result is checked against the saved CSV evidence in `results/full/`. See `report.md` for the detailed statement.
