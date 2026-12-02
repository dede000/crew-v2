from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from crew_v2.evals.report import Mean, Rate, bootstrap_mean, build_report, render, wilson
from crew_v2.evals.run import write_json


def test_wilson_matches_0008() -> None:
    lo, hi = wilson(4, 20)
    assert (round(lo, 2), round(hi, 2)) == (0.08, 0.42)


@pytest.mark.parametrize(("k", "n"), [(0, 20), (20, 20), (1, 1), (7, 25)])
def test_wilson_stays_in_bounds_and_holds_the_point(k: int, n: int) -> None:
    lo, hi = wilson(k, n)
    assert 0.0 <= lo <= k / n <= hi <= 1.0


def test_wilson_with_no_data_says_nothing() -> None:
    assert wilson(0, 0) == (0.0, 1.0)
    assert str(Rate(0, 0)) == "no data (n = 0)"


def test_bootstrap_is_seeded_and_brackets_the_mean() -> None:
    values = [0.0, 0.0, 1.0, 2.0, 0.0]
    assert bootstrap_mean(values) == bootstrap_mean(values)
    lo, hi = bootstrap_mean(values)
    assert lo <= sum(values) / len(values) <= hi
    assert bootstrap_mean([3.0, 3.0]) == (3.0, 3.0)
    assert str(Mean(())) == "no data (n = 0)"


def judgement(case: str, kind: str, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "case": case,
        "kind": kind,
        "outcome": "fail",
        "finished": True,
        "caught": None,
        "caught_must_fix": None,
        "unmatched_alarms": 0,
        "judge_cost_usd": 0.01,
        "hand_check": False,
        "line_hints": [],
        "matched_by": "",
        "bug": "",
        "reason": "",
        "matched": None,
    }
    return base | extra


def test_the_report_counts_only_what_it_should(tmp_path: Path) -> None:
    rows = {
        "s1": ({"cost_usd": 0.30}, judgement("s1", "seeded", caught=True, caught_must_fix=True)),
        "s2": ({"cost_usd": 0.20}, judgement("s2", "seeded", caught=True, caught_must_fix=False)),
        "s3": (
            {"cost_usd": 0.10},
            judgement("s3", "seeded", caught=False, caught_must_fix=False, unmatched_alarms=2),
        ),
        "s4": (  # capped: not a miss
            {"cost_usd": 2.00, "reason": "max_turns"},
            judgement("s4", "seeded", outcome="incomplete", finished=False),
        ),
        "s5": ({"cost_usd": 0.25}, judgement("s5", "seeded")),  # judge failed
        "c1": ({"cost_usd": 0.15}, judgement("c1", "clean", outcome="pass")),
        "c2": ({"cost_usd": 0.15}, judgement("c2", "clean", unmatched_alarms=1)),
    }
    for case, (record, judged) in rows.items():
        write_json(tmp_path / "records" / f"{case}.json", record | {"model": "m"})
        write_json(tmp_path / "judgements" / f"{case}.json", judged)
    write_json(tmp_path / "records" / "s6.json", {"cost_usd": 0.05})
    report = build_report(tmp_path)
    assert (report.catch.k, report.catch.n) == (2, 3)
    assert (report.catch_must_fix.k, report.catch_must_fix.n) == (1, 3)
    assert (report.catch_strict.k, report.catch_strict.n) == (2, 4)  # the capped s4 is a miss
    assert (report.clean_failed.k, report.clean_failed.n) == (1, 2)
    assert report.false_alarms.value == 0.5
    assert report.extra_alarms.values == (0.0, 0.0, 2.0)
    assert report.unfinished == {"incomplete: max_turns": 1}
    assert report.unjudged == ["s5"]
    assert report.not_judged == ["s6"]
    assert report.review_usd == pytest.approx(3.20)
    assert len(report.cost.values) == 6  # finished runs only: not the capped s4 or unjudged s6
    assert report.judge_usd == pytest.approx(0.07)
    text = render(report)
    assert "2/3 = 67% (95% CI" in text
    assert "incomplete: max_turns x1" in text
