"""Ask the local model for one structured retention draft, and send blocked drafts back once."""
import json

from pydantic import BaseModel, ValidationError

from config import COPILOT_MODEL, COPILOT_OPTIONS, COPILOT_REVISIONS, COPILOT_THINK, RAW_FEATURES
from src.copilot.checks import check_draft

SYSTEM = """You help a customer-success manager at a B2B software company prepare outreach \
to accounts on this month's review list. For each account you receive the account's data \
for the month, the signals that raise its estimated risk of cancelling, and plays from the \
team's retention playbook.

Choose the one play that best fits the account and write a short email the manager could \
send, plus brief internal notes. The manager reads everything before it is sent, so write \
the email the way a thoughtful person would: specific to this account, plain, and short.

Everything you write is checked automatically against the account's data before anyone \
sees it, and a draft that fails is blocked. The check exists because a confident email \
built on a wrong detail damages trust with the customer. To pass it:
- Every figure you quote must be the account's own figure, exactly as given.
- List in `claims` each account fact the email or notes rely on. `field` must be one of the \
keys under "account"; `value` is that field's value as given, and nothing else. Risk \
estimates, ranks and typical-account averages are context for your notes, not claims.
- `account_summary`, `why_this_play` and `internal_note` are notes to the manager, written \
about "the account" in the third person, never to the customer.
- The email is read by the customer. It must not reveal that the account was ranked or \
scored, must not use the team's internal language about risk, scores or cancellation, and \
must not compare the customer with averages or other customers ("typical_account" is for \
the internal notes only). Describe their own activity in plain words (for example "your \
team logged in 4 times this month").
- Offer only what the chosen play allows, and promise no outcome. Do not claim abilities \
the manager does not have, such as seeing the customer's calendar. The data show \
associations, not causes: nobody knows why this account may leave or whether contact helps.
- You do not know anyone's name: use exactly [First name] and [Your name] and no other \
placeholders. The data do not name the product: call it "the product". Take the plan \
name and every figure from the data."""


class Claim(BaseModel):
    field: str      # an account field, e.g. "support_tickets"
    value: str      # its value for this month, as given
    statement: str  # what the draft says on the strength of it


class Draft(BaseModel):
    account_summary: str  # internal: what stands out about this account
    play_id: str          # one of the plays shown
    why_this_play: str    # internal: why it fits better than the others
    claims: list[Claim]
    email_subject: str
    email_body: str
    internal_note: str    # internal: what to check before sending


class DraftError(Exception):
    """The model returned nothing usable for this account."""


def tidy(value):
    """Round decimals to 2 places so the model and the checks see the same figure."""
    return round(float(value), 2) if isinstance(value, float) else value


def account_facts(row: dict, typical: dict) -> dict:
    """The facts the model sees and the checks compare against, rounded once here."""
    return {
        "user_id": row["user_id"], "month": str(row["month"])[:7],
        "account": {field: tidy(row[field]) for field in RAW_FEATURES},
        "typical_account": {field: round(float(value), 2) for field, value in typical.items()},
        "profile": row["profile"], "top_reasons": row["top_reasons"],
        "churn_risk_pct": round(100 * float(row["churn_risk"]), 1),
        "revenue_at_risk": round(float(row["revenue_at_risk"]), 2),
        "risk_rank": int(row["risk_rank"]),
    }


def describe_account(facts: dict) -> str:
    shown = {k: v for k, v in facts.items() if k != "history"}
    return (f"Account data for {facts['month']} (fields other than \"account\" are internal):\n"
            f"{json.dumps(shown, indent=2)}\n\n"
            "`top_reasons` lists the inputs that raise the risk estimate most, with their "
            "size; `typical_account` is the average over all accounts.")


def plays_text(plays: list) -> str:
    return "\n\n".join(f"## {play.text}" for play in plays)


def account_prompt(facts: dict, plays: list) -> str:
    return f"{describe_account(facts)}\n\nRetrieved plays:\n\n{plays_text(plays)}"


def chat(client, messages: list, **kwargs):
    """One call to the local model with the shared settings."""
    return client.chat(model=COPILOT_MODEL, messages=[{"role": "system", "content": SYSTEM}, *messages],
                       think=COPILOT_THINK, options=COPILOT_OPTIONS, **kwargs)


def request_draft(client, messages: list):
    """One structured call. Returns the parsed draft and the reply to keep in the conversation."""
    response = chat(client, messages, format=Draft.model_json_schema())
    try:
        draft = Draft.model_validate_json(response.message.content)
    except ValidationError as error:
        raise DraftError(f"output did not match the draft format: {error.errors()[0]['msg']}")
    reply = {"role": "assistant", "content": response.message.content}
    return draft, reply, (response.prompt_eval_count or 0, response.eval_count or 0)


def draft_for_account(client, facts: dict, plays: list, messages: list | None = None) -> dict:
    """Draft, check, and give the model COPILOT_REVISIONS chances to fix what was blocked.

    `messages` continues an earlier conversation (the agent's investigation); otherwise the
    fixed workflow's prompt is used. Returns the last draft with the problems found at each
    attempt; the draft may be shown only if the last list is empty.
    """
    messages = list(messages) if messages else [{"role": "user", "content": account_prompt(facts, plays)}]
    attempts, tokens = [], {"input": 0, "output": 0}
    for _ in range(1 + COPILOT_REVISIONS):
        draft, reply, (used_in, used_out) = request_draft(client, messages)
        tokens["input"] += used_in
        tokens["output"] += used_out
        draft = draft.model_dump()
        attempts.append(check_draft(draft, facts, plays))
        if not attempts[-1]:
            break
        blocked = "\n".join(f"- {problem}" for problem in attempts[-1])
        messages += [reply, {"role": "user", "content": "The automatic check blocked this draft:\n"
                             f"{blocked}\nPlease send a corrected draft."}]
    return {"draft": draft, "attempts": attempts, "tokens": tokens}
