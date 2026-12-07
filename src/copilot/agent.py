"""Agent mode: the model investigates an account with tools before it writes.

Unlike the fixed workflow, the model decides what to look up: it writes its own playbook
searches and can read the account's past months. It has at most COPILOT_AGENT_STEPS
tool-calling turns, then writes the same structured draft, which goes through the same
deterministic checks. The tools only read data, so the agent cannot change or send anything.
"""
import json

import pandas as pd

from config import COPILOT_AGENT_STEPS, COPILOT_HISTORY_MONTHS, COPILOT_PLAYS, RAW_FEATURES
from src.copilot.draft import chat, describe_account, draft_for_account, plays_text
from src.copilot.playbook import account_query, retrieve

TOOLS = [
    {"type": "function", "function": {
        "name": "search_playbook",
        "description": f"Search the retention playbook. Returns the {COPILOT_PLAYS} best-matching "
                       "plays with what to do, what may be offered and what must not be said.",
        "parameters": {"type": "object", "required": ["query"], "properties": {
            "query": {"type": "string", "description": "the account's situation in plain words"}}}}},
    {"type": "function", "function": {
        "name": "account_history",
        "description": f"The account's values for the last {COPILOT_HISTORY_MONTHS} months before "
                       "this one, to see whether a signal is new or long-standing.",
        "parameters": {"type": "object", "required": ["fields"], "properties": {
            "fields": {"type": "array", "items": {"type": "string", "enum": RAW_FEATURES}}}}}},
]

INVESTIGATE = """Before writing anything, investigate this account with your tools.
- Search the playbook at least once, in your own words, for the situation you see.
- Look at the account's history when it would change what you say, for example whether a \
drop in activity is recent.
When you have what you need, reply with a short plan (which play and why) and no tool call."""

WRITE = """Now write the draft. `play_id` must be one of the plays your searches returned. \
Past months may be mentioned in internal notes only; the email uses this month's figures."""


def past_months(panel: pd.DataFrame, facts: dict, fields: list) -> dict:
    """The same customer's earlier months only: nothing after the list month is visible."""
    fields = [f for f in fields if f in RAW_FEATURES] or RAW_FEATURES
    rows = panel[(panel["user_id"] == facts["user_id"])
                 & (panel["month"] < pd.Timestamp(facts["month"] + "-01"))]
    rows = rows.sort_values("month").tail(COPILOT_HISTORY_MONTHS)
    return {str(month)[:7]: {f: (round(float(v), 2) if isinstance(v, float) else v)
                             for f, v in zip(fields, values)}
            for month, *values in rows[["month", *fields]].itertuples(index=False)}


def run_tool(name: str, arguments: dict, facts: dict, plays: list, panel: pd.DataFrame, seen: dict) -> str:
    if name == "search_playbook":
        found = retrieve(plays, str(arguments.get("query", "")), COPILOT_PLAYS)
        seen.update({play.id: play for play in found})
        return plays_text(found)
    if name == "account_history":
        months = past_months(panel, facts, list(arguments.get("fields") or []))
        for month, values in months.items():
            facts.setdefault("history", {}).setdefault(month, {}).update(values)
        return json.dumps(months) if months else "No earlier months for this account."
    return f"Unknown tool '{name}'. Available: search_playbook, account_history."


def agent_for_account(client, facts: dict, plays: list, panel: pd.DataFrame) -> dict:
    """Investigate with tools, then draft, check and revise exactly as the workflow does."""
    messages = [{"role": "user", "content": f"{describe_account(facts)}\n\n{INVESTIGATE}"}]
    seen, calls, tokens = {}, [], {"input": 0, "output": 0}
    for _ in range(COPILOT_AGENT_STEPS):
        response = chat(client, messages, tools=TOOLS)
        tokens["input"] += response.prompt_eval_count or 0
        tokens["output"] += response.eval_count or 0
        messages.append(response.message)
        if not response.message.tool_calls:
            break
        for call in response.message.tool_calls:
            name, arguments = call.function.name, dict(call.function.arguments or {})
            calls.append({"tool": name, "arguments": arguments})
            messages.append({"role": "tool", "tool_name": name,
                             "content": run_tool(name, arguments, facts, plays, panel, seen)})
    searched = bool(seen)
    if not searched:  # guardrail: never let the agent draft without consulting the playbook
        found = retrieve(plays, account_query(facts), COPILOT_PLAYS)
        seen = {play.id: play for play in found}
        messages.append({"role": "user", "content": "You did not search the playbook. "
                         f"These plays fit the account:\n\n{plays_text(found)}"})
    messages.append({"role": "user", "content": WRITE})
    result = draft_for_account(client, facts, list(seen.values()), messages)
    return {**result, "plays_seen": list(seen), "tool_calls": calls, "agent_searched": searched,
            "tokens": {k: tokens[k] + result["tokens"][k] for k in tokens}}
