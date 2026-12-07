"""Retention copilot, tested offline: retrieval, the blocking checks, and the revision loop."""
import copy
import json
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip("pydantic")  # only needed for the opt-in extension

import config  # noqa: E402
from src.copilot.agent import agent_for_account, past_months  # noqa: E402
from src.copilot.checks import check_draft, planted_faults  # noqa: E402
from src.copilot.draft import Draft, DraftError, draft_for_account  # noqa: E402
from src.copilot.playbook import account_query, load_plays, retrieve  # noqa: E402

PLAYS = load_plays(config.PLAYBOOK)
FACTS = {
    "user_id": "U1", "month": "2025-11",
    "account": {"tenure_month": 13, "plan_type": "Pro", "monthly_price": 147.89, "payment_failures": 2,
                "sessions": 4, "feature_usage_score": 13.89, "active_seats": 1, "support_tickets": 11,
                "nps_score": 3, "product_incident": 0},
    "typical_account": {"sessions": 29.35, "support_tickets": 1.13},
    "profile": "payment trouble", "top_reasons": "payment_failures (+1.40); sessions (+0.81)",
    "churn_risk_pct": 32.2, "revenue_at_risk": 47.61, "risk_rank": 1,
}
CLEAN = {
    "account_summary": "Pro account, 2 failed payments this month, estimated risk 32.2%.",
    "play_id": "payment-recovery", "why_this_play": "Payment failures are the largest signal (+1.40).",
    "claims": [{"field": "payment_failures", "value": "2", "statement": "Two payments failed."}],
    "email_subject": "A payment did not go through",
    "email_body": "Hi [First name], 2 payments on your Pro plan did not go through in November. "
                  "Feel free to reply and our billing team will help. [Your name]",
    "internal_note": "Confirm the failures with billing before sending.",
}


def test_playbook_loads_every_play_with_an_allowed_offer():
    assert len(PLAYS) == 9 and len({play.id for play in PLAYS}) == 9
    assert all("Offer allowed:" in play.text and play.profiles for play in PLAYS)


def test_retrieval_puts_the_matching_play_first():
    retrieved = retrieve(PLAYS, account_query(FACTS), config.COPILOT_PLAYS)
    assert retrieved[0].id == "payment-recovery" and len(retrieved) == config.COPILOT_PLAYS


def test_clean_draft_passes_and_every_planted_fault_is_blocked():
    assert check_draft(CLEAN, FACTS, PLAYS) == []
    for name, faulty in planted_faults(CLEAN).items():
        assert check_draft(faulty, FACTS, PLAYS), f"not caught: {name}"


def test_internal_figures_may_not_reach_the_customer():
    leaked = {**CLEAN, "email_body": CLEAN["email_body"] + " You are number 1 of 32.2."}
    assert any("32.2" in problem for problem in check_draft(leaked, FACTS, PLAYS))


def test_an_offer_the_play_forbids_is_not_allowed_just_because_the_play_mentions_it():
    # payment-recovery says "Do not ... offer a discount": the word appears in the play text.
    discount = {**CLEAN, "email_body": CLEAN["email_body"] + " We can apply a discount."}
    assert any("discount" in problem for problem in check_draft(discount, FACTS, PLAYS))


