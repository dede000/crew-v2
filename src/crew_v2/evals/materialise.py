"""One case as a git repository: the project at the base commit, the patch at the head.

The caller names the directory; it should say nothing about the case. The
reviewer exports the head into a checkout of its own, so the model never sees
this path either way.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

GIT = [
    "git",
    "-c",
    "user.name=eval",
    "-c",
    "user.email=eval@example.com",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.autocrlf=false",
    "-c",
    "init.defaultBranch=main",
]
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")


class MaterialiseError(RuntimeError):
    """The patch does not apply to the project."""


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        [*GIT, "-C", str(repo), *args],
        input=stdin.encode() if stdin is not None else None,
        capture_output=True,
        env=_env(),
    )
    if result.returncode:
        raise MaterialiseError(f"git {args[0]}: {result.stderr.decode(errors='replace')[:500]}")
    return result.stdout.decode().strip()


@dataclass(frozen=True)
class Materialised:
    repo: Path
    base: str
    head: str


def materialise(project: Path, patch: str, dest: Path) -> Materialised:
    """Copy project to dest (which must not exist), commit it, apply patch, commit again."""
    shutil.copytree(project, dest, ignore=IGNORE)
    _git(dest, "init", "-q")
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "-m", "base")
    base = _git(dest, "rev-parse", "HEAD")
    _git(dest, "switch", "-q", "-c", "change")
    _git(dest, "apply", "--whitespace=nowarn", "-", stdin=patch)
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "-m", "change")
    return Materialised(dest, base, _git(dest, "rev-parse", "HEAD"))
