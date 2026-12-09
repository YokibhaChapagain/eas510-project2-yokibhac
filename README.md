# Predicting SaaS Customer Churn Using Product Engagement and Subscription Behavior, with an AI Retention Agent

**EAS 510 — The Basics of AI** · **Author:** Yokibha Chapagain · **Full report:** [report.md](report.md)  

**Research question:** Does product engagement information improve next-month SaaS churn prediction and customer-risk prioritization beyond traditional subscription and billing information?

This project investigates customer-month records from a **synthetic** B2B SaaS dataset. It compares subscription/billing, product-engagement, and combined feature groups. Instead of emphasizing accuracy alone, it evaluates a decision problem: *If a customer-success team can review only the top 10% or 20% of accounts by estimated churn risk each month, how many actual future churners are identified, and is a learned model better than a simple health-score rule?*

The project has three parts:

1. **Prediction:** which accounts are most likely to cancel next month, tested month by month so the model never sees the future (`python main.py`).
2. **Decision layer:** a monthly worklist for the customer-success team, with a choice between ranking by risk and ranking by revenue at risk, and a short profile of why each account is on the list.
3. **AI retention copilot and agent (runs separately from `main.py`):** a local open-weight language model (Qwen3 8B through Ollama, no API key) drafts an outreach email for each listed account from a small retention playbook. A plain-code checker blocks drafts that invent facts, mention risk scores or make offers the playbook does not allow. A fixed workflow is compared with a tool-using agent on the same accounts (`python copilot.py`).

Short answer from the evidence: engagement data help a lot, a simple rule comes close to the model, and the agent did not write better emails than the fixed workflow; a person still needs to read every draft.

## Data and source

- Source: [arti199919/synthetic-saas-churn-sample (Hugging Face)](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample)
- Observation unit: one **customer-month**; target: `churned_next_month`.
- Original monthly table: **79,817** observations from **5,000** customers across Jan 2024–Dec 2025.
- Exclude rows already churned and the final month (future outcomes cannot be verified): **74,817** eligible records, including **1,056** next-month churn events (**1.41%**).
- Audits: zero missing values, zero duplicate customer-month keys; `mrr` duplicates `monthly_price` and is excluded from the model.
- Version: Hugging Face revision `06d8ea8b3f70`, retrieved 2026-11-24 by `data/download.py` (recorded in `data/raw/download_info.json`). The data card lists license `other`, so the raw files are not redistributed here.

## Questions and hypotheses

All four tests were fixed before the models were run. [`DECISIONS.md`](DECISIONS.md) records what was tried, what failed, and what changed.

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

**Evaluation protocol** (reasons in [`DECISIONS.md`](DECISIONS.md)):
- **Primary: rolling-origin backtest.** Four 3-month windows (Jul 2024–Jun 2025). Each is scored by models trained on all months up to one month before it; the gap keeps every training label (next-month churn) outside the scored window. Predictions from the 12 scored months are pooled (597 churners).
- **Model choice:** per feature set, the model with the highest mean backtest AP. Logistic Regression won in every feature set; every boosting setting lost to it.
- **Previously inspected later-period evaluation:** chosen models are refit on all months up to Jun 2025, July is skipped, and Aug–Nov 2025 is scored (266 churners). This period was inspected during earlier development, so it is **not** an untouched holdout. All choices were made on the backtest before it was scored again. (Result files label it `holdout`.)
- **Uncertainty:** 95% intervals from a bootstrap that resamples whole customers (1,000 draws), paired across models.

**Metrics:** Recall@Top10% / Top20% (top accounts chosen within each month, captured churners pooled over months) and Average Precision are central; Precision@Top k%, F1 at threshold 0.5, and Brier score are supplementary. Churn is so rare that a 0.5 threshold predicts no churners (F1 = 0) even when the ranking is informative.

## Findings: original synthetic dataset

> **Not sample/demo results.** Produced by `python main.py --full`. Sources: [`results/full/intervals.csv`](results/full/intervals.csv), [`results.csv`](results/full/results.csv), [`backtest_folds.csv`](results/full/backtest_folds.csv), [`model_selection.csv`](results/full/model_selection.csv); figures [`recall_by_feature_group.png`](results/full/recall_by_feature_group.png) and [`list_ordering_tradeoff.png`](results/full/list_ordering_tradeoff.png), both drawn from these CSVs by [`notebooks/01_data_exploration.ipynb`](notebooks/01_data_exploration.ipynb).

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

**What a team would see at 10% capacity** (`operations.csv`, `calibration.csv`, `errors_by_plan.csv`, `churner_profiles.csv`, `permutation_importance.csv`, `coefficients.csv`)

