"""Turn the copilot's result files into one document a person can read.

Reads `<prefix>_drafts.jsonl` and `<prefix>_eval.csv` (and `copilot_review.csv`, the notes
from reading the drafts that passed, if it exists) and writes `<prefix>_drafts_readable.md`.
No model is called.
"""
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

MODE_NAMES = {"workflow": "Fixed workflow (code picks the plays, the model writes once)",
              "agent": "Agent (the model investigates with tools first, then writes)"}


def account_lines(facts: dict) -> list:
    a = facts["account"]
    return [f"**Why it is on the list:** estimated churn risk {facts['churn_risk_pct']}% "
            f"(rank {facts['risk_rank']}), profile *{facts['profile']}*; signals raising risk: "
            f"{facts['top_reasons'] or 'none'}.",
            f"**This month:** {a['plan_type']} plan, ${a['monthly_price']}/month, "
            f"{a['tenure_month']} months as a customer · {a['sessions']} sessions · feature usage "
            f"score {a['feature_usage_score']} · {a['active_seats']} active seats · "
            f"{a['support_tickets']} support tickets · {a['payment_failures']} payment failures · "
            f"NPS {a['nps_score']} · product incident: {'yes' if a['product_incident'] else 'no'}."]


def draft_lines(mode: str, detail: dict | None, record: dict, notes: list) -> list:
    lines = ["", f"### {MODE_NAMES[mode]}"]
    if detail is None:
        return lines + ["", f"**No draft:** the model's reply was unusable ({record.get('error', '')})."]
    draft = detail["draft"]
    if mode == "agent":
        calls = "; ".join(f"{c['tool']}({', '.join(f'{k}={v}' for k, v in c['arguments'].items())})"
                          for c in detail.get("tool_calls", [])) or "nothing"
        lines += ["", f"*What the agent looked up:* {calls}"]
    if detail["shown"]:
        after = " after one revision" if record.get("revisions") == 1 else ""
        lines += ["", f"**Check result: PASSED{after}**"]
    else:
        lines += ["", f"**Check result: WITHHELD** (reason: {record.get('problems_final', '')})"]
    lines += ["", f"*Play chosen:* `{draft['play_id']}`: {draft['why_this_play']}",
              "", f"**Email subject:** {draft['email_subject']}",
              "", "> " + draft["email_body"].strip().replace("\n", "\n> "),
              "", f"*Note for the manager:* {draft['internal_note']}"]
    if notes:
        lines += ["", "*Found when reading (the check missed it):* " + " · ".join(notes)]
    return lines


def write_readable(out_dir: Path, prefix: str = "copilot") -> Path:
    records = pd.read_csv(out_dir / f"{prefix}_eval.csv")
    details = defaultdict(dict)
    with open(out_dir / f"{prefix}_drafts.jsonl") as handle:
        for line in handle:
            detail = json.loads(line)
            details[detail["facts"]["user_id"]][detail["mode"]] = detail
    notes = defaultdict(list)
    review = out_dir / "copilot_review.csv"
    if prefix == "copilot" and review.is_file():
        for row in pd.read_csv(review).to_dict("records"):
            notes[row["mode"], row["user_id"]].append(f"{row['issue']}: \"{row['quote']}\" ({row['why']})")

    lines = [f"# Retention copilot: every draft ({prefix})", "",
             f"Reading copy of `{prefix}_drafts.jsonl` and `{prefix}_eval.csv`. Each account was "
             "drafted once per mode. **PASSED** means the automatic check let the draft through; "
             "**WITHHELD** means it was still blocked after one revision, so a manager would never see it."]
    for number, user_id in enumerate(dict.fromkeys(records["user_id"]), start=1):
        lines += ["", "---", "", f"## {number}. Account {user_id}"]
        modes = details[user_id]
        if modes:
            lines += [""] + account_lines(next(iter(modes.values()))["facts"])
        for record in records[records["user_id"] == user_id].to_dict("records"):
            mode = record["mode"]
            lines += draft_lines(mode, modes.get(mode), record, notes[mode, user_id])
    path = out_dir / f"{prefix}_drafts_readable.md"
    path.write_text("\n".join(lines) + "\n")
    return path
