# Predicting SaaS Customer Churn Using Product Engagement and Subscription Behavior, with an AI Retention Agent

**EAS 510 Project 2 — Report**  
**Author:** Yokibha Chapagain  
**Status:** Results as of December 6, 2026.

## Abstract

Customer-success teams can contact only a fraction of accounts each month, so churn prediction is a ranking problem. Using a synthetic B2B SaaS panel (74,817 eligible customer-months from 5,000 customers, 1.41% monthly churn), this project asks whether product engagement improves next-month churn ranking beyond billing and subscription data, and whether a learned model beats a simple health-score rule. Features are added in a fixed ladder (billing, engagement, usage trends, experience signals). Models are compared in a rolling-origin backtest (four three-month windows, 597 churners) and checked on a previously inspected later period (August–November 2025, 266 churners), with customer-clustered bootstrap intervals. The main metric is the share of next-month churners captured when the top 10% or 20% of accounts are reviewed. Engagement added 20.6 points at 10% capacity in the backtest and 11.7 in the later period (H1 supported). Usage trends added nothing reliable (H2) and experience signals helped inconsistently (H3). Logistic Regression beat tree ensembles, but a three-signal rule with no training came within 7.2 points in the backtest and 1.1 points later. Ordering the list by revenue at risk trades churners reached for revenue reached. An opt-in drafting assistant on a local language model showed that deterministic checks stop invented numbers but not misleading wording, and a tool-using agent did not outperform a fixed workflow. The data are synthetic and show associations, not the effect of outreach.

## 1. Introduction

**Problem and motivation.** A subscription business loses recurring revenue when customers cancel, and a customer-success team can contact only a limited number of accounts each month. So the practical question is which accounts to review first. Billing data (plan, price, failed payments) are always available; product usage needs instrumentation. If usage adds little, a team can rank risk with data it already holds.

**Scope.** One synthetic B2B SaaS dataset; next-month churn; monthly review lists at 10% and 20% capacity; interpretable models compared with a rule-based baseline. The causal effect of outreach is out of scope. An opt-in extension (5.6) tests drafting outreach for listed accounts with a language model.

**Research question.** Does product engagement and its changing patterns improve next-month SaaS churn prediction relative to using subscription and billing features alone? Can a higher-quality ranking support resource-constrained retention review, and is a learned model better than a simple health-score rule?

## 2. Background and related work

Sanchez Ramirez et al. (2024) demonstrated the value of incorporating product usage data into B2B churn prediction. Sanches et al. (2025) explored machine learning approaches for SaaS churn prediction, while Kotan et al. (2025) investigated feature selection to improve predictive performance.

These studies mostly report classification performance on random splits. This project differs in three ways: it evaluates out-of-time with a gap so that no future label informs training; it measures recall at a fixed review capacity rather than accuracy, because churn is rare; and it compares learned models with a rule a team could run without machine learning.

## 3. Data and initial quality checks

The [Synthetic B2B SaaS Churn & Revenue Sample](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample) includes 79,817 customer-month records and 5,000 distinct customers from January 2024 to December 2025. After excluding accounts that had already churned and the final observation month, 74,817 rows are eligible, including 1,056 next-month churn events (1.41%). The analysed version is Hugging Face revision `06d8ea8`, retrieved on 24 November 2026 by `data/download.py`. No missing values or duplicate customer-month keys were detected. The price and MRR columns are identical in all records and therefore the redundant MRR column is excluded.

**Limitation:** This is simulated data. The data card specifies license `other`; redistribution terms are unclear, so the raw files are not redistributed. The bundled demo sample (`data/sample/`) is an independently generated panel with the same columns; it only shows that the pipeline runs and is never used as evidence.

## 4. Methodology

**Design principle.** Every modelling choice and every planned comparison was fixed before the corresponding models were run (summarised in `DECISIONS.md`), and the rolling backtest was reviewed before the later period was scored.

**Feature ladder.** Each step adds one source of information to the previous one: (1) billing: tenure, plan, price, payment failures; (2) plus engagement: sessions, feature usage, active seats; (3) plus usage trends; (4) plus experience signals: support tickets, NPS score, product incidents. Engagement alone is kept as a reference.

**Usage trends.** For sessions and feature usage we compute the change from the previous month and the current value minus the customer's own average over the previous three months (fewer if less history exists). First-month customers receive zero change and a `has_history` flag of 0, so every row is kept. Each feature looks backwards only, within the same customer, and is built before any time split; a unit test rewrites all later months and confirms earlier rows do not change.