- **Workload.** About 390 to 404 accounts reviewed per month. The full model reaches 23.8 churners per month in the backtest (rule: 20.2) and 28.8 in the later period (rule: 28.0), about 14 to 16 reviews per churner reached.
- **Probabilities.** Predicted and actual churn agree reasonably well by risk band in the backtest (slightly low in the upper-middle bands); in the later period the model under-predicts (1.33% expected, 1.65% observed) but the ordering holds. The top tenth of accounts by risk holds 43 to 46% of churners.
- **Who is missed.** The review list leans towards Starter accounts (45.5% of accounts, 61.1% of the list), and Pro churners are reached less often than Starter churners in both periods. Missed churners have only mild warning signs: 22.3 sessions on average against 14.9 for reached churners and 29.9 for all accounts.
- **Ordering the list** (`strategies.csv`, `strategy_intervals.csv`). Ranking by risk × monthly price instead of risk alone reaches fewer churners (27.1% against 47.7% in the backtest; 28.2% against 43.2% later) but more of the churning monthly revenue (55.3% against 48.7%; 56.6% against 41.1%), and the Starter share of the list falls from 61.1% to 10.8%. It is a trade-off that depends on the team's goal, not a better ranking.
- **Health profiles** (`health_profiles.csv`, `priority_list.csv`). 77.3% of listed accounts are low usage, 11.8% mixed, 7.2% support friction, 3.7% payment trouble. Churn rates are similar across profiles (5.9% to 8.1%), so a profile suggests the conversation to have, not who is likelier to leave.
- **Signals.** Feature usage score matters most, then support tickets, sessions and payment failures, each with a stable direction. These are the health-score rule's four signals, which explains why the rule comes close to the model.
- **Retention copilot** (`copilot_summary.csv`, `copilot_review.csv`; opt-in, local Qwen3 8B, 23 accounts). The fixed workflow passed the checks for 19 drafts and the tool-using agent for 17; the agent was blocked more often (5 against 3), chose a play written for the account's profile less often (12 against 15) and used about three times the input. The checks caught all planted faults, but reading the drafts that passed found a problem they missed in 7 of 19 and 7 of 17 (unsupported wording, comparisons with the usual, an internal score), so a person must read every draft.

These are **predictive associations** in a simulated dataset, not evidence that any intervention prevents churn. Results from earlier protocols are superseded and remain in git history (see `DECISIONS.md`, section 5).

## Environment and setup

Tested with **Python 3.14.7 on macOS (Apple M4, CPU only)** using the dependencies pinned in `requirements.txt`; not tested on Linux. Fresh clone in a new virtual environment on 2026-12-06: `python main.py` took 76 s with peak memory 282 MB; `python main.py --full` takes about 210 s (peak about 350 MB), mostly the bootstrap. Tests: `python -m pytest -q`. No GPU, API key, or paid service is necessary for the offline demo. No required system packages beyond a working Python toolchain.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

**Default sample execution:** reads `data/sample/customer_months.csv` (an independent simulation, see [`data/sample/README.md`](data/sample/README.md)) without network access and runs the same protocol as `--full`. It writes the same tables as the full run (`results.csv`, `intervals.csv`, `backtest_folds.csv`, `model_selection.csv`, six analysis tables, four decision tables and `run_config.json`) to `results/sample/`. Sample numbers demonstrate the workflow only and are never used as evidence. Scores can vary by dependency version; compare using the pinned versions and `run_config.json`.

**Expected sample output** (key rows of [`results/sample/results.csv`](results/sample/results.csv); 11,745 raw rows, 10,995 eligible; 188 backtest and 60 later-period churners). Share of churners captured, higher is better:

| Period | Method | Recall@Top10% | Recall@Top20% | Average precision |
|---|---|---:|---:|---:|
| Backtest (pooled) | Dummy (random) | 0.112 | 0.229 | 0.026 |
| Backtest (pooled) | Health-score rule | 0.133 | 0.261 | 0.034 |
| Backtest (pooled) | All features (selected model) | 0.133 | 0.223 | 0.029 |
| Later period | Health-score rule | 0.100 | 0.200 | 0.036 |
| Later period | All features (selected model) | 0.133 | 0.317 | 0.044 |

A fresh clone reproduced every file in `results/sample/` byte for byte with the pinned versions. With other library versions, expect differences in the third decimal place; with so few churners, gaps between methods on the sample are noise and are not evidence (the demo panel is independent synthetic data, not a subset of the source data).

### Full-source evaluation (network required once for download)

```bash
python data/download.py
python main.py --full
```

### Retention copilot and agent (opt-in; local open-weight model, no API key)

Not part of the required pipeline: `python main.py` never imports it. It drafts outreach for accounts on the priority list and blocks any draft the account's data do not support. The model runs on your machine through [Ollama](https://ollama.com), so no key, account or payment is needed and no data leaves the laptop. Needs about 6 GB of free memory and a one-time 5.2 GB model download.

