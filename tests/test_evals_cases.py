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
    with pytest.raises(CaseError, match="needs cases/"):
        load_set(tmp_path)
    (tmp_path / "cases").mkdir()
    with pytest.raises(CaseError, match=r"needs project/, or reviewer\.toml"):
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


SHA_A, SHA_B = "a" * 40, "b" * 40
REPO_URL = "https://github.com/owner/name"
OTHER_PULL = "https://github.com/other/x/pull/2"
REAL = f"""id = "r1"
kind = "seeded"
category = "real: name"
issue = "Make it faster."

[source]
repo = "{REPO_URL}"
licence = "MIT"
base = "{SHA_A}"
head = "{SHA_B}"
change = "{REPO_URL}/pull/1"
fix = "{REPO_URL}/pull/2"

[bug]
path = "x.py"
lines = [1, 1]
description = "b is wrong"
"""


def test_a_real_case_parses() -> None:
    case = parse_case("r1", REAL, "")
    assert case.source is not None and case.patch == ""
    assert (case.source.base, case.source.head, case.source.licence) == (SHA_A, SHA_B, "MIT")


@pytest.mark.parametrize(
    ("text", "patch", "message"),
    [
        (REAL, PATCH, "has no change.patch"),
        (REAL.replace(SHA_A, "abc"), "", "source.base must be a full commit id"),
        (REAL.replace(REPO_URL, "https://example.com/x/y", 1), "", "source.repo"),
        (REAL.replace(f"{REPO_URL}/pull/2", OTHER_PULL), "", "source.fix"),
        (REAL.replace(f'"{REPO_URL}/pull/2"', '""'), "", "a seeded real case names its fix"),
        (REAL.replace('licence = "MIT"\n', ""), "", r"\[source\] needs exactly"),
        (REAL.replace('licence = "MIT"', "licence = 1"), "", "must be a string"),
    ],
)
def test_bad_real_cases_are_refused(text: str, patch: str, message: str) -> None:
    with pytest.raises(CaseError, match=message):
        parse_case("r1", text, patch)


def test_a_real_set_has_a_reviewer_config_and_no_project(tmp_path: Path) -> None:
    (tmp_path / "cases/r1").mkdir(parents=True)
    (tmp_path / "cases/r1/case.toml").write_text(REAL)
    (tmp_path / "reviewer.toml").write_text("max_turns = 5\n")
    eval_set = load_set(tmp_path)
    assert eval_set.project is None and eval_set.reviewer_config == "max_turns = 5\n"
    (tmp_path / "cases/s1").mkdir()
    (tmp_path / "cases/s1/case.toml").write_text(SEEDED)
    (tmp_path / "cases/s1/change.patch").write_text(PATCH)
    with pytest.raises(CaseError, match="not both"):
        load_set(tmp_path)
