import json
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import ResultMessage

from crew_v2.reviewer.record import Outcome, RunRecord, classify_error
from crew_v2.reviewer.review import ModelRun, checkout_roots, settle

GOOD: dict[str, Any] = {
    "summary": "ok",
    "done_when": {"met": "yes", "reason": "done"},
    "findings": [],
}


def result(**fields: Any) -> ResultMessage:
    base: dict[str, Any] = {
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 2,
        "session_id": "s",
        "total_cost_usd": 0.01,
        "model_usage": {},
        "structured_output": GOOD,
    }
    return ResultMessage(**{**base, **fields})


def settled(run: ModelRun, budget_hit: bool = False) -> RunRecord:
    record = RunRecord()
    settle(record, run, budget_hit)
    return record


@pytest.mark.parametrize(
    ("served", "called"),
    [
        (set[str](), False),
        ({"<synthetic>"}, False),  # the trial's refused run: the CLI's stand-in reply
        ({"<synthetic>", "claude-sonnet-5-5"}, True),  # a model answered first
    ],
)
def test_a_refused_run_is_free_only_if_no_real_model_answered(
    served: set[str], called: bool
) -> None:
    record = RunRecord(model_called=True)
    refused = result(is_error=True, api_error_status=529, result="Overloaded", total_cost_usd=0.0)
    settle(record, ModelRun(result=refused, served=served), False)
    assert record.outcome is Outcome.CANNOT_RUN
    assert record.model_called is called


def test_pass_and_fail() -> None:
    assert settled(ModelRun(result=result())).outcome is Outcome.PASS
    finding = {
        "path": "a.py",
        "line": 1,
        "severity": "must_fix",
        "title": "t",
        "body": "b",
        "rule": None,
    }
    failing = settled(ModelRun(result=result(structured_output={**GOOD, "findings": [finding]})))
    assert failing.outcome is Outcome.FAIL
    assert failing.findings[0]["severity"] == "must_fix"
    assert failing.conclusion == "failure"


@pytest.mark.parametrize(("sdk_cost", "called"), [(0.0, False), (0.01, True), (None, True)])
def test_a_run_refused_before_any_token_did_not_call_the_model(
    sdk_cost: float | None, called: bool
) -> None:
    record = RunRecord(model_called=True)
    refused = result(is_error=True, api_error_status=401, result="bad key", total_cost_usd=sdk_cost)
    settle(record, ModelRun(result=refused), False)
    assert record.outcome is Outcome.CANNOT_RUN
    assert record.cost_usd == 0 and not record.tokens
    assert record.model_called is called  # an SDK charge the token counts miss still counts


@pytest.mark.parametrize(
    ("fields", "outcome", "reason"),
    [
        ({"subtype": "error_max_turns", "is_error": True}, Outcome.INCOMPLETE, "max_turns"),
        ({"subtype": "error_max_budget_usd", "is_error": True}, Outcome.INCOMPLETE, "max_budget"),
        (
            {"subtype": "error_max_structured_output_retries", "is_error": True},
            Outcome.INCOMPLETE,
            "no_structured_output",
        ),
        ({"structured_output": None}, Outcome.INCOMPLETE, "no_structured_output"),
        ({"structured_output": {"summary": "x"}}, Outcome.INCOMPLETE, "no_structured_output"),
        (
            {"is_error": True, "api_error_status": 400, "result": "Your credit balance is too low"},
            Outcome.CANNOT_RUN,
            "credit_low",
        ),
        (
            {"is_error": True, "api_error_status": 500, "result": "API Error: 500"},
            Outcome.CANNOT_RUN,
            "api_error",
        ),
        ({"subtype": "error_during_execution", "is_error": True}, Outcome.CRASHED, None),
    ],
)
def test_no_verdict_without_valid_output(
    fields: dict[str, Any], outcome: Outcome, reason: str | None
) -> None:
    record = settled(ModelRun(result=result(**fields)))
    assert record.outcome is outcome
    if reason:
        assert record.reason == reason
    assert record.conclusion == "failure"


def test_budget_hit_wins_over_a_result() -> None:
    record = settled(ModelRun(result=result()), budget_hit=True)
    assert (record.outcome, record.reason) == (Outcome.INCOMPLETE, "read_budget")