**Health-score rule.** A real team would compare a model against the rule it already has, not against random selection. Our rule averages three within-month percentile ranks: low usage (sessions and feature usage), payment failures, and support tickets. Weights are equal and nothing is fitted. The signals were chosen after exploratory analysis, so the rule was not designed blind; its form was fixed before it was evaluated.

**Models.** A DummyClassifier (training churn rate for everyone), Logistic Regression, Decision Tree, Random Forest, and histogram gradient boosting with three settings fixed in advance (library defaults; shallow trees with a low learning rate; heavily regularised). Scaling and one-hot encoding sit inside each scikit-learn (Pedregosa et al., 2011) `Pipeline`, so they are learned from training months only. Classes are not rebalanced: the decision is a ranking, and rebalancing would distort predicted probabilities.

**Why the evaluation is out-of-time.** Each row's label is whether the customer churns in the *following* month. Every scored window is preceded by a one-month gap, so no training label falls inside the window being scored.

**Primary evidence: rolling-origin backtest.** Four three-month windows (Jul–Sep 2024, Oct–Dec 2024, Jan–Mar 2025, Apr–Jun 2025) are each scored by models trained on all earlier months up to the gap. The training set grows from 5,519 to 37,041 customer-months. Predictions from the 12 scored months (597 churners) are pooled. For each feature set, the model with the highest mean AP across the four windows is selected.

**Previously inspected later-period evaluation.** The selected models are refit on all months up to June 2025, July is skipped, and August–November 2025 (266 churners) is scored. This period was inspected under two earlier protocols, so it is not an untouched holdout. All choices were made on the backtest, every ladder step was scored regardless of backtest results, and nothing was changed afterwards.

**Metrics.** Customer success can review only a fixed share of accounts each month. Within each month we select the top 10% or 20% of accounts by predicted risk and report **Recall@Top k%** (share of all next-month churners captured, pooled over months) and **Precision@Top k%**. **Average Precision** summarises the whole ranking. With about 1.4% churn, predicted probabilities never reach 0.5, so F1 at that threshold is zero for every model, and accuracy would be 98.6% for a model that flags nobody. For every metric reported here, higher is better.

**Uncertainty and planned tests.** The same customers appear in many months, so rows are not independent. 95% intervals come from 1,000 bootstrap draws that resample whole customers with all of their rows (verified by a unit test). All models are scored on the same draw, so differences are paired. Four comparisons were declared in advance: H1 (engagement adds to billing), H2 (trends add), H3 (experience signals add), and the full model against the health-score rule. Any other comparison is exploratory.

## 5. Results

**Model selection.** Logistic Regression had the highest mean backtest AP in every feature set. The Decision Tree, Random Forest and all three gradient boosting settings ranked below it throughout (`model_selection.csv`). All result files are in [`results/full/`](results/full/); every setting is in [`config.py`](config.py), and each run saves the settings it used in [`results/full/run_config.json`](results/full/run_config.json).

**Table 1.** Baselines (random, health-score rule) against Logistic Regression on each feature set: share of next-month churners captured (higher is better), with 95% customer-clustered intervals (`results/full/intervals.csv`).

| Features | Backtest @10% | Backtest @20% | Later period @10% | Later period @20% |
|---|---:|---:|---:|---:|
| Random (Dummy)* | 9.4% | 20.1% | 10.9% | 18.4% |
| Health-score rule (no ML) | 40.5% [36.7, 44.8] | 62.0% [58.2, 66.3] | 42.1% [35.6, 48.2] | 62.4% [56.1, 68.3] |
| Billing | 22.8% [19.4, 26.1] | 36.7% [33.2, 40.8] | 26.7% [21.0, 31.7] | 39.5% [33.5, 45.4] |
| Engagement only (reference) | 39.5% [35.7, 43.3] | 61.8% [57.6, 65.5] | 33.8% [28.4, 39.4] | 52.6% [47.6, 58.8] |
| Billing + engagement | 43.4% [39.6, 47.9] | 63.5% [59.2, 67.4] | 38.3% [32.0, 44.0] | 59.4% [53.1, 64.8] |
| + usage trends | 44.6% [40.3, 48.4] | 65.5% [61.3, 69.3] | 38.7% [32.5, 44.6] | 60.2% [53.9, 65.1] |
| + experience signals (all) | 47.7% [43.3, 51.6] | 65.8% [62.0, 70.0] | 43.2% [36.2, 48.6] | 65.4% [59.8, 70.5] |

