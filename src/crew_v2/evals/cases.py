"""An eval set on disk.

A synthetic set has <set>/project/, the shared base, and <set>/cases/<id>/ with
case.toml and change.patch, the head change applied to the project (see
evals/public/README.md). A set of real changes has no project: each case.toml
has a [source] naming an upstream repository and the commits to review, and the
set's reviewer.toml stands in for the repository's own config (0017).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

KINDS = ("seeded", "clean")
CASE_KEYS = {"id", "kind", "category", "issue"}
BUG_KEYS = {"path", "lines", "description"}
SOURCE_KEYS = {"repo", "licence", "base", "head", "change", "fix"}
SHA = re.compile(r"[0-9a-f]{40}")
GITHUB = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class CaseError(ValueError):
    """A case or set that does not match the format."""


@dataclass(frozen=True)
class Bug:
    path: str
    first: int
    last: int
    description: str


@dataclass(frozen=True)
class Source:
    """A real change: the commits to review in an upstream repository."""

    repo: str  # https://github.com/<owner>/<name>
    licence: str
    base: str
    head: str
    change: str  # the change's pull request
    fix: str  # the pull request that fixed its bug, or "" for a case with no known defect


@dataclass(frozen=True)
class Case:
    id: str
    kind: str
    category: str
    issue: str
    patch: str  # empty when the case has a source
    bug: Bug | None
    source: Source | None = None

    @property
    def seeded(self) -> bool:
        return self.kind == "seeded"


@dataclass(frozen=True)
class EvalSet:
    root: Path
    project: Path | None  # None for a set of real changes
    cases: tuple[Case, ...]
    reviewer_config: str | None = None  # <set>/reviewer.toml, for a set of real changes

    def select(self, ids: Sequence[str]) -> tuple[Case, ...]:
        if not ids:
            return self.cases
        known = {case.id: case for case in self.cases}
        unknown = [i for i in ids if i not in known]
        if unknown:
            raise CaseError(f"unknown case(s): {', '.join(unknown)}")
        return tuple(known[i] for i in ids)


def _text(data: dict[str, Any], key: str, where: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CaseError(f"{where}: {key} must be a non-empty string")
    return value.strip()


def _bug(value: object, where: str) -> Bug:
    if not isinstance(value, dict):
        raise CaseError(f"{where}: [bug] must be a table")
    data = cast(dict[str, Any], value)
    if set(data) != BUG_KEYS:
        raise CaseError(f"{where}: [bug] needs exactly {sorted(BUG_KEYS)}")
    lines = data["lines"]
    if (
        not isinstance(lines, list)
        or len(cast(list[object], lines)) != 2
        or not all(type(n) is int for n in cast(list[object], lines))
    ):
        raise CaseError(f"{where}: bug.lines must be [first, last]")
    first, last = cast(list[int], lines)
    if not 1 <= first <= last:
        raise CaseError(f"{where}: bug.lines must satisfy 1 <= first <= last")
    return Bug(_text(data, "path", where), first, last, _text(data, "description", where))


def _source(value: object, where: str) -> Source:
    if not isinstance(value, dict):
        raise CaseError(f"{where}: [source] must be a table")
    data = cast(dict[str, Any], value)
    if set(data) != SOURCE_KEYS:
        raise CaseError(f"{where}: [source] needs exactly {sorted(SOURCE_KEYS)}")
    if not all(isinstance(v, str) for v in data.values()):
        raise CaseError(f"{where}: every [source] value must be a string")
    if not GITHUB.fullmatch(data["repo"]):
        raise CaseError(f"{where}: source.repo must be https://github.com/<owner>/<name>")
    for key in ("base", "head"):
        if not SHA.fullmatch(data[key]):
            raise CaseError(f"{where}: source.{key} must be a full commit id")
    for key in ("change", "fix"):
        if data[key] and not data[key].startswith(data["repo"] + "/pull/"):
            raise CaseError(f"{where}: source.{key} must be a pull request of source.repo")
    if not data["change"]:
        raise CaseError(f"{where}: source.change must be a pull request of source.repo")
    return Source(
        repo=data["repo"],
        licence=_text(data, "licence", where),
        base=data["base"],
        head=data["head"],
        change=data["change"],
        fix=data["fix"],
    )


def parse_case(case_id: str, text: str, patch: str) -> Case:
    where = f"case {case_id}"
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise CaseError(f"{where}: {error}") from None
    if set(data) - {"bug", "source"} != CASE_KEYS:
        raise CaseError(
            f"{where}: needs exactly {sorted(CASE_KEYS)}, an optional [bug] and an optional [source]"
        )
    if data["id"] != case_id:
        raise CaseError(f"{where}: id must match the directory name")
    kind = _text(data, "kind", where)
    if kind not in KINDS:
        raise CaseError(f"{where}: kind must be one of {KINDS}")
    if (kind == "seeded") != ("bug" in data):
        raise CaseError(f"{where}: a seeded case has a [bug], a clean one has none")
    source = _source(data["source"], where) if "source" in data else None
    if source is None and not patch.strip():
        raise CaseError(f"{where}: change.patch is empty")
    if source is not None and patch:
        raise CaseError(f"{where}: a case with a [source] has no change.patch")
    if source is not None and (kind == "seeded") != bool(source.fix):
        raise CaseError(f"{where}: a seeded real case names its fix, one with no known defect none")
    return Case(
        id=case_id,
        kind=kind,
        category=_text(data, "category", where),
        issue=_text(data, "issue", where),
        patch=patch,
        bug=_bug(data["bug"], where) if "bug" in data else None,
        source=source,
    )


def load_set(root: Path) -> EvalSet:
    project, cases_dir, config = root / "project", root / "cases", root / "reviewer.toml"
    if not cases_dir.is_dir():
        raise CaseError(f"{root} needs cases/")
    real = not project.is_dir()
    if real and not config.is_file():
        raise CaseError(f"{root} needs project/, or reviewer.toml for a set of real changes")
    cases: list[Case] = []
    for folder in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
        toml, patch = folder / "case.toml", folder / "change.patch"
        if not toml.is_file() or (not real and not patch.is_file()):
            raise CaseError(f"case {folder.name}: needs case.toml and change.patch")
        text = patch.read_text(encoding="utf-8") if patch.is_file() else ""
        case = parse_case(folder.name, toml.read_text(encoding="utf-8"), text)
        if real != (case.source is not None):
            raise CaseError(f"case {folder.name}: a set has a project or [source] cases, not both")
        cases.append(case)
    if not cases:
        raise CaseError(f"{cases_dir} holds no cases")
    if real:
        return EvalSet(root, None, tuple(cases), config.read_text(encoding="utf-8"))
    return EvalSet(root, project, tuple(cases))