def test_no_result_is_a_crash_with_unknown_cost() -> None:
    record = settled(ModelRun(error="ProcessError: boom"))
    assert record.outcome is Outcome.CRASHED
    assert record.cost_usd is None
    assert record.cost_notes


def test_cost_is_recomputed_next_to_the_sdk_figure() -> None:
    usage = {
        "claude-sonnet-5-5": {
            "inputTokens": 600,
            "outputTokens": 60,
            "cacheReadInputTokens": 0,
            "cacheCreationInputTokens": 0,
            "provider": "firstParty",
            "costBasis": "list",
        }
    }
    record = settled(ModelRun(result=result(model_usage=usage, total_cost_usd=0.0018)))
    assert record.cost_usd == pytest.approx(0.0018)
    assert record.cost_sdk_usd == pytest.approx(0.0018)
    assert record.priced_at_list


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Your credit balance is too low to access the Anthropic API.", "credit_low"),
        ("You have reached your specified workspace API usage limits.", "workspace_limit"),
        ('{"type": "enforced_spend_limit_reached"}', "spend_limit"),
        ("Overloaded", "api_error"),
    ],
)
def test_budget_errors(text: str, kind: str) -> None:
    assert classify_error(text) == kind


def test_scrub_rewrites_text_and_keeps_the_outcome() -> None:
    record = RunRecord(
        outcome=Outcome.FAIL,
        error="read /t/x/checkout/a.py failed",
        findings=[{"path": "/t/x/checkout/a.py", "line": 1, "rule": None}],
        tool_calls=[{"tool": "Grep", "target": "/t/x/checkout", "allowed": True}],
        cost_notes=["config in /t/x/claude-config"],
    )
    record.scrub(checkout_roots(Path("/t/x"), Path("/t/x/checkout")))
    assert record.outcome is Outcome.FAIL
    assert record.error == "read a.py failed"
    assert record.findings[0] == {"path": "a.py", "line": 1, "rule": None}
    assert record.tool_calls[0]["target"] == "."
    assert record.cost_notes == ["config in <tmp>/claude-config"]


def test_redact_removes_the_secret_and_a_cut_off_start_of_it() -> None:
    key = "sk-test-0123456789abcdef"
    record = RunRecord(error=("x" * 480 + key)[:500], cost_notes=[f"a {key} b"])
    record.redact(key)
    assert record.error.endswith("[redacted]") and "sk-test-0123" not in record.error
    assert record.cost_notes == ["a [redacted] b"]
    record.redact("short")  # too short to be a secret: left alone
    shared = RunRecord(summary="keys start with sk-ant-api03-")
    shared.redact("sk-ant-api03-" + "z" * 40)
    assert shared.summary == "keys start with sk-ant-api03-"  # the public start is not a leak
    marked = RunRecord(summary="see " + key[:20] + "…")
    marked.redact(key)
    assert marked.summary == "see [redacted]"
    assert record.outcome is Outcome.CRASHED


def test_long_lists_are_trimmed_to_what_the_posting_job_accepts() -> None:
    call = {"tool": "Read", "target": "a", "allowed": True, "reason": "", "duration_ms": 1}
    record = RunRecord(skipped_paths=[f"p{i}" for i in range(600)], tool_calls=[call] * 501)
    record.trim_lists(500)
    assert len(record.skipped_paths) == 500 and record.skipped_paths[-1] == "101 more left out"
    assert len(record.tool_calls) == 500 and record.tool_calls[-1]["target"] == "2 more tool calls"
    assert set(record.tool_calls[-1]) == set(call)


def test_checkout_roots_longest_first() -> None:
    roots = checkout_roots(Path("/t/x"), Path("/t/x/checkout"))
    prefixes = [prefix for prefix, _ in roots]
    assert prefixes == sorted(prefixes, key=len, reverse=True)
    assert ("/t/x/checkout/", "") in roots and ("/t/x", "<tmp>") in roots


def test_record_is_json() -> None:
    data = json.loads(RunRecord(outcome=Outcome.PASS).to_json())
    assert data["outcome"] == "pass"
    assert data["record_version"] == 2
