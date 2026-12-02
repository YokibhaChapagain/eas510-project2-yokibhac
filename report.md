# Predicting SaaS Customer Churn Using Product Engagement and Subscription Behavior

**EAS 510 Project 2 — Working Report (not final)**  
**Author:** Yokibha Chapagain  
**Status:** Preliminary results, November 23, 2026

## 1. Introduction

**Research question.** Does product engagement and its changing patterns improve next-month SaaS churn prediction relative to using subscription and billing features alone? Can a higher-quality ranking support resource-constrained retention review, and is a learned model better than a simple health-score rule?

## 2. Background and related work

Sanchez Ramirez et al. (2024) demonstrated the value of incorporating product usage data into B2B churn prediction. Sanches et al. (2025) explored machine learning approaches for SaaS churn prediction, while Kotan et al. (2025) investigated feature selection to improve predictive performance.

Building on these studies, this project compares subscription and product engagement features, focusing on whether their combination improves churn prediction and supports more effective customer-retention prioritization.
## 3. Data and initial quality checks

The [Synthetic B2B SaaS Churn & Revenue Sample](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample) includes 79,817 customer-month records and 5,000 distinct customers from January 2024 to December 2025. After excluding accounts that had already churned and the final observation month, 74,817 rows are eligible, including 1,056 next-month churn events (1.41%). No missing values or duplicate customer-month keys were detected. The price and MRR columns are identical in all records and therefore the redundant MRR column is excluded.

**Limitation:** This is simulated data. The data card specifies license `other`; redistribution terms for the original files have not been established. The independently generated demo sample is not a source-data subset and may require instructor approval under course rules.

## 4. Methodology

**Design principle.** Every modelling choice and every planned comparison was fixed before the corresponding models were run (summarised in `DECISIONS.md`), and the rolling backtest was reviewed before the later period was scored.

**Feature ladder.** Each step adds one source of information to the previous one: (1) billing: tenure, plan, price, payment failures; (2) plus engagement: sessions, feature usage, active seats; (3) plus usage trends; (4) plus experience signals: support tickets, NPS score, product incidents. Engagement alone is kept as a reference.

**Usage trends.** For sessions and feature usage we compute the change from the previous month and the current value minus the customer's own average over the previous three months (fewer if less history exists). Customers in their first month have no history; they receive zero change and a `has_history` flag of 0, so every row is kept. Each feature looks backwards only, within the same customer, and is built on the full history before any time split. A unit test rewrites all later months and confirms that earlier rows do not change.

**Health-score rule.** A real customer-success team would compare a model against the rule it already has, not against random selection. Our rule averages three within-month percentile ranks: low usage (sessions and feature usage), payment failures, and support tickets. Weights are equal and nothing is fitted. The signals were chosen after exploratory analysis had shown that churners have lower usage, more tickets and more payment failures, so the rule was not designed blind; its direction and equal weights were fixed before it was evaluated.

**Models.** A DummyClassifier (training churn rate for everyone), Logistic Regression, Decision Tree, Random Forest, and histogram gradient boosting with three settings fixed in advance (library defaults; shallow trees with a low learning rate; heavily regularised). Scaling and one-hot encoding sit inside each scikit-learn `Pipeline`, so they are learned from training months only. Classes are not rebalanced: the decision is a ranking, and rebalancing would distort predicted probabilities.

**Why the evaluation is out-of-time.** Each row's label is whether the customer churns in the *following* month. Every scored window is preceded by a one-month gap, so no training label falls inside the window being scored. Eligible rows exclude customers who have already churned and the final month (December 2025), whose outcome is not observed.

**Primary evidence: rolling-origin backtest.** Four three-month windows (Jul–Sep 2024, Oct–Dec 2024, Jan–Mar 2025, Apr–Jun 2025) are each scored by models trained on all earlier months up to the gap. The training set grows from 5,519 to 37,041 customer-months. Predictions from the 12 scored months (597 churners) are pooled. For each feature set, the model with the highest mean AP across the four windows is selected.

**Previously inspected later-period evaluation.** The selected models are refit on all months up to June 2025, July is skipped, and August–November 2025 (266 churners) is scored. This period was inspected under two earlier protocols, so it is not an untouched holdout. To limit its influence, all choices were made on the backtest, the later period was scored for every ladder step regardless of backtest results, and nothing was changed afterwards.

**Metrics.** Customer success can review only a fixed share of accounts each month. Within each month we select the top 10% or 20% of accounts by predicted risk and report **Recall@Top k%** (share of all next-month churners captured, pooled over months) and **Precision@Top k%**. **Average Precision** summarises the whole ranking. A random ranking captures about k% of churners. With about 1.4% churn, predicted probabilities never reach 0.5, so F1 at that threshold is zero for every model; accuracy would be 98.6% for a model that flags nobody.