```bash
python -m pip install -r requirements-genai.txt
brew install ollama          # macOS; other systems: see ollama.com
ollama serve                 # leave running in a second terminal
ollama pull qwen3:8b
python copilot.py --full --dry-run     # no model call: retrieval table and one example prompt
python copilot.py --full --compare     # fixed workflow and agent on the same accounts
python copilot.py --full --readable    # no model call: saved drafts as a readable document
```

Two modes, judged by the same checks:

- **Fixed workflow:** retrieve three plays from [`playbook/plays.md`](playbook/plays.md) (TF-IDF), ask `qwen3:8b` for a structured draft with cited claims, check it in plain Python (`src/copilot/checks.py`), and send a blocked draft back once with the reasons.
- **Agent** (`--agent`): the model first investigates with two read-only tools, writing its own playbook searches and reading the account's earlier months, for at most six turns. It then writes the same structured draft, which passes through the same checks and the same single revision. If it never searches, the code supplies plays so it cannot draft without the playbook.

Outputs go to `results/<mode>/copilot_*.csv` and `copilot_drafts.jsonl`; every email, with what the agent looked up and whether the check let it through, is in [`results/full/copilot_drafts_readable.md`](results/full/copilot_drafts_readable.md). Prompts were adjusted only on separate development accounts (`--dev`, files `copilot_dev_*`) before the single evaluation run. The copilot's tests run offline with a stand-in client and are skipped if `pydantic` is not installed.

### Notebooks

For exploratory charts and research commentary, open `notebooks/01_data_exploration.ipynb` in VS Code, selecting your environment as its kernel. It needs `python data/download.py` and `python main.py --full` first: it shows the protocol and reads the result CSVs instead of recomputing them, so it cannot drift from `main.py`. Notebooks supplement, not replace, `main.py`.

## Project layout


```text
eas510-project2-yokibhac/
├── README.md                   # Project overview and setup instructions
├── report.md                   # Research methodology, results, and discussion
├── DECISIONS.md                # What was tried, what failed, what changed, and why
├── main.py                     # Main entry point for ML experiments
├── copilot.py                  # Opt-in retention copilot and agent (local model via Ollama)
├── playbook/plays.md           # Nine retention plays the copilot may recommend
├── requirements-genai.txt      # Extra pinned dependencies for the copilot only
├── config.py                   # Model settings, feature groups, and random seed
├── requirements.txt            # Pinned Python dependencies
├── .gitignore                  # Files excluded from version control
│
├── src/
│   ├── data.py                 # Eligibility filter and split checks
│   ├── features.py             # Usage-trend features (past months only)
│   ├── models.py               # Candidate models and the health-score rule
│   ├── metrics.py              # Recall/Precision@Top k%, Average Precision
│   ├── protocol.py             # Rolling backtest, later-period check, clustered bootstrap
│   ├── analysis.py             # Workload, calibration, error and signal tables
│   ├── decisions.py            # List orderings, health profiles, monthly priority list
│   └── copilot/                # Opt-in extension: retrieval, drafting, agent tools, checks, evaluation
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
└── results/
    ├── sample/                 # Demonstration outputs (never evidence)
    └── full/                   # Full-dataset metrics, tables, and figures (the only evidence)
```

## Limitations and next steps

- The data are synthetic; results should not be generalized to real businesses without external validation.
- The same customers contribute observations in multiple periods; this models future months for known accounts, not performance on entirely unseen businesses.
- An earlier fixed-split protocol was replaced by the rolling backtest; the later period had been inspected under that earlier protocol.
- Choosing the best of six model settings on the backtest makes pooled backtest numbers slightly optimistic; the later period is the check, and it had been inspected before.
- Revenue at risk uses one month's price, not customer lifetime value, and depends on predicted probabilities that ran low in the later period.
- The copilot's checks catch wrong numbers, unretrieved plays, unapproved offers, promises and listed internal phrases, but not misleading wording without a number (for example "open tickets") or every way of comparing a customer with others ("typically" slipped through). An 8B local model is weaker than large hosted models; 23 accounts is a small sample.

Next steps for real use:

- Run a randomised outreach test: contact some listed accounts and hold others back, to learn whether outreach changes churn at all.
- Repeat the analysis on real customer data before trusting any of the effect sizes.
- Put an approve / edit / reject screen in front of the copilot and log what managers change; the acceptance rate is the measure that matters.
- Feed the copilot real ticket text and product documentation, so wording such as "open tickets" can be checked and product features cannot be invented.
- Track the checker's block rate and the review list's recall each month, to notice drift early.


## Contributions and AI assistance

Analysis decisions, code execution, dataset checks, and conclusions are the student's responsibility. AI assistance (ChatGPT, and Claude Code from 2026-12-02) was used for project organization, code drafting and restructuring, running the pipeline during development, tests, documentation, and debugging. Separately, the opt-in copilot runs an open-weight model (Qwen3 8B, locally through Ollama) as a component of the system. Every reported result is checked against the saved CSV evidence in `results/full/`. See `report.md` for the detailed statement.
