from __future__ import annotations

import asyncio
from typing import Any

import pytest

from crew_v2.evals.cases import Bug, Case
from crew_v2.evals.judge import (
    LineJudge,
    ModelJudge,
    flag_for_hand_check,
    line_hints,
    parse_verdict,
    settle_match,
    start,
)
from crew_v2.reviewer.guard import OUTPUT_TOOL
from fake_api import FakeAPI

BUG = Bug("ledger/a.py", 10, 11, "off by one")
SEEDED = Case("s1", "seeded", "boundary", "Done when: x.", "patch", BUG)
NO_MATCH: list[int] = []
CLEAN = Case("c1", "clean", "feature", "Done when: x.", "patch", None)


def finding(path: str = "ledger/a.py", line: int | None = 10, severity: str = "must_fix"):
    return {"path": path, "line": line, "severity": severity, "title": "t", "body": "b"}


def record(*findings: dict[str, Any], outcome: str = "fail") -> dict[str, Any]:
    return {"outcome": outcome, "findings": list(findings)}


def test_line_hints_need_the_file_and_nearby_lines() -> None:
    found = [
        finding(line=7),
        finding(line=14),
        finding(line=15),
        finding(path="b.py"),
        finding(line=None),
    ]
    assert line_hints(BUG, found) == [0, 1, 4]


def test_no_model_is_needed_for_clean_unfinished_or_empty_reviews() -> None:
    clean = start(CLEAN, record(finding(severity="should_fix"), finding(severity="note")))
    assert (clean.caught, clean.alarms, clean.unmatched_alarms) == (None, 1, 1)
    capped = start(SEEDED, record(outcome="incomplete"))
    assert (capped.finished, capped.caught) == (False, None)
    empty = start(SEEDED, record(outcome="pass"))
    assert (empty.caught, empty.matched_by) == (False, "no findings")


def test_the_line_judge_matches_on_the_hint() -> None:
    caught = asyncio.run(LineJudge()(SEEDED, record(finding(line=40), finding(line=11))))
    assert (caught.caught, caught.caught_must_fix, caught.matched_index) == (True, True, 1)
    assert (caught.matched_indices, caught.unmatched_alarms) == ([1], 1)
    missed = asyncio.run(LineJudge()(SEEDED, record(finding(path="b.py", severity="note"))))
    assert (missed.caught, missed.unmatched_alarms) == (False, 0)


@pytest.mark.parametrize(
    ("output", "verdict"),
    [
        ({"matched": [1], "reason": "same"}, (True, [1])),
        ({"matched": [1, 0], "reason": "both"}, (True, [0, 1])),
        ({"matched": [], "reason": "none"}, (True, NO_MATCH)),
        ({"matched": [2], "reason": "out of range"}, (False, NO_MATCH)),
        ({"matched": [1, 1], "reason": "a repeat"}, (False, NO_MATCH)),
        ({"matched": [True], "reason": "a bool"}, (False, NO_MATCH)),
        ({"matched": 1, "reason": "not a list"}, (False, NO_MATCH)),
        ({"matched_index": 0, "reason": "the old shape"}, (False, NO_MATCH)),
        ({"matched": [0]}, (False, NO_MATCH)),
        (None, (False, NO_MATCH)),
    ],
)
def test_parse_verdict(output: object, verdict: tuple[bool, list[int]]) -> None:
    assert parse_verdict(output, 2) == verdict


def test_every_finding_on_the_bug_is_a_match_not_another_alarm() -> None:
    found = [
        finding(line=40, severity="should_fix"),
        finding(line=10, severity="should_fix"),
        finding(path="tests/test_a.py", line=5, severity="must_fix"),
        finding(path="b.py", line=1, severity="should_fix"),
    ]
    judged = start(SEEDED, record(*found))
    settle_match(judged, found, [2, 1], "judge")
    assert (judged.caught, judged.caught_must_fix) == (True, True)
    assert (judged.matched_indices, judged.matched_index) == ([1, 2], 1)
    assert judged.unmatched_alarms == 2  # findings 0 and 3


def test_no_match_leaves_every_alarm_unmatched() -> None:
    found = [finding(line=40), finding(path="b.py", severity="note")]
    judged = start(SEEDED, record(*found))
    settle_match(judged, found, [], "judge")
    assert (judged.caught, judged.caught_must_fix, judged.matched_index) == (False, False, None)
    assert judged.unmatched_alarms == 1


def test_a_disagreement_with_the_line_hint_is_always_flagged() -> None:
    judged = start(SEEDED, record(finding(line=10)))
    judged.caught = False
    flag_for_hand_check(judged, "salt")
    assert judged.hand_check


@pytest.mark.cli
def test_the_model_judge_runs_isolated_and_records_its_cost() -> None:
    api = FakeAPI(
        [{"tool": OUTPUT_TOOL, "input": {"matched": [0, 1], "reason": "same defect"}}],
        main_tool=OUTPUT_TOOL,
    )
    try:
        judge = ModelJudge("sk-test-judge", model="claude-opus-5-5", base_url=api.url)
        found = [finding(line=30), finding(path="tests/test_a.py", line=3)]
        judged = asyncio.run(judge(SEEDED, record(*found)))
    finally:
        api.close()
    assert (judged.caught, judged.matched_by, judged.reason) == (True, "judge", "same defect")
    assert (judged.matched_indices, judged.unmatched_alarms) == ([0, 1], 0)
    assert judged.judge_cost_usd > 0
    assert judged.hand_check  # the judge matched a finding the line hint did not
    request = api.main_requests()[0]
    offered = {str(t["name"]) for t in request["tools"]}
    assert offered <= {OUTPUT_TOOL, "DeferredToolPlaceholder"}  # the CLI's own placeholder
    assert "off by one" in str(request["messages"])


@pytest.mark.cli
def test_a_judge_without_a_valid_verdict_leaves_the_case_unjudged() -> None:
    api = FakeAPI([{"text": "I think it matches"}], main_tool=OUTPUT_TOOL)
    try:
        judge = ModelJudge("sk-test-judge", base_url=api.url)
        judged = asyncio.run(judge(SEEDED, record(finding())))
    finally:
        api.close()
    assert judged.caught is None
    assert judged.reason.startswith("judge gave no valid verdict")


@pytest.mark.cli
def test_a_judge_that_cannot_run_says_why() -> None:
    api = FakeAPI(status=400, error="Your credit balance is too low to access the Anthropic API.")
    try:
        judged = asyncio.run(
            ModelJudge("sk-test-judge", base_url=api.url)(SEEDED, record(finding()))
        )
    finally:
        api.close()
    assert judged.unjudged
    assert judged.judge_error == "credit_low"


def test_the_model_judge_needs_a_key() -> None:
    with pytest.raises(ValueError, match="explicit API key"):
        ModelJudge("")
