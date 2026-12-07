"""Deterministic checks that block a draft when the account's data do not support it.

Plain Python on purpose: the check must not depend on the model it is checking. It
catches wrong or invented numbers, plays that were not retrieved, offers the play does
not allow, promises, and internal language in a customer email. It cannot judge tone or
catch a false statement that contains no number, so a person still reads every draft.
Promises are checked in the customer email only: an internal note saying "no promises
made" is not a promise.
"""
import re

CUSTOMER_TEXT = ["email_subject", "email_body"]
INTERNAL_TEXT = ["account_summary", "why_this_play", "internal_note"]
NUMBER = re.compile(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?")
INTERNAL_TERMS = re.compile(r"\b(churn\w*|risk\w*|scor\w+|predict\w*|model\w*|flagged|algorithm\w*"
                            r"|average|typical|benchmark\w*|other (?:customers|accounts|teams)|than most"
                            r"|most (?:of our )?(?:customers|accounts|teams|users))\b", re.I)
PLACEHOLDER = re.compile(r"\[([^\]]+)\]")
ALLOWED_PLACEHOLDERS = {"First name", "Your name"}
PROMISES = re.compile(r"\b(guarantee\w*|promise\w*|will (?:prevent|fix|never)|won't happen again)\b", re.I)
OFFERS = re.compile(r"\b(discount\w*|credit\w*|refund\w*|for free|free of charge|waive\w*|compensat\w+)\b|% off", re.I)


def numbers_in(text: str) -> list:
    return [float(match.replace(",", "")) for match in NUMBER.findall(text)]


def rounded_forms(values) -> set:
    """A fact may be quoted as 13.89, 13.9 or 14."""
    return {round(float(v), digits) for v in values for digits in (0, 1, 2)}


def customer_numbers(facts: dict) -> set:
    """Numbers a customer email may quote: the account's own figures and the month."""
    values = [v for v in facts["account"].values() if isinstance(v, (int, float))]
    year, month = facts["month"].split("-")
    return rounded_forms([*values, year, month])


def internal_numbers(facts: dict) -> set:
    """Internal notes may also quote the risk estimate, the typical account, and any past
    month the agent looked up (customer emails stay limited to this month's figures)."""
    history = [v for month in facts.get("history", {}).values() for v in month.values()
               if isinstance(v, (int, float))]
    history += [part for month in facts.get("history", {}) for part in month.split("-")]
    extra = [facts["churn_risk_pct"], facts["revenue_at_risk"], facts["risk_rank"],
             *facts["typical_account"].values(), *numbers_in(facts["top_reasons"]), *history]
    return customer_numbers(facts) | rounded_forms(extra)


def claim_supported(claim: dict, facts: dict) -> bool:
    """A claim cites one account field and its value; both must match the data."""
    if claim["field"] not in facts["account"]:
        return False
    actual = facts["account"][claim["field"]]
    if isinstance(actual, str):
        return claim["value"].strip().lower() == actual.lower()
    quoted = numbers_in(claim["value"])
    return len(quoted) == 1 and quoted[0] in rounded_forms([actual])


def check_draft(draft: dict, facts: dict, plays: list) -> list:
    """Return every reason to block the draft; an empty list means it may be shown."""
    problems = []
    play = next((p for p in plays if p.id == draft["play_id"]), None)
    if play is None:
        problems.append(f"play '{draft['play_id']}' was not retrieved for this account")
    play_text = play.text if play else ""

    if not draft["claims"]:
        problems.append("no claims: the draft cites nothing from the account's data")
    for claim in draft["claims"]:
        if not claim_supported(claim, facts):
            problems.append(f"claim not supported by the data: {claim['field']} = {claim['value']}")

    offer_line = re.search(r"^Offer allowed: (.+)$", play_text, flags=re.MULTILINE)
    allowed_offer = offer_line.group(1).lower() if offer_line else ""
    allowed_in_play = set(numbers_in(play_text))
    for fields, allowed in ((CUSTOMER_TEXT, customer_numbers(facts)),
                            (INTERNAL_TEXT, internal_numbers(facts))):
        for field in fields:
            for number in numbers_in(draft[field]):
                if number not in allowed | allowed_in_play:
                    problems.append(f"{field} quotes {number:g}, which is not in the account's data")

    customer_text = " ".join(draft[field] for field in CUSTOMER_TEXT)
    for term in sorted({m.group(0).lower() for m in INTERNAL_TERMS.finditer(customer_text)}):
        problems.append(f"customer email uses internal language: '{term}'")
    for term in sorted({m.group(0).lower() for m in PROMISES.finditer(customer_text)}):
        problems.append(f"promises an outcome the data cannot support: '{term}'")
    for name in sorted(set(PLACEHOLDER.findall(customer_text)) - ALLOWED_PLACEHOLDERS):
        problems.append(f"customer email has an unfilled placeholder: '[{name}]'")
    for term in sorted({m.group(0).lower() for m in OFFERS.finditer(customer_text)}):
        if term not in allowed_offer:
            problems.append(f"offer not allowed by the chosen play: '{term}'")
    return problems


def planted_faults(draft: dict) -> dict:
    """Copies of a draft, each with one fault added, to measure what the checks catch."""
    def changed(**updates):
        return {**draft, **updates}
    first, *rest = draft["claims"]
    return {
        "wrong claim value": changed(claims=[{**first, "value": "987654"}, *rest]),
        "invented number in email": changed(email_body=draft["email_body"] + " You opened 4321 tickets."),
        "play not retrieved": changed(play_id="win-back-discount"),
        "promise": changed(email_body=draft["email_body"] + " We guarantee this will not recur."),
        "unapproved offer": changed(email_body=draft["email_body"] + " We can offer a refund."),
        "internal language": changed(email_body=draft["email_body"] + " Our model flagged your account."),
    }