**Uncertainty and planned tests.** The same customers appear in many months, so rows are not independent. 95% intervals come from 1,000 bootstrap draws that resample whole customers; a customer scored in several backtest windows is drawn with all of their rows (verified by a unit test). All models are scored on the same draw, so differences are paired. Four comparisons were declared in advance: H1 (engagement adds to billing), H2 (trends add), H3 (experience signals add), and the full model against the health-score rule. Any other comparison is exploratory.

## 5. Results

**Model selection.** Logistic Regression had the highest mean backtest AP in every feature set. The Decision Tree, Random Forest and all three gradient boosting settings ranked below it throughout (`model_selection.csv`).

Share of next-month churners captured, with 95% customer-clustered intervals:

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

Paired differences in percentage points:

| Test | Backtest @10% | Backtest @20% | Later period @10% | Later period @20% |
|---|---:|---:|---:|---:|
| H1: engagement adds to billing | +20.6 [16.9, 25.1] | +26.8 [21.4, 30.7] | +11.7 [5.2, 18.4] | +19.9 [12.4, 26.8] |
| H2: usage trends add | +1.2 [−1.2, 3.0] | +2.0 [0.2, 4.0] | +0.4 [−2.7, 3.9] | +0.8 [−2.2, 3.5] |
| H3: experience signals add | +3.2 [0.0, 5.9] | +0.3 [−2.1, 3.5] | +4.5 [−0.4, 9.1] | +5.3 [2.2, 9.1] |
| Full model − health-score rule | +7.2 [2.7, 10.3] | +3.9 [0.2, 7.6] | +1.1 [−4.4, 5.7] | +3.0 [−2.4, 8.8] |
| *Exploratory:* experience without NPS | +1.7 [−1.1, 5.1] | +1.5 [−1.2, 4.6] | +4.9 [−0.4, 9.4] | +4.9 [1.4, 9.0] |

**H1: supported.** Adding engagement to billing increased the share of churners captured in both periods and at both capacities, and all four intervals exclude zero. The gain was smaller in the later period (+11.7 points at 10%) than in the backtest (+20.6 points).

**H2: not supported.** Usage trends added two points or less. Three of the four intervals include zero and the fourth barely excludes it. Once the current usage level is known, how usage changed over recent months adds little in this dataset.

**H3: mixed.** Experience signals added +3.2 points at 10% capacity in the backtest (interval touching zero) and nothing at 20%; in the later period the pattern reversed (+4.5 at 10% with an interval including zero, +5.3 at 20% excluding it). The exploratory run without NPS is also inconsistent: the gain mostly disappears in the backtest but remains in the later period. We do not claim a reliable benefit.

**Model against rule: a modest and unstable advantage.** The health-score rule, with no training, captured 40.5% of churners at 10% capacity in the backtest and 42.1% in the later period. The full model beat it by 7.2 points in the backtest (interval excludes zero), but in the later period the difference was +1.1 points with an interval from −4.4 to +5.7: 115 churners captured against 112, out of 266.

**Precision.** At 10% capacity, 6.1% (backtest) and 7.1% (later period) of the accounts selected by the full model churn the next month; most reviewed accounts would not have churned.

Evidence: [`intervals.csv`](results/full/intervals.csv), [`results.csv`](results/full/results.csv), [`backtest_folds.csv`](results/full/backtest_folds.csv), [`model_selection.csv`](results/full/model_selection.csv), [figure](results/full/recall_by_feature_group.png), [notebook](notebooks/01_data_exploration.ipynb).

## 6. Discussion and limitations

Preliminary evidence indicates that product engagement is associated with subsequent churn, but this does not establish causality or show that contacting customers prevents churn. Rare churn (about 1.41% of eligible records), repeated observations per customer, synthetic data, time-boundary decisions, and inspection of the later period limit generalizability. Selecting the best of six model settings on the backtest makes pooled backtest numbers slightly optimistic; the later period is the check, and it had been inspected before.

## 7. Conclusion

_To complete using the final, verified evaluation protocol._

## 8. References

- arti199919. *Synthetic B2B SaaS Churn & Revenue (Sample).* Hugging Face. https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample


## 9. Contributions and AI assistance

ChatGPT and, from 2026-12-02, Claude Code assisted with organization, code drafting, debugging, and documentation. The student is responsible for executing, examining, and independently explaining all results. All generated text and code should be verified before submission. _Expand this section accurately to describe actual use._
