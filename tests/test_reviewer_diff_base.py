"""A head that main already holds: diff against the pull request's base, or say so (0020)."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from crew_v2.reviewer import review as review_module
from crew_v2.reviewer.issue import StaticIssueSource
from crew_v2.reviewer.record import Outcome, RunRecord
from crew_v2.reviewer.review import ReviewRequest, review
from gitrepo import make_repo, run_git

KEY = "sk-test-0123456789abcdef"
CONFIG: dict[str, str | None] = {
    ".crew-v2/reviewer.toml": 'protected = ["locked/**"]\n',
    "a.py": "x = 1\n",
}


@pytest.fixture
def prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The prompts the model would get; the run stops there as a crash."""
    seen: list[str] = []

    async def stop(prompt: str, options: Any) -> Any:
        seen.append(prompt)
        raise RuntimeError("stopped before the model")

    monkeypatch.setattr(review_module, "run_model", stop)
    return seen


def run(repo: Path, base: str, head: str, diff_base: str = "") -> RunRecord:
    request = ReviewRequest(
        repo=repo,
        base=base,
        head=head,
        api_key=KEY,
        issue=StaticIssueSource(None),
        diff_base=diff_base,
    )
    return asyncio.run(review(request, environ={}))


def test_a_head_in_main_without_a_diff_base_cannot_run(tmp_path: Path, prompts: list[str]) -> None:
    repo, _, head = make_repo(tmp_path, CONFIG, {"a.py": "x = 2\n"})
    record = run(repo, head, head)  # main was fast-forwarded to the head
    assert (record.outcome, record.reason) == (Outcome.CANNOT_RUN, "head_in_base")
    assert not record.model_called and prompts == []


def test_a_head_in_main_is_diffed_against_the_pull_requests_base(
    tmp_path: Path, prompts: list[str]
) -> None:
    repo, base, head = make_repo(tmp_path, CONFIG, {"a.py": "x = 2\n"})
    record = run(repo, head, head, diff_base=base)
    assert record.model_called and record.diff_lines > 0
    assert "+x = 2" in prompts[0]
    assert record.base == base  # the reviewed range: base...head


def test_a_diff_base_that_holds_the_head_too_cannot_run(tmp_path: Path, prompts: list[str]) -> None:
    repo, _, head = make_repo(tmp_path, CONFIG, {"a.py": "x = 2\n"})
    record = run(repo, head, head, diff_base=head)
    assert record.reason == "head_in_base" and prompts == []


def test_the_fallback_diff_still_finds_protected_paths(tmp_path: Path, prompts: list[str]) -> None:
    repo, base, head = make_repo(tmp_path, CONFIG, {"locked/x.txt": "new\n"})
    record = run(repo, head, head, diff_base=base)
    assert record.outcome is Outcome.PROTECTED and record.protected == ["locked/x.txt"]
    assert prompts == []


def test_the_diff_base_is_not_read_when_main_lacks_the_head(
    tmp_path: Path, prompts: list[str]
) -> None:
    repo, base, head = make_repo(tmp_path, CONFIG, {"a.py": "x = 2\n"})
    record = run(repo, base, head, diff_base="no-such-commit")
    assert record.model_called and "+x = 2" in prompts[0]


def test_the_fallback_reads_the_config_from_the_pull_requests_base(
    tmp_path: Path, prompts: list[str]
) -> None:
    # Main holds the change, so main's config is the change's own: it must not
    # judge itself. Here the change unprotects locked/ and edits it.
    loosen: dict[str, str | None] = {
        ".crew-v2/reviewer.toml": "protected = []\n",
        "locked/x.txt": "new\n",
    }
    repo, base, head = make_repo(tmp_path, CONFIG, loosen)
    record = run(repo, head, head, diff_base=base)
    assert record.outcome is Outcome.PROTECTED and "locked/x.txt" in record.protected
    assert prompts == []


def test_a_diff_base_that_was_never_on_main_cannot_run(tmp_path: Path, prompts: list[str]) -> None:
    repo, _, head = make_repo(tmp_path, CONFIG, {"a.py": "x = 2\n"})
    run_git(repo, "switch", "-q", "--orphan", "elsewhere")
    run_git(repo, "commit", "-q", "--allow-empty", "-m", "unrelated")
    other = run_git(repo, "rev-parse", "HEAD")
    record = run(repo, head, head, diff_base=other)
    assert record.reason == "head_in_base" and prompts == []
