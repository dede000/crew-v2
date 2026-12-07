"""Everything the service reads from git. The model never touches git.

Texts that define the judgement (instructions, rules, the config) come from the
base commit. The head commit is written out as plain files, without .git, and
without symlinks or submodules, so the model's working directory holds nothing
that points elsewhere (0014).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from crew_v2.reviewer.config import (
    CONFIG_PATH,
    ConfigError,
    ReviewerConfig,
    RuleFile,
    matches,
    parse_config,
)


def git(repo: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    command = ["git", "-C", str(repo), *args]
    return subprocess.run(command, input=input_bytes, capture_output=True, check=True).stdout


def resolve(repo: Path, rev: str) -> str:
    out = git(repo, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")
    return out.decode().strip()


def is_ancestor(repo: Path, ancestor: str, rev: str) -> bool:
    """Whether ancestor is rev or one of its ancestors."""
    command = ["git", "-C", str(repo), "merge-base", "--is-ancestor", ancestor, rev]
    result = subprocess.run(command, capture_output=True)
    if result.returncode not in (0, 1):
        raise subprocess.CalledProcessError(
            result.returncode, command, result.stdout, result.stderr
        )
    return result.returncode == 0


def read_at(repo: Path, rev: str, path: str) -> str | None:
    """A file's text at a commit, or None when it does not exist there."""
    spec = f"{rev}:{path}"
    probe = subprocess.run(["git", "-C", str(repo), "cat-file", "-e", spec], capture_output=True)
    if probe.returncode != 0:
        return None
    return git(repo, "cat-file", "blob", spec).decode("utf-8", errors="replace")


def load_config(repo: Path, base: str) -> ReviewerConfig:
    text = read_at(repo, base, CONFIG_PATH)
    if text is None:
        return ReviewerConfig()
    try:
        return parse_config(text)
    except ConfigError as error:
        raise ConfigError(f"{CONFIG_PATH} at the base commit: {error}") from None


def changed_paths(repo: Path, base: str, head: str) -> list[str]:
    """Every path the change touches; a rename counts as both of its paths."""
    out = git(repo, "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}", "--")
    return [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]


def diff_text(repo: Path, base: str, head: str, paths: list[str]) -> str:
    if not paths:
        return ""
    args = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames"]
    out = git(repo, *args, f"{base}...{head}", "--", *paths)
    return out.decode("utf-8", errors="replace")


@dataclass(frozen=True)
class Texts:
    """Base-commit texts quoted to the model: (path, text) pairs."""

    instructions: tuple[tuple[str, str], ...]
    rules: tuple[tuple[str, str], ...]


def base_texts(repo: Path, base: str, config: ReviewerConfig, touched: list[str]) -> Texts:
    instructions: list[tuple[str, str]] = []
    for path in config.instructions:
        text = read_at(repo, base, path)
        if text:
            instructions.append((path, text))
    rules: list[tuple[str, str]] = []
    for rule in config.rules:
        text = read_at(repo, base, rule.path) if _applies(rule, touched) else None
        if text:
            rules.append((rule.path, text))
    return Texts(tuple(instructions), tuple(rules))


def _applies(rule: RuleFile, touched: list[str]) -> bool:
    return any(matches(path, rule.applies_to) for path in touched)


def _safe(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return (
        bool(parts)
        and not path.startswith("/")
        and all(part not in ("..", ".") and part.lower() != ".git" for part in parts)
    )


def export_tree(repo: Path, head: str, dest: Path) -> list[str]:
    """Write the head commit's files under dest; return the paths left out.

    Symlinks, submodules and any path with a ".." or ".git" part are skipped.
    Blobs are read with cat-file, so no checkout filter or attribute runs.
    """
    listing = git(repo, "ls-tree", "-r", "-z", "--full-tree", head)
    skipped: list[str] = []
    blobs: list[tuple[str, str]] = []
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, _, raw_path = entry.partition(b"\t")
        mode, kind, sha = meta.decode().split()
        path = raw_path.decode("utf-8", errors="replace")
        if kind != "blob" or mode == "120000" or not _safe(path):
            skipped.append(path)
        else:
            blobs.append((sha, path))
    if blobs:
        query = "".join(f"{sha}\n" for sha, _ in blobs).encode()
        data = git(repo, "cat-file", "--batch", input_bytes=query)
        offset = 0
        for _, path in blobs:
            header_end = data.index(b"\n", offset)
            size = int(data[offset:header_end].split()[2])
            start = header_end + 1
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data[start : start + size])
            offset = start + size + 1
    return skipped