class FakeClient:
    """Stands in for the Ollama client: replays prepared replies and records the requests.

    A reply is a draft dict (returned as JSON), None (unusable output), or a list of
    (tool name, arguments) pairs (a tool-calling turn); "" is a turn with no tool call.
    """
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def chat(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        reply = self.replies.pop(0)
        calls = None
        if isinstance(reply, list):
            calls = [SimpleNamespace(function=SimpleNamespace(name=n, arguments=a)) for n, a in reply]
            content = ""
        else:
            content = "not json" if reply is None else (reply if isinstance(reply, str) else json.dumps(reply))
        message = SimpleNamespace(role="assistant", content=content, tool_calls=calls)
        return SimpleNamespace(message=message, prompt_eval_count=100, eval_count=50)


def test_blocked_draft_is_sent_back_once_with_the_reasons():
    wrong = {**CLEAN, "claims": [{"field": "payment_failures", "value": "5", "statement": "Five failed."}]}
    client = FakeClient(wrong, CLEAN)
    result = draft_for_account(client, FACTS, PLAYS[:config.COPILOT_PLAYS + 1])
    assert [bool(problems) for problems in result["attempts"]] == [True, False]
    feedback = client.requests[1]["messages"][-1]["content"]
    assert "payment_failures = 5" in feedback
    assert client.requests[1]["messages"][2] == {"role": "assistant", "content": json.dumps(wrong)}
    assert client.requests[0]["model"] == config.COPILOT_MODEL
    assert client.requests[0]["format"] == Draft.model_json_schema()
    assert result["tokens"] == {"input": 200, "output": 100}


def test_draft_still_blocked_after_the_allowed_revisions_is_not_passed():
    wrong = {**CLEAN, "play_id": "win-back-discount"}
    result = draft_for_account(FakeClient(wrong, wrong, wrong), FACTS, PLAYS)
    assert len(result["attempts"]) == 1 + config.COPILOT_REVISIONS and result["attempts"][-1]


def test_unusable_output_raises_instead_of_inventing_a_draft():
    with pytest.raises(DraftError):
        draft_for_account(FakeClient(None), FACTS, PLAYS)


PANEL = pd.DataFrame({
    "user_id": ["U1"] * 3 + ["U2"], "month": pd.to_datetime(["2025-09-01", "2025-10-01", "2025-11-01", "2025-10-01"]),
    "sessions": [30, 12, 4, 99], "payment_failures": [0, 1, 2, 0]})


def test_history_tool_shows_only_earlier_months_of_the_same_customer():
    months = past_months(PANEL, FACTS, ["sessions"])
    assert months == {"2025-09": {"sessions": 30}, "2025-10": {"sessions": 12}}


def test_agent_uses_its_own_search_then_drafts_and_may_quote_history_internally():
    noted = {**CLEAN, "internal_note": "Sessions fell from 30 in September."}
    client = FakeClient([("search_playbook", {"query": "failed card payments"}),
                         ("account_history", {"fields": ["sessions"]})], "", noted)
    facts = copy.deepcopy(FACTS)
    result = agent_for_account(client, facts, PLAYS, PANEL)
    assert result["agent_searched"] and "payment-recovery" in result["plays_seen"]
    assert [c["tool"] for c in result["tool_calls"]] == ["search_playbook", "account_history"]
    assert result["attempts"] == [[]]  # 30 is a looked-up past value, so the note passes
    assert "tools" in client.requests[0] and "format" in client.requests[2]


def test_agent_that_never_searches_still_gets_plays_from_the_guardrail():
    client = FakeClient("", CLEAN)
    result = agent_for_account(client, copy.deepcopy(FACTS), PLAYS, PANEL)
    assert not result["agent_searched"] and "payment-recovery" in result["plays_seen"]
    assert result["attempts"] == [[]]


def test_negated_promise_in_an_internal_note_is_not_blocked_but_one_in_the_email_is():
    noted = {**CLEAN, "internal_note": "No promises made about fixes."}
    assert check_draft(noted, FACTS, PLAYS) == []
    promised = {**CLEAN, "email_body": CLEAN["email_body"] + " I promise this is sorted."}
    assert any("promise" in problem for problem in check_draft(promised, FACTS, PLAYS))


def test_unfilled_placeholders_and_comparisons_with_others_are_blocked():
    bad = {**CLEAN, "email_body": CLEAN["email_body"] + " Your [Plan Type] use is below average."}
    problems = check_draft(bad, FACTS, PLAYS)
    assert any("[Plan Type]" in p for p in problems) and any("average" in p for p in problems)


def test_looked_up_month_labels_may_appear_in_internal_notes():
    facts = {**FACTS, "history": {"2025-09": {"payment_failures": 1}}}
    noted = {**CLEAN, "internal_note": "A payment also failed in 2025-09."}
    assert check_draft(noted, facts, PLAYS) == []


def test_comparison_with_most_customers_is_blocked():
    bad = {**CLEAN, "email_body": CLEAN["email_body"] + " You raised more tickets than most accounts."}
    assert any("than most" in p for p in check_draft(bad, FACTS, PLAYS))


def test_readable_document_shows_each_draft_and_its_check_result(tmp_path):
    from src.copilot.readable import write_readable
    detail = {"shown": True, "mode": "workflow", "facts": FACTS, "draft": CLEAN, "attempts": [[]]}
    (tmp_path / "copilot_drafts.jsonl").write_text(json.dumps(detail) + "\n")
    pd.DataFrame([{"user_id": "U1", "mode": "workflow", "revisions": 0},
                  {"user_id": "U1", "mode": "agent", "error": "unusable"}]).to_csv(tmp_path / "copilot_eval.csv", index=False)
    text = write_readable(tmp_path).read_text()
    assert "## 1. Account U1" in text and "PASSED" in text and "> Hi [First name]" in text
    assert "No draft" in text  # a failed mode is shown, not silently dropped
