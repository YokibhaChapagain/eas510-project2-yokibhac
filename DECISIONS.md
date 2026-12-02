# Research decisions: what we tried, what failed, what we changed

A short record of the thinking behind this project. Numbers quoted here come from
`results/full/`. Full method and results are in `report.md`.

## 1. What did not work, and what we changed

| First approach | Problem found | What we did instead |
|---|---|---|
| Model code in both the notebook and `main.py` | The two copies drifted (different Random Forest size and tie-breaking), so two "full" result sets disagreed, and one README figure matched neither | One code path in `src/`; the notebook only reads the result files |
| One fixed train / validation / test split | A single split can be lucky, and gave no measure of uncertainty | Rolling-origin backtest over four 3-month windows, pooled, as the primary evidence |
| Calling Aug–Nov 2025 a test set | That period had already been looked at during development | It is reported as a *previously inspected later-period evaluation*; every choice is made on the backtest |
| Point estimates only | A gap of 15 churners out of 266 could be noise | 95% intervals from a bootstrap that resamples whole customers, paired across models |
| Random selection as the only baseline | No real team compares a model against random | A rule-based health score a customer-success team could run with no model |
| Recall at 20% capacity only | Conclusions might depend on one cut-off | Recall and precision at both 10% and 20% |
| Demo sample stored as three pre-split files | Sample and full data ran through different code | One raw demo panel that goes through exactly the same steps |

## 2. Ideas we tested that did not pay off (kept and reported as they are)

| Idea | Result | Decision |
|---|---|---|
| Usage trends (H2): change from last month, gap from own 3-month average | Added 2 points or less; three of four intervals include zero | Reported as not supported; features stay in the ladder so the test is visible |
| Gradient boosting, Random Forest, Decision Tree | Logistic Regression had the best mean backtest AP in every feature set | Logistic Regression used throughout; simpler and easier to explain |
| Experience signals (H3): tickets, NPS, incidents | Helped in some comparisons, not consistently across periods or capacities | Reported as mixed; no claim of a reliable gain |
| Learned model against the health-score rule | +7.2 points at 10% capacity in the backtest, but +1.1 [−4.4, 5.7] in the later period | Reported as a modest, unstable advantage |

## 3. Choices fixed before the models were run

These were written down before running, so results could not shape them.

- **Feature ladder:** billing → + engagement → + usage trends → + experience signals. Each step adds one source of information.
- **Four planned tests:** H1 (engagement adds to billing), H2 (trends add), H3 (experience adds), full model against the health-score rule. Everything else is labelled exploratory.
- **Health-score rule:** equal-weight average of three within-month ranks (low usage, payment failures, support tickets). Nothing is fitted. The signals were chosen after exploratory analysis had shown they differ between churners and others, so the rule was not designed blind.
- **Gradient boosting:** exactly three settings (library defaults, shallow and slow, heavily regularised). A small fixed set gives boosting a fair chance without searching for a result.
- **Model choice:** per feature set, highest mean Average Precision across the backtest windows.
- **No class rebalancing:** the decision is a ranking, and rebalancing would distort predicted probabilities.
- **NPS check:** monthly NPS for every account is unrealistic in practice, so the full model is also run without it.

## 4. How leakage is prevented

- **Label timing.** A row's label is churn in the *next* month. Each scored window is preceded by a one-month gap, so no training label falls inside it.
- **Features.** Trend features use only the same customer's current and earlier months and are built before any time split. A test rewrites all later months and checks earlier rows do not change.
- **Preprocessing.** Scaling and encoding sit inside each scikit-learn `Pipeline` and are fitted on training months only.
- **Eligibility.** Rows of customers who already churned, and the final month (no observed outcome), are excluded.
- **Uncertainty.** A test confirms each bootstrap draw contains whole customers, including customers scored in several windows.

## 5. Later-period evaluations (Aug–Nov 2025)

The backtest was reviewed, and all choices fixed, before run 3. Nothing was changed after it.

| Run | When | What was scored |
|---|---|---|
| 1 | Before Dec 2, 2026 | Fixed-split protocol; billing, engagement, combined |
| 2 | Dec 2, 2026 | Rolling protocol; billing, engagement, combined |
| 3 | Dec 2, 2026 | Rolling protocol; full feature ladder and health-score rule |

Results from runs 1 and 2 are superseded and remain in git history (commit `16f119b` for
the fixed-split outputs, `97c9654` for the first rolling-protocol outputs).

## 6. Known limitations

- The data are synthetic: findings show the method works, not how real customers behave.
- Low usage may be a symptom of a decision to leave, not its cause. No intervention data exist, so nothing here shows that contacting an account prevents churn.
- Choosing the best of six model settings on the backtest makes pooled backtest numbers slightly optimistic.
- The later period was inspected before, and the backtest and later period disagree on the size of some effects.
- The same customers appear across periods, so this predicts future months for known accounts, not for unseen businesses.
