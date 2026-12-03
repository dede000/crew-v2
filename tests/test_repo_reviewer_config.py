"""This repository's own reviewer config (0019): parses, and its globs hit the right paths."""

from pathlib import Path

import pytest

from crew_v2.reviewer.config import CONFIG_PATH, parse_config
from crew_v2.reviewer.gates import protected_hits, reviewable

ROOT = Path(__file__).resolve().parents[1]
CONFIG = parse_config((ROOT / CONFIG_PATH).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        ".github/workflows/review.yml",
        ".githooks/pre-push",
        "scripts/privacy_check.py",
        "scripts/pr.py",
        ".crew-v2/reviewer.toml",
        "uv.lock",
        "src/crew_v2/cli.py",
        "src/crew_v2/github/gate.py",
        "src/crew_v2/reviewer/guard.py",
        "src/crew_v2/evals/command.py",
        "pyproject.toml",
        ".python-version",
        ".python-versions",
        "uv.toml",
        "scripts/other.py",  # the post job imports from scripts/ before the standard library
        "scripts/json.py",
    ],
)
def test_protected(path: str) -> None:
    assert protected_hits([path], CONFIG) == [path]


@pytest.mark.parametrize(
    "path",
    [
        "evals/results/2026-12-02-public/README.md",
        "evals/real/candidates.json",
        "evals/real/cases/tox-4281/witness.json",
    ],
)
def test_excluded(path: str) -> None:
    assert reviewable([path], CONFIG) == []


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_package.py",
        "README.md",
        "docs/decisions/README.md",
        "evals/real/author.py",
        "evals/real/descriptions.toml",
    ],
)
def test_reviewed(path: str) -> None:
    assert protected_hits([path], CONFIG) == [] and reviewable([path], CONFIG) == [path]


def test_every_listed_path_exists() -> None:
    for path in (
        "scripts/privacy_check.py",
        "scripts/pr.py",
        "uv.lock",
        "src/crew_v2/evals/command.py",
        "pyproject.toml",
        ".python-version",
        "evals/real/candidates.json",
    ):
        assert (ROOT / path).exists(), path
