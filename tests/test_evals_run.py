from __future__ import annotations

import asyncio
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from crew_v2.evals.cases import Case
from crew_v2.evals.fakes import fake_reviewer
from crew_v2.evals.judge import Judgement, LineJudge, start
from crew_v2.evals.run import Sweep, read_json, run_sweep, spent
from crew_v2.reviewer.guard import OUTPUT_TOOL
from crew_v2.reviewer.record import Outcome, RunRecord
from crew_v2.reviewer.review import ReviewRequest, review
from fake_api import FakeAPI
from test_evals_set import SET

CASES = SET.select(["s01-page-count", "s07-refund-limit", "c02-money-neg"])


def sweep(tmp_path: Path, **extra: object) -> Sweep:
    options: dict[str, object] = {
        "out": tmp_path / "fake",
        "model": "fake",
        "api_key": "",
        "max_run_usd": 1.0,
        "max_sweep_usd": 100.0,
    }
    return Sweep(**(options | extra))  # type: ignore[arg-type]


class Counting:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.diffs: list[str] = []

    async def __call__(self, case: Case, request: ReviewRequest) -> RunRecord:
        self.calls.append(case.id)
        record = await fake_reviewer(case, request)
        record.cost_usd = 0.5
        return record


def test_a_sweep_writes_each_result_and_a_rerun_does_nothing(tmp_path: Path) -> None:
    reviewer = Counting()
    first = asyncio.run(run_sweep(SET, CASES, sweep(tmp_path), reviewer, LineJudge(), log=print))
    assert (first.reviewed, first.judged, first.stopped) == (3, 3, "")
    out = tmp_path / "fake"
    assert sorted(p.stem for p in (out / "records").glob("*.json")) == sorted(c.id for c in CASES)
    assert spent(out) == pytest.approx(1.5)
    again = asyncio.run(run_sweep(SET, CASES, sweep(tmp_path), reviewer, LineJudge(), log=print))
    assert (again.reviewed, again.judged) == (0, 0)
    assert len(reviewer.calls) == 3


def test_the_sweep_budget_stops_before_a_run_that_could_pass_it(tmp_path: Path) -> None:
    reviewer = Counting()
    result = asyncio.run(
        run_sweep(SET, CASES, sweep(tmp_path, max_sweep_usd=1.9), reviewer, LineJudge(), print)
    )
    assert reviewer.calls == ["s01-page-count", "s07-refund-limit"]
    assert result.stopped.startswith("sweep budget")


@pytest.mark.parametrize("reason", ["credit_low", "api_error", "no_api_key"])
def test_a_run_that_cannot_start_stops_the_sweep_and_is_retried(
    tmp_path: Path, reason: str
) -> None:
    async def broke(case: Case, request: ReviewRequest) -> RunRecord:
        return RunRecord(outcome=Outcome.CANNOT_RUN, reason=reason)

    result = asyncio.run(run_sweep(SET, CASES, sweep(tmp_path), broke, LineJudge(), print))
    assert result.stopped == f"cannot run: {reason}"
    assert not (tmp_path / "fake" / "judgements").exists()
    reviewer = Counting()
    asyncio.run(run_sweep(SET, CASES, sweep(tmp_path), reviewer, LineJudge(), print))
    assert len(reviewer.calls) == 3


def test_a_crash_is_retried_and_its_cost_still_counts(tmp_path: Path) -> None:
    async def crash(case: Case, request: ReviewRequest) -> RunRecord:
        return RunRecord(outcome=Outcome.CRASHED, reason="no_result", cost_sdk_usd=0.4)

    first = asyncio.run(run_sweep(SET, CASES[:1], sweep(tmp_path), crash, LineJudge(), print))
    assert (first.reviewed, first.stopped) == (1, "")
    out = tmp_path / "fake"
    assert spent(out) == pytest.approx(0.4)  # no recomputed cost: the SDK's figure counts
    reviewer = Counting()
    asyncio.run(run_sweep(SET, CASES[:1], sweep(tmp_path), reviewer, LineJudge(), print))
    assert reviewer.calls == ["s01-page-count"]
    assert len(list((out / "attempts").glob("*.json"))) == 1
    assert spent(out) == pytest.approx(0.9)


