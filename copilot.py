"""Opt-in retention copilot on a local open-weight model. `python main.py` never runs this.

Setup once:  pip install -r requirements-genai.txt
             brew install ollama && ollama serve   (in another terminal)
             ollama pull qwen3:8b

  python copilot.py --full --dry-run   retrieval table and one prompt; no model call
  python copilot.py --full             fixed workflow on the evaluation accounts
  python copilot.py --full --agent     agent mode (the model investigates with tools first)
  python copilot.py --full --compare   both modes on the same accounts (the reported run)
  python copilot.py --full --readable  rewrite the saved drafts as a readable document; no model call
  add --dev                            use the separate development accounts instead
"""
import argparse
import json

import pandas as pd

import config
from src.copilot.draft import account_prompt
from src.copilot.evaluate import (choose_accounts, choose_dev_accounts, evaluate_account,
                                  prepare_account, retrieval_table, summarise, typical_account)
from src.copilot.playbook import load_plays
from src.copilot.readable import write_readable


def load_panel(full: bool) -> pd.DataFrame:
    """Raw customer-months, for the agent's history tool."""
    if full:
        return pd.read_parquet(config.RAW_DATA).assign(month=lambda d: pd.to_datetime(d["month"]))
    return pd.read_csv(config.SAMPLE_DATA, parse_dates=["month"])


def connect(parser):
    try:
        import ollama  # imported here so --dry-run and the tests need no client
        client = ollama.Client()
        names = {m.model for m in client.list().models}
    except ImportError:
        parser.error("Install the extension first: pip install -r requirements-genai.txt")
    except Exception:
        parser.error("Ollama is not running. Start it with `ollama serve` in another terminal.")
    if config.COPILOT_MODEL not in names:
        parser.error(f"Model missing. Run: ollama pull {config.COPILOT_MODEL}")
    return client


def main():
    parser = argparse.ArgumentParser(description="Retention copilot (opt-in, local model via Ollama)")
    parser.add_argument("--full", action="store_true", help="Use results/full instead of the demo")
    parser.add_argument("--agent", action="store_true", help="Agent mode instead of the fixed workflow")
    parser.add_argument("--compare", action="store_true", help="Run both modes on the same accounts")
    parser.add_argument("--dev", action="store_true", help="Development accounts, for prompt work")
    parser.add_argument("--accounts", type=int, help="Use only the first N chosen accounts")
    parser.add_argument("--dry-run", action="store_true", help="No model call")
    parser.add_argument("--readable", action="store_true",
                        help="Only rewrite the saved drafts as a readable Markdown file")
    args = parser.parse_args()
    out_dir = config.PROJECT_ROOT / "results" / ("full" if args.full else "sample")
    if not (out_dir / "priority_list.csv").is_file():
        parser.error(f"Run `python main.py{' --full' if args.full else ''}` first.")

    prefix = "copilot_dev" if args.dev else "copilot"
    if args.readable:
        if not (out_dir / f"{prefix}_drafts.jsonl").is_file():
            parser.error(f"No saved drafts in {out_dir}. Run the copilot first.")
        print(f"Saved: {write_readable(out_dir, prefix)}")
        return

    plays = load_plays(config.PLAYBOOK)
    typical = typical_account(pd.read_csv(out_dir / "health_profiles.csv"))
    priority = pd.read_csv(out_dir / "priority_list.csv").fillna({"top_reasons": ""})
    accounts = (choose_dev_accounts if args.dev else choose_accounts)(priority)
    accounts = accounts.head(args.accounts) if args.accounts else accounts
    retrieval_table(priority, typical, plays).to_csv(out_dir / "copilot_retrieval.csv", index=False)

    if args.dry_run:
        facts, retrieved = prepare_account(accounts.iloc[0].to_dict(), typical, plays)
        print(account_prompt(facts, retrieved))
        print(f"\n[dry run] {len(accounts)} accounts selected; nothing was sent.")
        return

    client = connect(parser)
    panel = load_panel(args.full)
    if args.compare:
        modes = {"workflow": None, "agent": panel}
    elif args.agent:
        modes = {"agent": panel}
    else:
        modes = {"workflow": None}
    records, details = [], []
    for row in accounts.to_dict("records"):
        for mode, history in modes.items():
            record, detail = evaluate_account(client, row, typical, plays, history)
            records.append(record)
            if detail:
                details.append({"shown": record["passed_final"], **detail})
            status = "ok" if record.get("passed_final") else "BLOCKED"
            print(f"{record['user_id']} {mode:8s} {status:7s} {record.get('seconds', '')}s", flush=True)

    records = pd.DataFrame(records)
    records.to_csv(out_dir / f"{prefix}_eval.csv", index=False)
    summary = summarise(records)
    summary.to_csv(out_dir / f"{prefix}_summary.csv", index=False)
    with open(out_dir / f"{prefix}_drafts.jsonl", "w") as handle:
        handle.writelines(json.dumps(detail, default=str) + "\n" for detail in details)
    write_readable(out_dir, prefix)
    print(summary.to_string(index=False))
    print(f"Saved: {out_dir}/{prefix}_*. Read the drafts in {prefix}_drafts_readable.md.")
    if not args.full:
        print("IMPORTANT: demo data. Do not report these numbers.")


if __name__ == "__main__":
    main()
