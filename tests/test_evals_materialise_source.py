"""A real case is built from a clone of its upstream repository (0017)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from crew_v2.evals.cases import Source
from crew_v2.evals.materialise import CONFIG_PATH, GIT, git_env, materialise_source

CONFIG = "max_turns = 5\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        [*GIT, "-C", str(repo), *args], check=True, capture_output=True, text=True, env=git_env()
    ).stdout.strip()


def upstream(tmp_path: Path) -> tuple[Path, str, str]:
    """A repository with an upstream author, a file git archive would leave out, and a change."""
    repo = tmp_path / "upstream"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / ".gitattributes").write_text("ignored.txt export-ignore\n")
    (repo / "ignored.txt").write_text("kept by the checkout\n")
    (repo / "x.py").write_text("a = 1\n")
    git(repo, "add", "-A")
    author = ["-c", "user.name=Upstream Person", "-c", "user.email=person@upstream.invalid"]
    git(repo, *author, "commit", "-q", "-m", "first")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "x.py").write_text("a = 2\n")
    git(repo, *author, "commit", "-q", "-am", "the change")
    return repo, base, git(repo, "rev-parse", "HEAD")


def test_a_real_case_is_its_change_alone_under_the_eval_identity(tmp_path: Path) -> None:
    repo, base, head = upstream(tmp_path)
    source = Source(str(repo), "MIT", base, head, f"{repo}/pull/1", f"{repo}/pull/2")
    built = materialise_source(source, CONFIG, tmp_path / "case", tmp_path / "cache")
    diff = git(built.repo, "diff", "--name-only", built.base, built.head)
    assert diff == "x.py"
    assert (built.repo / "x.py").read_text() == "a = 2\n"
    assert (built.repo / "ignored.txt").is_file()  # export-ignore does not shrink the tree
    for commit in (built.base, built.head):
        assert git(built.repo, "show", f"{commit}:{CONFIG_PATH}") + "\n" == CONFIG
    authors = git(built.repo, "log", "--format=%an %ae %cn %ce")
    assert "Upstream" not in authors and "upstream.invalid" not in authors
    # the clone is cached: a second case from the same repository does not clone again
    again = materialise_source(source, CONFIG, tmp_path / "case2", tmp_path / "cache")
    assert git(again.repo, "diff", "--name-only", again.base, again.head) == "x.py"
    assert len(list((tmp_path / "cache").iterdir())) == 1
