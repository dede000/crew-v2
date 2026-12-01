"""The pull request command refuses bad files and finds leaks before posting."""

from __future__ import annotations

import pytest

import pr
import privacy_check as pc

TERMS = pc.Terms(("secretproject",), "test")


def test_parse_title_and_body() -> None:
    assert pr.parse_pr_file("feat: a thing\n\n## Why\nBecause.\n") == (
        "feat: a thing",
        "## Why\nBecause.\n",
    )


def test_parse_title_only() -> None:
    assert pr.parse_pr_file("docs: x\n") == ("docs: x", "\n")


@pytest.mark.parametrize("text", ["", "\nbody", "title\nsecond title line\n\nbody"])
def test_parse_refuses_bad_files(text: str) -> None:
    with pytest.raises(pr.PrError):
        pr.parse_pr_file(text)


def test_body_headings_are_scanned_not_stripped() -> None:
    found = pr.check_text("docs: x", "# about secretproject\n", None, TERMS)
    assert [str(f) for f in found] == ["pull request body:1: private term #1"]


def test_title_and_branch_are_scanned() -> None:
    found = pr.check_text("fix: secretproject", "ok\n", "fix/secretproject-thing", TERMS)
    assert [f.where for f in found] == ["pull request title:1", "branch name:1"]


def test_clean_text_passes() -> None:
    assert pr.check_text("feat: reviewer core", "Adds the core.\n", "feat/core", TERMS) == []