\*Equal scores for every account, so the selection is a seeded random draw.

![Two bar charts of the share of next-month churners captured at top-10% and top-20% review capacity, with 95% intervals, for random selection, the health-score rule, billing, plus engagement, plus trends and plus experience. Left: pooled backtest; right: later period. Adding engagement to billing gives the largest jump, and the health-score rule is close to the full model.](results/full/recall_by_feature_group.png)

*Figure 1. Share of churners captured (%, higher is better) by feature set and review capacity, with 95% customer-clustered intervals. Source: `results/full/recall_by_feature_group.png`.*

Paired differences in percentage points:

| Test | Backtest @10% | Backtest @20% | Later period @10% | Later period @20% |
|---|---:|---:|---:|---:|
| H1: engagement adds to billing | +20.6 [16.9, 25.1] | +26.8 [21.4, 30.7] | +11.7 [5.2, 18.4] | +19.9 [12.4, 26.8] |
| H2: usage trends add | +1.2 [−1.2, 3.0] | +2.0 [0.2, 4.0] | +0.4 [−2.7, 3.9] | +0.8 [−2.2, 3.5] |
| H3: experience signals add | +3.2 [0.0, 5.9] | +0.3 [−2.1, 3.5] | +4.5 [−0.4, 9.1] | +5.3 [2.2, 9.1] |
| Full model − health-score rule | +7.2 [2.7, 10.3] | +3.9 [0.2, 7.6] | +1.1 [−4.4, 5.7] | +3.0 [−2.4, 8.8] |
| *Exploratory:* experience without NPS | +1.7 [−1.1, 5.1] | +1.5 [−1.2, 4.6] | +4.9 [−0.4, 9.4] | +4.9 [1.4, 9.0] |

**H1: supported.** All four intervals exclude zero, though the gain is smaller in the later period.

**H2: not supported.** Usage trends added two points or less, and three of the four intervals include zero. Once the current usage level is known, recent change adds little in this dataset.

**H3: mixed.** Experience signals added +3.2 points at 10% capacity in the backtest (interval touching zero) and nothing at 20%; the later period reversed the pattern. The exploratory run without NPS is equally inconsistent. We do not claim a reliable benefit.

**Model against rule: a modest and unstable advantage.** The full model's 7.2-point lead at 10% in the backtest shrinks to 1.1 in the later period: 115 churners captured against 112, out of 266.

**Precision.** At 10% capacity, 6.1% (backtest) and 7.1% (later period) of accounts selected by the full model churn the next month.

### 5.1 What a customer-success team would see

At 10% capacity a team reviews about 390 accounts a month in the backtest and 404 in the later period (Appendix Table A1, `operations.csv`). The full model reaches about 3.6 more churners per month than the rule in the backtest and under one more in the later period. Either way, 14 to 19 accounts are reviewed per churner reached, and more than half of all churners are not on the list.

### 5.2 Are the predicted probabilities believable?

Accounts are sorted into ten equal-sized bands by predicted risk (Appendix Table A2, `calibration.csv`); bands 1 to 5 together hold under 9% of churners. In the backtest, predicted and actual churn agree closely in bands 1 to 7; the model runs slightly low in bands 8 and 9. In the later period the model under-predicts: it expects 1.33% churn where 1.65% occurred, because churn was higher than in its training months. The top band holds 46% (backtest) and 43% (later period) of all churners, yet churns at only 6 to 7%, which is why precision is low at any practical capacity.

### 5.3 Who is selected, and who is missed

These views are descriptive and were not used to change the model. By plan (backtest, full model, 10% capacity; Appendix Table A5, `errors_by_plan.csv`), the review list leans towards Starter accounts: 45.5% of accounts but 61.1% of the list. Pro churners are reached less often than Starter churners in both periods; Enterprise has too few churners (10 and 4) to judge. Because the list favours the cheapest plan, ranking by risk is not ranking by revenue at risk.

Comparing the average profile of churners the model reached and missed (Appendix Table A3, `churner_profiles.csv`), missed churners sit between reached churners and the average account on every signal (feature usage score 18.8 for reached churners, 35.1 for missed, 47.4 for all accounts): the model finds churn with strong warning signs and misses churn with mild ones. The later period shows the same pattern.

### 5.4 Which signals the model relies on