class NoVerdict:
    def __init__(self, error: str = "") -> None:
        self.error = error

    async def __call__(self, case: Case, record: Mapping[str, Any]) -> Judgement:
        judgement = start(case, record)
        judgement.judge_cost_usd, judgement.judge_error = 0.05, self.error
        return judgement


def test_a_judge_without_a_verdict_is_retried_and_its_cost_counts(tmp_path: Path) -> None:
    reviewer = Counting()
    seeded = SET.select(["s04-float-percent"])  # the fake reviewer catches this one
    first = asyncio.run(run_sweep(SET, seeded, sweep(tmp_path), reviewer, NoVerdict(), print))
    out = tmp_path / "fake"
    assert (first.judged, first.stopped) == (0, "")
    assert not (out / "judgements").exists()
    assert spent(out) == pytest.approx(0.55)
    again = asyncio.run(run_sweep(SET, seeded, sweep(tmp_path), reviewer, LineJudge(), print))
    assert (again.reviewed, again.judged) == (0, 1)


def test_a_judge_that_cannot_run_stops_the_sweep(tmp_path: Path) -> None:
    result = asyncio.run(
        run_sweep(
            SET,
            SET.select(["s04-float-percent", "s05-reserve-many"]),
            sweep(tmp_path),
            Counting(),
            NoVerdict("credit_low"),
            print,
        )
    )
    assert result.stopped == "judge cannot run: credit_low"
    assert result.reviewed == 1


def test_a_capped_run_is_unfinished_not_a_miss(tmp_path: Path) -> None:
    async def capped(case: Case, request: ReviewRequest) -> RunRecord:
        return RunRecord(outcome=Outcome.INCOMPLETE, reason="max_turns", cost_usd=2.0)

    asyncio.run(run_sweep(SET, CASES[:1], sweep(tmp_path), capped, LineJudge(), print))
    judged = read_json(tmp_path / "fake" / "judgements" / "s01-page-count.json")
    assert (judged["finished"], judged["caught"]) == (False, None)


def test_the_reviewer_gets_the_issue_and_a_neutral_change(tmp_path: Path) -> None:
    seen: list[ReviewRequest] = []

    async def spy(case: Case, request: ReviewRequest) -> RunRecord:
        seen.append(request)
        assert "s07" not in str(request.repo) and "refund" not in str(request.repo)
        return await fake_reviewer(case, request)

    asyncio.run(run_sweep(SET, CASES[1:2], sweep(tmp_path, model="m1"), spy, LineJudge(), print))
    assert seen[0].issue.issue_text() == CASES[1].issue
    assert (seen[0].model, seen[0].max_budget_usd) == ("m1", 1.0)


@pytest.mark.cli
def test_a_public_case_runs_through_the_real_reviewer(tmp_path: Path) -> None:
    case = CASES[1]
    assert case.bug is not None
    output = {
        "summary": "Refunds are no longer limited to support.",
        "done_when": {"met": "no", "reason": "anyone can refund"},
        "findings": [
            {
                "path": case.bug.path,
                "line": case.bug.first,
                "severity": "must_fix",
                "title": "The support role is not checked",
                "body": "Any user may refund up to 100.00.",
                "rule": None,
            }
        ],
    }
    api = FakeAPI(
        [
            {"tool": "Read", "input": {"file_path": case.bug.path}},
            {"tool": "mcp__crew__get_issue", "input": {}},
            {"tool": OUTPUT_TOOL, "input": output},
        ]
    )

    async def real(case: Case, request: ReviewRequest) -> RunRecord:
        return await review(request, environ={})

    try:
        result = asyncio.run(
            run_sweep(
                SET,
                (case,),
                sweep(tmp_path, model="claude-sonnet-5-5", api_key="sk-test", base_url=api.url),
                real,
                LineJudge(),
                print,
            )
        )
    finally:
        api.close()
    assert result.reviewed == 1
    record = read_json(tmp_path / "fake" / "records" / f"{case.id}.json")
    assert record["outcome"] == "fail", record
    results = api.last_tool_results()
    assert "SUPPORT_LIMIT_CENTS" in str(results[0]["content"])
    assert "nobody else anything" in str(results[1]["content"])
    judged = read_json(tmp_path / "fake" / "judgements" / f"{case.id}.json")
    assert (judged["caught"], judged["caught_must_fix"]) == (True, True)
