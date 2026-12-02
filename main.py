"""EAS 510 CLI. Default: offline bundled demo. --full: downloaded Hugging Face data."""
import argparse
import json

import pandas as pd

import config
from src.pipeline import prepare
from src.protocol import run_protocol


def load_raw(full: bool, parser: argparse.ArgumentParser) -> pd.DataFrame:
    if full:
        if not config.RAW_DATA.is_file():
            parser.error("Full data missing. First run: python data/download.py")
        return pd.read_parquet(config.RAW_DATA)
    if not config.SAMPLE_DATA.is_file():
        parser.error("Bundled sample missing. See data/sample/README.md")
    return pd.read_csv(config.SAMPLE_DATA, parse_dates=["month"])


def main():
    parser = argparse.ArgumentParser(description="SaaS next-month churn experiment")
    parser.add_argument("--full", action="store_true", help="Run on downloaded Hugging Face data")
    args = parser.parse_args()
    mode = "full" if args.full else "sample"
    source = config.RAW_DATA if args.full else config.SAMPLE_DATA

    raw = load_raw(args.full, parser)
    eligible = prepare(raw)
    tables = run_protocol(eligible)

    out_dir = config.PROJECT_ROOT / "results" / mode
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out_dir / f"{name}.csv", index=False)
    run_config = {
        "mode": mode, "source": str(source.relative_to(config.PROJECT_ROOT)),
        "raw_rows": len(raw), "eligible_rows": len(eligible),
        **{k: getattr(config, k) for k in ("SEED", "FEATURE_GROUPS", "GAP_MONTHS", "BACKTEST_WINDOWS",
                                           "HOLDOUT_WINDOW", "TOP_FRACTIONS", "N_BOOTSTRAP")},
    }
    (out_dir / "run_config.json").write_text(json.dumps(run_config, indent=2) + "\n")

    ci = tables["intervals"]
    ci = ci[ci["metric"] == "recall_at_top10"]
    print(f"MODE: {mode} | {len(eligible):,} eligible customer-months")
    print("Recall@Top10% with 95% customer-clustered bootstrap intervals:")
    print(ci[["period", "comparison", "estimate", "ci_low", "ci_high"]].round(3).to_string(index=False))
    print(f"Saved: {out_dir}")
    if not args.full:
        print("IMPORTANT: independent demo only. Do not use these numbers as source-data results.")


if __name__ == "__main__":
    main()
