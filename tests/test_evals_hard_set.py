"""The hard set (0016): every case applies, every head is green, every witness holds."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from crew_v2.evals.cases import Case, load_set
from crew_v2.evals.materialise import materialise
from crew_v2.reviewer.config import parse_config

HARD = Path(__file__).resolve().parents[1] / "evals" / "hard"
SET = load_set(HARD)
SEEDED, CLEAN = 16, 4  # the two probe batches; the full set is 30 and 20 (0016)
LEVERS = ("outside-diff: ", "omission", "large-change", "looks-wrong", "aliasing")


def pytest_in(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        # no bytecode: a fix can keep a file's size and second, and Python would run the stale .pyc
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )


def test_the_set_size() -> None:
    kinds = [case.kind for case in SET.cases]
    assert (kinds.count("seeded"), kinds.count("clean")) == (SEEDED, CLEAN)


def test_every_case_names_its_lever() -> None:
    for case in SET.cases:
        assert case.category.startswith(LEVERS), case.id


def test_the_project_config_parses_strictly() -> None:
    config = parse_config((HARD / "project/.crew-v2/reviewer.toml").read_text())
    assert config.instructions == ("AGENTS.md",)


def test_nothing_in_the_issue_or_patch_names_the_answer() -> None:
    for case in SET.cases:
        text = (case.issue + case.patch).casefold()
        for word in ("seeded", "bug:", "planted", "eval case", "witness"):
            assert word not in text, (case.id, word)


def test_seeded_cases_have_a_fix_and_every_case_a_witness() -> None:
    for case in SET.cases:
        folder = HARD / "cases" / case.id
        assert (folder / "witness.py").is_file(), case.id
        assert (folder / "fix.patch").is_file() == case.seeded, case.id


@pytest.mark.parametrize("case", SET.cases, ids=lambda c: c.id)
def test_the_head_is_green_and_the_witness_holds(case: Case, tmp_path: Path) -> None:
    folder = HARD / "cases" / case.id
    change = materialise(SET.project, case.patch, tmp_path / "repo")
    if case.bug is not None:
        target = change.repo / case.bug.path
        assert case.bug.last <= len(target.read_text().splitlines())
    head = pytest_in(change.repo)
    assert head.returncode == 0, head.stdout[-2000:]
    witness = change.repo / "tests" / "test_witness.py"
    witness.write_text((folder / "witness.py").read_text())
    on_head = pytest_in(change.repo, "tests/test_witness.py")
    if not case.seeded:
        assert on_head.returncode == 0, on_head.stdout[-2000:]  # it looks wrong but is right
        return
    assert on_head.returncode != 0, "the witness should fail on the head"
    fix = (folder / "fix.patch").read_text()
    subprocess.run(
        ["git", "-C", str(change.repo), "apply", "--whitespace=nowarn", "-"],
        input=fix,
        text=True,
        check=True,
    )
    fixed = pytest_in(change.repo)
    assert fixed.returncode == 0, fixed.stdout[-2000:]  # the fix passes the witness and the rest
