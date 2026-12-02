from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from crew_v2.evals.compare import (
    caught_strictly,
    compare,
    exact_mcnemar,
    paired_difference,
    render_comparison,
)
from crew_v2.evals.run import write_json


def seeded(case: str, caught: bool | None, finished: bool = True) -> dict[str, Any]:
    return {
        "case": case,
        "kind": "seeded",
        "finished": finished,
        "caught": caught,
        "outcome": "fail",
    }


def clean(case: str, outcome: str) -> dict[str, Any]:
    return {"case": case, "kind": "clean", "finished": True, "caught": None, "outcome": outcome}


def test_an_unfinished_run_is_a_miss_and_an_unjudged_one_is_left_out() -> None:
    assert caught_strictly(seeded("s", None, finished=False)) is False
    assert caught_strictly(seeded("s", None)) is None
    assert caught_strictly(seeded("s", True)) is True
    assert caught_strictly(clean("c", "pass")) is None


@pytest.mark.parametrize(
    ("only_a", "only_b", "p"),
    [(0, 0, 1.0), (5, 0, 0.0625), (6, 0, 0.03125), (3, 3, 1.0), (8, 2, 0.109375)],
)
def test_exact_mcnemar(only_a: int, only_b: int, p: float) -> None:
    assert exact_mcnemar(only_a, only_b) == pytest.approx(p)


def test_the_paired_interval_is_seeded_and_brackets_the_difference() -> None:
    pairs = [(True, False)] * 6 + [(True, True)] * 10 + [(False, False)] * 4
    lo, hi = paired_difference(pairs)
    assert paired_difference(pairs) == (lo, hi)
    assert lo <= 6 / 20 <= hi
    assert paired_difference([]) == (0.0, 0.0)


def test_compare_counts_discordant_cases(tmp_path: Path) -> None:
    a = {
        "s1": seeded("s1", True),
        "s2": seeded("s2", True),
        "s3": seeded("s3", None, finished=False),  # a gave up: a miss for a
        "s4": seeded("s4", None),  # unjudged in a: left out
        "s5": seeded("s5", False),
        "c1": clean("c1", "fail"),
        "c2": clean("c2", "pass"),
        "s9": seeded("s9", True),  # judged in a only
    }
    b = {
        "s1": seeded("s1", True),
        "s2": seeded("s2", False),
        "s3": seeded("s3", True),
        "s4": seeded("s4", True),
        "s5": seeded("s5", False),
        "c1": clean("c1", "pass"),
        "c2": clean("c2", "pass"),
    }
    for name, rows in (("a", a), ("b", b)):
        for case, judged in rows.items():
            write_json(tmp_path / name / "judgements" / f"{case}.json", judged)
    c = compare(tmp_path / "a", tmp_path / "b")
    assert (c.cases, c.both, c.neither) == (4, 1, 1)
    assert (c.only_a, c.only_b) == (["s2"], ["s3"])
    assert c.difference == 0.0
    assert (c.clean_failed_only_a, c.clean_failed_only_b) == (["c1"], [])
    assert c.missing == ["s4", "s9"]
    text = render_comparison(c)
    assert "| Caught by a only | 1: s2 |" in text and "p = 1.000" in text


def test_a_catch_can_be_counted_at_a_minimum_severity() -> None:
    judged = {"kind": "seeded", "finished": True, "caught": True, "matched_indices": [1]}
    record = {"findings": [{"severity": "must_fix"}, {"severity": "note"}]}
    assert caught_strictly(judged, record, "any") is True
    assert caught_strictly(judged, record, "should_fix") is False
    record["findings"][1]["severity"] = "should_fix"
    assert caught_strictly(judged, record, "should_fix") is True
    assert caught_strictly(judged, record, "must_fix") is False
    assert caught_strictly({**judged, "caught": False}, record, "should_fix") is False
