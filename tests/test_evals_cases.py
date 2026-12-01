from __future__ import annotations

from pathlib import Path

import pytest

from crew_v2.evals.cases import CaseError, load_set, parse_case

PATCH = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n"
SEEDED = """id = "s1"
kind = "seeded"
category = "boundary"
issue = "Done when: it works."

[bug]
path = "x.py"
lines = [1, 1]
description = "b is wrong"
"""


def test_a_seeded_case_parses() -> None:
    case = parse_case("s1", SEEDED, PATCH)
    assert case.seeded and case.bug is not None
    assert (case.bug.path, case.bug.first, case.bug.last) == ("x.py", 1, 1)


@pytest.mark.parametrize(
    ("text", "patch", "message"),
    [
        (SEEDED.replace('id = "s1"', 'id = "s2"'), PATCH, "id must match"),
        (SEEDED.replace('"seeded"', '"other"'), PATCH, "kind must be"),
        (SEEDED.replace('"seeded"', '"clean"'), PATCH, "a seeded case has a [bug]"),
        (SEEDED.split("[bug]")[0], PATCH, "a seeded case has a [bug]"),
        (SEEDED.replace("[1, 1]", "[3, 2]"), PATCH, "first <= last"),
        (SEEDED.replace("[1, 1]", "[1]"), PATCH, "[first, last]"),
        (SEEDED.replace("[1, 1]", '["1", 1]'), PATCH, "[first, last]"),
        (SEEDED + 'extra = "x"\n', PATCH, "[bug] needs exactly"),
        ('hint = "x"\n' + SEEDED, PATCH, "needs exactly"),
        (SEEDED.replace('"boundary"', '""'), PATCH, "category must be"),
        (SEEDED, "  \n", "change.patch is empty"),
        ("id = ", PATCH, "case s1"),
    ],
)
def test_bad_cases_are_refused(text: str, patch: str, message: str) -> None:
    with pytest.raises(CaseError, match=message.replace("[", r"\[").replace("]", r"\]")):
        parse_case("s1", text, patch)


def test_a_set_needs_project_and_cases(tmp_path: Path) -> None:
    with pytest.raises(CaseError, match="needs project/ and cases/"):
        load_set(tmp_path)
    (tmp_path / "project").mkdir()
    (tmp_path / "cases" / "s1").mkdir(parents=True)
    with pytest.raises(CaseError, match=r"needs case\.toml"):
        load_set(tmp_path)
    (tmp_path / "cases/s1/case.toml").write_text(SEEDED)
    (tmp_path / "cases/s1/change.patch").write_text(PATCH)
    eval_set = load_set(tmp_path)
    assert [c.id for c in eval_set.select([])] == ["s1"]
    with pytest.raises(CaseError, match="unknown case"):
        eval_set.select(["s9"])