Two views of the full Logistic Regression model: the drop in pooled backtest recall when one signal is shuffled (`permutation_importance.csv`, ten shuffles each), and the standardised coefficient from each of five training windows (`coefficients.csv`). Appendix Table A4 lists the six most influential signals. Feature usage score matters most (shuffling it cuts recall at 10% by 17.7 points), followed by support tickets, sessions and payment failures, each with a stable direction. These are the health-score rule's signals, which explains why the rule comes so close. Trend, plan and price coefficients are near zero or change sign between windows, so they are not interpreted.

These are associations. A drop in usage may be a symptom of a decision already made rather than a cause of churn, and the data contain no interventions, so nothing here shows that changing a signal would retain a customer.

### 5.5 How should the review list be ordered?

Three ways to fill the same 10% capacity were defined before running: churn risk alone; risk multiplied by monthly price (expected monthly revenue at risk); and the health-score rule (`strategies.csv`, `strategy_intervals.csv`).

![Two bar charts at 10% review capacity comparing three list orderings: risk only, risk times price, and the health-score rule. Blue bars show the share of churners reached and orange bars the share of churning revenue reached, with 95% intervals. Risk times price reaches the fewest churners (27 and 28%) but the most churning revenue (55 and 57%).](results/full/list_ordering_tradeoff.png)

*Figure 2. Churners and churning revenue reached (%, higher is better) by list ordering at 10% capacity, with 95% customer-clustered intervals; exact values and the Starter share of each list are in Appendix Table A6.*

Weighting by price trades one goal for another. It reaches about 10 fewer churners per month (−20.6 points [−24.4, −16.1] in the backtest; −15.0 [−20.8, −8.1] later) but more of the monthly revenue that churns (+6.5 points [1.1, 13.0]; +15.5 [4.9, 26.5]), and the share of Starter accounts on the list falls from 61% to 11%. Which is right depends on whether the team is measured on accounts or revenue kept; the data cannot decide that. Revenue here is one month's price, not lifetime value, and the ordering relies on probabilities that ran low in the later period (5.2).

