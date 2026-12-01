"""Checks that decide a run without a model call (0007, 0008)."""

from __future__ import annotations

from crew_v2.reviewer.config import ReviewerConfig, matches


def protected_hits(paths: list[str], config: ReviewerConfig) -> list[str]:
    """Touched paths the base config marks protected: those need the owner's push."""
    return [path for path in paths if matches(path, config.protected)]


def reviewable(paths: list[str], config: ReviewerConfig) -> list[str]:
    """Touched paths minus the excluded and generated ones."""
    return [path for path in paths if not matches(path, config.excluded)]


def diff_lines(diff: str) -> int:
    """Added plus removed lines, not counting the file headers."""
    return sum(
        1
        for line in diff.splitlines()
        if line[:1] in "+-" and not line.startswith(("+++ ", "--- "))
    )
