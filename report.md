# Predicting SaaS Customer Churn Using Product Engagement and Subscription Behavior

**EAS 510 Project 2 — Working Report (not final)**  
**Author:** Yokibha Chapagain  
**Status:** Preliminary results, November 23, 2026

## 1. Introduction

**Research question.** Does product engagement and its changing patterns improve next-month SaaS churn prediction relative to using subscription and billing features alone? Can a higher-quality ranking support resource-constrained retention review?

## 2. Background and related work

Sanchez Ramirez et al. (2024) demonstrated the value of incorporating product usage data into B2B churn prediction. Sanches et al. (2025) explored machine learning approaches for SaaS churn prediction, while Kotan et al. (2025) investigated feature selection to improve predictive performance.

Building on these studies, this project compares subscription and product engagement features, focusing on whether their combination improves churn prediction and supports more effective customer-retention prioritization.
## 3. Data and initial quality checks

The [Synthetic B2B SaaS Churn & Revenue Sample](https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample) includes 79,817 customer-month records and 5,000 distinct customers from January 2024 to December 2025. After excluding accounts that had already churned and the final observation month, 74,817 rows are eligible, including 1,056 next-month churn events (1.41%). No missing values or duplicate customer-month keys were detected. The price and MRR columns are identical in all records and therefore the redundant MRR column is excluded.

**Limitation:** This is simulated data. The data card specifies license `other`; redistribution terms for the original files have not been established. The independently generated demo sample is not a source-data subset and may require instructor approval under course rules.

## 4. Methodology

**Feature groups and models.** We compare billing features (tenure, subscription plan, price, payment failures), engagement features (sessions, feature usage, active seats), and the two combined. Logistic Regression, Decision Tree and Random Forest are compared with a DummyClassifier that gives every account the training churn rate. Scaling and one-hot encoding sit inside each scikit-learn `Pipeline`, so they are learned from training months only.

**Why the evaluation is out-of-time.** Each row's label is whether the customer churns in the *following* month. A model trained on month *t* has therefore seen churn in month *t+1*. Every scored window is preceded by a one-month gap, so no training label falls inside the window being scored. Eligible rows exclude customers who have already churned and the final month (December 2025), whose outcome is not observed.

**Primary evidence: rolling-origin backtest.** Four three-month windows (Jul–Sep 2024, Oct–Dec 2024, Jan–Mar 2025, Apr–Jun 2025) are each scored by models trained on all earlier months up to the gap. The training set grows from 5,519 to 37,041 customer-months. Predictions from the 12 scored months (597 churners) are pooled. For each feature group, the model with the highest mean AP across the four windows is selected; Logistic Regression won in all three groups.

**Later holdout.** The selected models are refit on all months up to June 2025, July is skipped, and August–November 2025 (266 churners) is scored once. This period was inspected under an earlier fixed-split protocol, so it is reported as a later check rather than an untouched test set.

**Metrics.** Customer success can review only a fixed share of accounts each month. Within each month we select the top 10% or 20% of accounts by predicted risk and report **Recall@Top k%** (share of all next-month churners captured, pooled over months) and **Precision@Top k%**. **Average Precision** summarises the whole ranking. A random ranking captures about k% of churners. With about 1.4% churn, predicted probabilities never reach 0.5, so F1 at that threshold is zero for every model and is not used.

**Uncertainty.** The same customers appear in many months, so rows are not independent. 95% intervals come from 1,000 bootstrap draws that resample whole customers. All feature groups are scored on the same draw, so their differences are paired.

## 5. Results

Share of next-month churners captured by the selected Logistic Regression models, with 95% customer-clustered intervals:

| Features | Backtest @10% | Backtest @20% | Holdout @10% | Holdout @20% |
|---|---:|---:|---:|---:|
| Dummy prior* | 9.4% | 20.1% | 10.9% | 18.4% |
| Billing | 22.8% [19.4, 26.1] | 36.7% [33.2, 40.8] | 26.7% [21.0, 31.7] | 39.5% [33.5, 45.4] |
| Engagement | 39.5% [35.7, 43.3] | 61.8% [57.6, 65.5] | 33.8% [28.4, 39.4] | 52.6% [47.6, 58.8] |
| Combined | **43.4% [39.6, 47.9]** | **63.5% [59.2, 67.4]** | **38.3% [32.0, 44.0]** | **59.4% [53.1, 64.8]** |

\*Equal scores for every account, so the selection is a seeded random draw.

Paired differences in percentage points:

| Contrast | Backtest @10% | Backtest @20% | Holdout @10% | Holdout @20% |
|---|---:|---:|---:|---:|
| Combined − billing | +20.6 [16.9, 25.1] | +26.8 [21.4, 30.7] | +11.7 [5.2, 18.4] | +19.9 [12.4, 26.8] |
| Engagement − billing | +16.8 [11.6, 21.8] | +25.1 [19.0, 29.8] | +7.1 [−0.4, 15.4] | +13.2 [5.3, 22.1] |
| Combined − engagement | +3.9 [0.7, 7.7] | +1.7 [−1.7, 5.3] | +4.5 [−0.4, 9.1] | +6.8 [1.4, 10.3] |

Adding engagement features to billing increased the share of churners captured in both periods and at both capacities; all four intervals exclude zero. The gain is smaller on the holdout (+11.7 points at 10%) than in the backtest (+20.6 points). Engagement alone beat billing alone in all four backtest folds at 10% capacity (`backtest_folds.csv`). Adding billing on top of engagement helped only slightly, and two of the four intervals include zero. Precision remains low: at 10% capacity, 5.5% (backtest) and 6.3% (holdout) of accounts selected by the combined model churn the next month.

Evidence: [`intervals.csv`](results/full/intervals.csv), [`results.csv`](results/full/results.csv), [`backtest_folds.csv`](results/full/backtest_folds.csv), [`model_selection.csv`](results/full/model_selection.csv), [figure](results/full/recall_by_feature_group.png), [notebook](notebooks/01_data_exploration.ipynb).

## 6. Discussion and limitations

Preliminary evidence indicates that product engagement is associated with subsequent churn, but this does not establish causality or show that contacting customers prevents churn. Rare churn (about 1.41% of eligible records), repeated observations per customer, synthetic data, time-boundary decisions, and inspection of the later period limit generalizability. Selecting the best of three models on the backtest makes pooled backtest numbers slightly optimistic; the holdout is the check. Usage trends, experience signals, gradient boosting and a transparent rule-based baseline are tested in later sections.

## 7. Conclusion

_To complete using the final, verified evaluation protocol._

## 8. References

- arti199919. *Synthetic B2B SaaS Churn & Revenue (Sample).* Hugging Face. https://huggingface.co/datasets/arti199919/synthetic-saas-churn-sample


## 9. Contributions and AI assistance

ChatGPT and, from 2026-12-02, Claude Code assisted with organization, code drafting, debugging, and documentation. The student is responsible for executing, examining, and independently explaining all results. All generated text and code should be verified before submission. _Expand this section accurately to describe actual use._