**Health profiles.** Each listed account is labelled by the signal group that adds most to its risk (coefficient times the account's standardised value), or "mixed" if no group explains half (`health_profiles.csv`). In the backtest list, 77.3% are low usage, 11.8% mixed, 7.2% support friction and 3.7% payment trouble. Churn rates are similar across profiles (5.9% to 8.1%), so a profile suggests which conversation to have, not who is more likely to leave. Payment-trouble accounts are few (173, 14 churners) but pay most ($677 a month on average against $147 for low usage). In the later period the other profiles hold under 100 accounts each, so no conclusion is drawn for them. `priority_list.csv` is the worklist for the latest month: risk, revenue at risk, profile and the three signals raising risk most.

### 5.6 Opt-in extension: retention copilot and agent

`copilot.py` drafts outreach for listed accounts with an open-weight model, Qwen3 8B (Qwen Team, 2025), run locally through Ollama (2026); the main pipeline never imports it. Two modes are compared on the same 23 accounts, spread over the profiles. The **workflow** retrieves three of nine plays (`playbook/plays.md`, written for this project) by text similarity and asks for one structured draft: chosen play, email, internal notes, and claims that each cite an account field and value. The **agent** first investigates with two read-only tools, writing its own playbook searches and reading the account's earlier months, for at most six turns. Both drafts pass the same plain-Python checks, which block wrong or invented numbers, unretrieved plays, unapproved offers, promises and internal language; a blocked draft is returned once with the reasons. Prompts were adjusted on six separate development accounts, then frozen before one evaluation run.

| Out of 23 accounts (`copilot_summary.csv`) | Workflow | Agent |
|---|---|---|
| Valid structured draft | 22 | 22 |
| Passed all checks first time / after revision | 13 / 19 | 10 / 17 |
| Withheld | 3 | 5 |
| Chosen play written for the account's profile | 15 | 12 |
| Planted faults caught | 114 of 114 | 102 of 102 |
| Input / output tokens (thousands) | 37 / 35 | 134 / 73 |

The agent did not beat the workflow: it was blocked more often, chose fitting plays less often, and used three times the input. The expectation written before the run, that its own searches would help "mixed" accounts, was not supported (one fitting play against none). It looked up history in only 6 of 22 accounts.

The checks caught every planted fault and blocked real errors, but they are not enough. Reading all 36 drafts that passed found a problem the checks missed in 7 of 19 workflow and 7 of 17 agent drafts (`copilot_review.csv`): wording such as "open tickets" or "last month" that the data do not support, comparisons with "usual" activity, an internal score quoted to the customer, and one invented product feature. A person must read every draft.

Evidence: every table named above is a CSV in [`results/full/`](results/full/); see also the [figure](results/full/recall_by_feature_group.png) and the [notebook](notebooks/01_data_exploration.ipynb).

## 6. Discussion and limitations

**Answer to the question.** On this panel, engagement data clearly improve churn ranking beyond billing data (H1, both periods, both capacities). Beyond current engagement little more helps: recent change in usage adds nothing reliable (H2), and support, NPS and incident signals help only in some comparisons (H3). The more instructive result is how close the untrained rule comes. The model leans on the same four signals the rule uses (5.4), so most of its value lies in choosing the right signals; fitting their weights adds little.

**Errors and trade-offs.** More than half of churners are never on the list, and those missed show only mild warning signs (5.3). Precision is 6–7% at 10% capacity, so most outreach reaches accounts that would have stayed. The list favours Starter accounts; ordering by revenue at risk changes who is reached without improving the list (5.5). Probabilities ran low in the later period because churn rose, so staffing planned from predicted counts would fall short.

**What the results do not establish.** Associations are not causes: low usage may be a symptom of a decision to leave, and the data contain no interventions, so nothing here shows that contacting an account prevents churn. The data are synthetic, the same customers appear in every period, the later period had been inspected before, and choosing the best of six model settings on the backtest makes pooled backtest numbers slightly optimistic. The copilot test covers 23 accounts and one small local model.

**Lessons and next steps.** Fixing comparisons in advance, testing against the team's existing rule and reporting recall at fixed capacity turned "the model wins" into "the model adds a little". Next steps are a randomised outreach test (contact some listed accounts, hold others out), replication on real customer data, and, for the copilot, a human approval step whose edits are logged.

## 7. Conclusion

On this synthetic panel, product engagement improves churn ranking beyond billing data: at 10% review capacity the share of churners reached rose by 20.6 points in the backtest and 11.7 in the later period. Usage trends and experience signals added little reliable value, Logistic Regression beat more complex models, and a three-signal rule with no training came close to the model. For a customer-success team this supports starting with the rule, choosing deliberately between account- and revenue-based ordering, and treating every list and every drafted message as a starting point for a person's judgement.

## 8. References

- arti199919. (2025). *Synthetic B2B SaaS churn & revenue (sample)* [Data set]. Hugging Face. Revision 06d8ea8, retrieved November 24, 2026. https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample
- Kotan, M., et al. (2025). A novel methodological approach to SaaS churn prediction using whale optimization algorithm. *PLOS ONE, 20*(5), e0319998. https://doi.org/10.1371/journal.pone.0319998
- Ollama. (2026). *Ollama* (Version 0.40.21) [Computer software]. https://ollama.com
- Pedregosa, F., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research, 12*, 2825–2830.
- Qwen Team. (2025). *Qwen3 technical report* (arXiv:2505.09388). arXiv. https://arxiv.org/abs/2505.09388
- Sanches, H. E., Possebom, A. T., & Aylon, L. B. R. (2025). Churn prediction for SaaS company with machine learning. *Innovation & Management Review, 22*(2), 130–142.
- Sanchez Ramirez, J., Coussement, K., De Caigny, A., Benoit, D. F., & Guliyev, E. (2024). Incorporating usage data for B2B churn prediction modeling. *Industrial Marketing Management*.

## 9. Contributions and AI assistance

ChatGPT assisted with early organisation and drafting. From 2026-12-02, Claude Code assisted with restructuring the code into modules, implementing the evaluation protocol, the analyses, the decision layer and the copilot, writing tests, running the pipeline during development, and drafting documentation including parts of this report. The author set the research question, approved each methodology decision before it was run, reviews every change before committing it, and is responsible for all results and conclusions. Every number is traceable to a file in `results/full/`. Separately, the retention copilot runs an open-weight model (Qwen3 8B) locally as a component of the system (5.6); the reading of its drafts in 5.6 was done with AI assistance and checked by the author.

## Appendix: supplementary tables

Detailed tables behind sections 5.1–5.4, from the same `results/full/` files.

**Table A1.** The same results expressed as monthly workload at 10% review capacity (`operations.csv`).

| Ranking method | Period | Reviews / month | Churners / month | Caught / month | Reviews per churner caught | Lift over random |
|---|---|---:|---:|---:|---:|---:|
| Health-score rule | Backtest | 390 | 49.8 | 20.2 | 19 | 4.1× |
| Billing | Backtest | 390 | 49.8 | 11.3 | 34 | 2.3× |
| + experience (full model) | Backtest | 390 | 49.8 | 23.8 | 16 | 4.8× |
| Health-score rule | Later period | 404 | 66.5 | 28.0 | 14 | 4.2× |
| Billing | Later period | 404 | 66.5 | 17.8 | 23 | 2.7× |
| + experience (full model) | Later period | 404 | 66.5 | 28.8 | 14 | 4.3× |

**Table A2.** Accounts are sorted into ten equal-sized bands by predicted risk; the upper five are shown, and bands 1 to 5 together hold under 9% of churners (`calibration.csv`).

| Risk band (1 = lowest) | Backtest: predicted | Backtest: actual | Backtest: share of churners | Later: predicted | Later: actual | Later: share of churners |
|---:|---:|---:|---:|---:|---:|---:|
| 6 | 0.58% | 0.64% | 5.0% | 0.74% | 1.36% | 8.3% |
| 7 | 0.86% | 0.94% | 7.4% | 1.08% | 1.12% | 6.8% |
| 8 | 1.30% | 1.69% | 13.2% | 1.63% | 1.80% | 10.9% |
| 9 | 2.16% | 2.67% | 20.9% | 2.60% | 3.78% | 22.9% |
| 10 | 5.71% | 5.81% | 45.6% | 6.03% | 7.06% | 42.9% |

**Table A3.** Average profile of churners the model reached and missed (`churner_profiles.csv`).

| Group (backtest) | Customer-months | Sessions | Feature usage | Active seats | Payment failures | Support tickets | NPS | Tenure (months) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Caught churners | 285 | 14.9 | 18.8 | 2.5 | 0.47 | 2.36 | 1.9 | 6.0 |
| Missed churners | 312 | 22.3 | 35.1 | 4.1 | 0.25 | 1.39 | 3.5 | 7.3 |
| All accounts | 46,785 | 29.9 | 47.4 | 6.6 | 0.15 | 1.09 | 4.7 | 6.5 |

**Table A4.** Two views of the full Logistic Regression model: the drop in pooled backtest recall when one signal is shuffled (`permutation_importance.csv`, ten shuffles each), and the standardised coefficient from each of five training windows (`coefficients.csv`). The six most influential signals.

| Signal shuffled | Drop in Recall@Top10% (points) | Drop in Recall@Top20% (points) | Coefficient per 1 SD (mean of 5 fits) | Same direction in all fits |
|---|---:|---:|---:|---|
| Feature usage score | 17.7 | 19.0 | −0.77 | yes |
| Support tickets | 8.1 | 5.1 | +0.34 | yes |
| Sessions | 6.8 | 4.6 | −0.48 | yes |
| Payment failures | 6.5 | 3.5 | +0.30 | yes |
| Monthly price | 3.0 | −0.2 | +0.11 | no |
| Tenure | 2.7 | −0.9 | −0.17 | yes |

**Table A5.** Who is selected and caught by plan; backtest, full model, 10% capacity (`errors_by_plan.csv`).

| Plan | Share of accounts | Share of review list | Churners | Caught | Recall | Later period: caught / churners |
|---|---:|---:|---:|---:|---:|---:|
| Starter | 45.5% | 61.1% | 345 | 183 | 53.0% | 71 / 147 |
| Pro | 35.9% | 25.2% | 181 | 65 | 35.9% | 32 / 85 |
| Business | 16.8% | 11.3% | 61 | 29 | 47.5% | 10 / 30 |
| Enterprise | 1.8% | 2.4% | 10 | 8 | 80.0% | 2 / 4 |

**Table A6.** List orderings at 10% capacity (`strategies.csv`, `strategy_intervals.csv`).

| Ordering (10% capacity) | Churners reached, backtest | Churning revenue reached, backtest | Churners reached, later | Churning revenue reached, later | Starter share of list (backtest) |
|---|---:|---:|---:|---:|---:|
| Risk only | 47.7% | 48.7% [41.2, 55.4] | 43.2% | 41.1% [29.5, 51.9] | 61.1% |
| Risk × price | 27.1% [23.6, 30.8] | 55.3% [48.2, 61.4] | 28.2% [23.0, 33.6] | 56.6% [45.1, 66.9] | 10.8% |
| Health-score rule | 40.5% | 35.8% [29.9, 43.2] | 42.1% | 36.6% [25.8, 48.5] | 59.2% |
