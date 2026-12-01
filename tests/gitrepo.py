"""Build small git repositories for tests: a base commit and a head commit."""

from __future__ import annotations

import subprocess
from pathlib import Path

GIT = [
    "git",
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.com",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "init.defaultBranch=main",
]


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run([*GIT, "-C", str(repo), *args], capture_output=True, check=True)
    return result.stdout.decode().strip()


def write_files(repo: Path, files: dict[str, str | None]) -> None:
    """None deletes the file."""
    for path, text in files.items():
        target = repo / path
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def make_repo(
    root: Path,
    base: dict[str, str | None],
    head: dict[str, str | None],
    head_symlinks: dict[str, str] | None = None,
) -> tuple[Path, str, str]:
    """A repository with main at base and a branch at head; returns (repo, base, head)."""
    repo = root / "repo"
    repo.mkdir()
    run_git(repo, "init", "-q")
    write_files(repo, base)
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    base_sha = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "switch", "-q", "-c", "change")
    write_files(repo, head)
    for link, target in (head_symlinks or {}).items():
        (repo / link).parent.mkdir(parents=True, exist_ok=True)
        (repo / link).symlink_to(target)
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "--allow-empty", "-m", "change")
    return repo, base_sha, run_git(repo, "rev-parse", "HEAD")
