"""EAS 510 CLI. Default: offline bundled demo. --full: downloaded Hugging Face data."""
import argparse
import json

import pandas as pd

from config import PROJECT_ROOT, RAW_DATA, SAMPLE_FILES, SEED, FEATURE_GROUPS, TOP_FRACTION
from src.pipeline import prepare, split_periods, run_comparison

SPLIT_NAMES = ("train", "validation", "test")


def load_data(full: bool, parser: argparse.ArgumentParser):
    """Return (raw_rows, eligible_rows, (train, validation, test), source)."""
    if full:
        if not RAW_DATA.is_file():
            parser.error("Full data missing. First run: python data/download.py")
        raw = pd.read_parquet(RAW_DATA)
        eligible = prepare(raw)
        return len(raw), len(eligible), split_periods(eligible), str(RAW_DATA.relative_to(PROJECT_ROOT))
    missing = [str(p) for p in SAMPLE_FILES.values() if not p.is_file()]
    if missing:
        parser.error(f"Bundled sample missing: {missing}. See data/sample/README.md")
    splits = tuple(pd.read_csv(SAMPLE_FILES[n], parse_dates=["month"]) for n in SPLIT_NAMES)
    rows = sum(len(df) for df in splits)  # sample is stored already filtered and split
    return rows, rows, splits, "data/sample/{train,validation,test}.csv (independent synthetic demo)"


def main():
    parser = argparse.ArgumentParser(description="SaaS next-month churn experiment")
    parser.add_argument("--full", action="store_true", help="Run on downloaded Hugging Face data")
    args = parser.parse_args()
    mode = "full" if args.full else "sample"

    raw_rows, eligible_rows, splits, source = load_data(args.full, parser)
    val_table, test_table = run_comparison(*splits)

    out_dir = PROJECT_ROOT / "results" / mode
    out_dir.mkdir(parents=True, exist_ok=True)
    val_table.to_csv(out_dir / "cli_validation_model_comparison.csv", index=False)
    test_table.to_csv(out_dir / "cli_model_comparison.csv", index=False)
    named = dict(zip(SPLIT_NAMES, splits))
    config = {
        "mode": mode, "source": source, "seed": SEED,
        "top_fraction": TOP_FRACTION, "feature_groups": FEATURE_GROUPS,
        "raw_rows": raw_rows, "eligible_rows": eligible_rows,
        "split_rows": {n: len(df) for n, df in named.items()},
        "split_months": {n: [str(df.month.min().date()), str(df.month.max().date())]
                         for n, df in named.items()},
    }
    (out_dir / "cli_run_config.json").write_text(json.dumps(config, indent=2) + "\n")

    print(f"MODE: {mode} | {eligible_rows:,} eligible rows")
    print("Model selection: validation AP; later period is evaluated separately.")
    print(test_table[["features", "model", "average_precision", "recall_at_top20",
                      "precision_at_top20"]].round(4).to_string(index=False))
    print(f"Saved: {out_dir}")
    if not args.full:
        print("IMPORTANT: independent demo only. Do not use these numbers as source-data results.")


if __name__ == "__main__":
    main()
