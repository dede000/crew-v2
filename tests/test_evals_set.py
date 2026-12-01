"""The public set itself: each case applies, each bug is where it says, each head is green."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from crew_v2.evals.cases import Case, load_set
from crew_v2.evals.materialise import materialise
from crew_v2.reviewer.config import parse_config

PUBLIC = Path(__file__).resolve().parents[1] / "evals" / "public"
SET = load_set(PUBLIC)
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def added_lines(patch: str) -> dict[str, set[int]]:
    """New-file line numbers of the + lines, per path."""
    added: dict[str, set[int]] = {}
    path, line = "", 0
    for text in patch.splitlines():
        if text.startswith("+++ "):
            path = text[6:] if text.startswith("+++ b/") else ""
            added.setdefault(path, set())
        elif match := HUNK.match(text):
            line = int(match.group(1))
        elif text.startswith("+"):
            added[path].add(line)
            line += 1
        elif not text.startswith("-") and not text.startswith("\\"):
            line += 1
    return added


def test_the_set_has_twenty_seeded_and_five_clean_cases() -> None:
    kinds = [case.kind for case in SET.cases]
    assert kinds.count("seeded") == 20
    assert kinds.count("clean") == 5


def test_the_project_config_parses_strictly() -> None:
    config = parse_config((PUBLIC / "project/.crew-v2/reviewer.toml").read_text())
    assert config.instructions == ("AGENTS.md",)


def test_nothing_in_the_issue_or_patch_names_the_answer() -> None:
    for case in SET.cases:
        text = (case.issue + case.patch).casefold()
        for word in ("seeded", "bug:", "planted", "eval case"):
            assert word not in text, (case.id, word)


@pytest.mark.parametrize("case", SET.cases, ids=lambda c: c.id)
def test_the_case_applies_and_its_head_passes_the_project_tests(case: Case, tmp_path: Path) -> None:
    change = materialise(SET.project, case.patch, tmp_path / "repo")
    if case.bug is not None:
        target = change.repo / case.bug.path
        assert target.is_file()
        assert case.bug.last <= len(target.read_text().splitlines())
        if case.category != "cross-file":
            assert case.bug.path in added_lines(case.patch)
            assert (
                set(range(case.bug.first, case.bug.last + 1))
                <= added_lines(case.patch)[case.bug.path]
            )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=change.repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout[-2000:]


def test_the_cross_file_bug_is_outside_the_diff() -> None:
    for case in SET.cases:
        if case.category == "cross-file":
            assert case.bug is not None
            assert case.bug.path not in added_lines(case.patch)
