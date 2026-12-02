"""One case as a git repository: the project at the base commit, the patch at the head.

A real case (0017) is built from its upstream repository instead: the base and
head trees are checked out from a cached clone into a fresh repository, with
the set's reviewer config added to both, and committed under the eval identity,
so no upstream author reaches a record.

The caller names the directory; it should say nothing about the case. The
reviewer exports the head into a checkout of its own, so the model never sees
this path either way.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from crew_v2.evals.cases import Case, EvalSet, Source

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
CONFIG_PATH = ".crew-v2/reviewer.toml"


def default_cache() -> Path:
    """Where upstream clones are kept: CREW_V2_EVAL_CACHE, else ~/.cache/crew-v2/repos."""
    configured = os.environ.get("CREW_V2_EVAL_CACHE")
    return Path(configured) if configured else Path.home() / ".cache" / "crew-v2" / "repos"


class MaterialiseError(RuntimeError):
    """The patch does not apply to the project."""


def git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def _git(
    repo: Path, *args: str, stdin: str | None = None, env: dict[str, str] | None = None
) -> str:
    result = subprocess.run(
        [*GIT, "-C", str(repo), *args],
        input=stdin.encode() if stdin is not None else None,
        capture_output=True,
        env={**git_env(), **(env or {})},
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


def clone(repo_url: str, cache: Path) -> Path:
    """A bare clone of repo_url in cache, made on first use."""
    name = re.sub(r"[^A-Za-z0-9._-]", "_", repo_url.removeprefix("https://github.com/"))
    path = cache / f"{name}.git"
    if not (path / "HEAD").is_file():
        cache.mkdir(parents=True, exist_ok=True)
        partial = cache / f"{name}.partial"
        shutil.rmtree(partial, ignore_errors=True)
        result = subprocess.run(
            [*GIT, "clone", "--bare", "--quiet", repo_url, str(partial)],
            capture_output=True,
            env=git_env(),
        )
        if result.returncode:
            raise MaterialiseError(f"git clone: {result.stderr.decode(errors='replace')[:500]}")
        partial.rename(path)
    return path


def _has_commit(bare: Path, sha: str) -> bool:
    try:
        _git(bare, "cat-file", "-e", f"{sha}^{{commit}}")
    except MaterialiseError:
        return False
    return True


def _ensure(bare: Path, sha: str) -> None:
    if not _has_commit(bare, sha):
        _git(bare, "fetch", "--quiet", "origin", sha)


def _check_out(bare: Path, sha: str, dest: Path) -> None:
    """Write the tree of sha into dest, ignoring export-ignore, with a throwaway index."""
    with tempfile.TemporaryDirectory(prefix="crew-v2-index-") as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp, "index"))}
        _git(bare, "read-tree", sha, env=env)
        _git(bare, f"--work-tree={dest}", "checkout-index", "-a", "-f", env=env)


def _commit_tree(dest: Path, config: str, message: str) -> str:
    target = dest / CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(config, encoding="utf-8")
    _git(dest, "add", "-A", "-f")
    _git(dest, "commit", "-q", "--allow-empty", "-m", message)
    return _git(dest, "rev-parse", "HEAD")


def materialise_source(source: Source, config: str, dest: Path, cache: Path) -> Materialised:
    """Check out source.base, commit it, replace it with source.head, commit again."""
    bare = clone(source.repo, cache)
    for sha in (source.base, source.head):
        _ensure(bare, sha)
    dest.mkdir(parents=True)
    _git(dest, "init", "-q")
    _check_out(bare, source.base, dest)
    base = _commit_tree(dest, config, "base")
    _git(dest, "switch", "-q", "-c", "change")
    for entry in dest.iterdir():
        if entry.name != ".git":
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    _check_out(bare, source.head, dest)
    return Materialised(dest, base, _commit_tree(dest, config, "change"))


def materialise_case(eval_set: EvalSet, case: Case, dest: Path, cache: Path | None = None) -> Materialised:
    """The case as a repository, from the set's project or from its upstream source."""
    if case.source is not None:
        if eval_set.reviewer_config is None:
            raise MaterialiseError(f"case {case.id}: the set has no reviewer.toml")
        return materialise_source(case.source, eval_set.reviewer_config, dest, cache or default_cache())
    if eval_set.project is None:
        raise MaterialiseError(f"case {case.id}: the set has no project")
    return materialise(eval_set.project, case.patch, dest)
