# Archived: superseded notebook outputs (not evidence)

Kept only for comparison. Do not cite these files in `report.md` or the README.

- `validation_model_comparison.csv`, `test_model_comparison.csv`: written by the
  notebook's own copy of the modelling code (Random Forest `n_estimators=120`, a
  different tie-break random generator). The notebook now calls `src/pipeline.py`,
  so the current numbers are `../cli_validation_model_comparison.csv` and
  `../cli_model_comparison.csv`. Logistic Regression rows are identical; Random
  Forest and Dummy Recall@Top20% rows differ slightly.
- `eda_churn_by_plan.png`, `eda_monthly_churn_rate.png`, `eda_sessions_by_outcome.png`,
  `test_average_precision.png`, `test_recall_at_top20.png`: produced by an earlier
  notebook version; the current code does not regenerate them.

Archived on 2026-12-02.
