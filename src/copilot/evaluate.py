"""Run the copilot on a spread of accounts and measure what the checks let through."""
import time
from collections import Counter

import pandas as pd

from config import SEED, COPILOT_PLAYS, COPILOT_EVAL_ACCOUNTS, COPILOT_DEV_ACCOUNTS
from src.copilot.agent import agent_for_account
from src.copilot.checks import check_draft, claim_supported, planted_faults
from src.copilot.draft import DraftError, account_facts, draft_for_account
from src.copilot.playbook import account_query, retrieve
from src.decisions import PROFILE_SIGNALS


def typical_account(profiles: pd.DataFrame) -> dict:
    """Average signals over all accounts in the period the priority list comes from."""
    reference = profiles[profiles["profile"].str.startswith("all accounts")].iloc[-1]
    return {signal: reference[f"mean_{signal}"] for signal in PROFILE_SIGNALS}


def choose_accounts(priority: pd.DataFrame, n: int = COPILOT_EVAL_ACCOUNTS) -> pd.DataFrame:
    """An equal number per health profile where possible, so rare profiles are tested too."""
    per_profile = -(-n // priority["profile"].nunique())
    chosen = priority.sample(frac=1, random_state=SEED).groupby("profile").head(per_profile)
    return chosen.sort_values("risk_rank").head(n)


def choose_dev_accounts(priority: pd.DataFrame, n: int = COPILOT_DEV_ACCOUNTS) -> pd.DataFrame:
    """Accounts for trying prompt changes, never in the evaluation set, so prompts are not
    tuned on the accounts they are judged on."""
    rest = priority[~priority["user_id"].isin(choose_accounts(priority)["user_id"])]
    return choose_accounts(rest, n)


def prepare_account(row: dict, typical: dict, plays: list):
    facts = account_facts(row, typical)
    return facts, retrieve(plays, account_query(facts), COPILOT_PLAYS)


def retrieval_table(priority: pd.DataFrame, typical: dict, plays: list) -> pd.DataFrame:
    """For every listed account: was a play written for its profile retrieved? No API needed.

    "Mixed" accounts get the plays for their separate signals, which is intended, so few
    of them count as a hit under this strict definition.
    """
    def hit(row):
        facts, retrieved = prepare_account(row, typical, plays)
        return any(facts["profile"] in play.profiles for play in retrieved)
    hits = priority.assign(hit=[hit(row) for row in priority.to_dict("records")])
    return hits.groupby("profile").agg(accounts=("hit", "size"), play_for_profile_retrieved=("hit", "sum")).reset_index()


def outcome(draft: dict, attempts: list, facts: dict, shown: list) -> dict:
    """What happened to one draft: play choice, claims and checks."""
    chosen = next((p for p in shown if p.id == draft["play_id"]), None)
    return {
        "plays_shown": "; ".join(p.id for p in shown),
        "retrieval_hit": any(facts["profile"] in p.profiles for p in shown),
        "structured_output": True, "play_id": draft["play_id"],
        "play_fits_profile": bool(chosen and facts["profile"] in chosen.profiles),
        "claims": len(draft["claims"]),
        "claims_supported": sum(claim_supported(c, facts) for c in draft["claims"]),
        "passed_first_time": not attempts[0], "passed_final": not attempts[-1],
        "revisions": len(attempts) - 1,
        "problems_first": " | ".join(attempts[0]), "problems_final": " | ".join(attempts[-1]),
    }


def faults_caught(draft: dict, facts: dict, shown: list) -> dict:
    """Plant each kind of fault in a clean draft and count how many the checks block."""
    faults = planted_faults(draft)
    caught = [name for name, faulty in faults.items() if check_draft(faulty, facts, shown)]
    return {"faults_planted": len(faults), "faults_caught": len(caught),
            "faults_missed": "; ".join(sorted(set(faults) - set(caught)))}


def evaluate_account(client, row: dict, typical: dict, plays: list, panel=None) -> tuple:
    """One account: draft (fixed workflow, or agent when `panel` is given), checks, and
    whether planted faults are caught."""
    facts, retrieved = prepare_account(row, typical, plays)
    record = {"user_id": facts["user_id"], "profile": facts["profile"],
              "mode": "workflow" if panel is None else "agent"}
    started = time.time()
    try:
        if panel is None:
            result, shown = draft_for_account(client, facts, retrieved), retrieved
        else:
            result = agent_for_account(client, facts, plays, panel)
            shown = [p for p in plays if p.id in result["plays_seen"]]
            tools = Counter(call["tool"] for call in result["tool_calls"])
            record.update({"agent_searched": result["agent_searched"],
                           "playbook_searches": tools["search_playbook"],
                           "history_lookups": tools["account_history"]})
    except DraftError as error:
        return {**record, "structured_output": False, "error": str(error)}, None
    record.update(outcome(result["draft"], result["attempts"], facts, shown))
    record.update({"input_tokens": result["tokens"]["input"], "output_tokens": result["tokens"]["output"],
                   "seconds": round(time.time() - started, 1)})
    if record["passed_final"] and result["draft"]["claims"]:  # faults are planted only in clean drafts
        record.update(faults_caught(result["draft"], facts, shown))
    return record, {"mode": record["mode"], "facts": facts, **result}


def summarise(records: pd.DataFrame) -> pd.DataFrame:
    """Headline counts per mode. Shares are left to the reader: the sample is small."""
    def counts(group: pd.DataFrame) -> dict:
        drafted = group[group["structured_output"]]

        def total(column):
            return int(drafted.get(column, pd.Series(dtype=float)).sum())
        return {
            "accounts attempted": len(group),
            "structured output returned": len(drafted),
            "a play for the account's profile was shown": int(group["retrieval_hit"].fillna(False).sum()),
            "chosen play fits the profile": total("play_fits_profile"),
            "claims made": total("claims"),
            "claims supported by the data": total("claims_supported"),
            "drafts passing every check first time": total("passed_first_time"),
            "drafts passing after one revision": total("passed_final"),
            "drafts blocked": int((~drafted["passed_final"].astype(bool)).sum()),
            "planted faults": total("faults_planted"),
            "planted faults caught": total("faults_caught"),
            "agent playbook searches": total("playbook_searches"),
            "agent history lookups": total("history_lookups"),
            "input tokens": total("input_tokens"),
            "output tokens": total("output_tokens"),
            "minutes": round(drafted["seconds"].sum() / 60, 1),
        }
    table = pd.DataFrame({mode: counts(group) for mode, group in records.groupby("mode", sort=False)})
    return table.rename_axis("measure").reset_index()
