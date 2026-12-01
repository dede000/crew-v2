"""An eval set on disk.

<set>/project/ is the shared base; <set>/cases/<id>/ holds case.toml and
change.patch, the head change applied to the project. See evals/public/README.md.
"""

from __future__ import annotations

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

KINDS = ("seeded", "clean")
CASE_KEYS = {"id", "kind", "category", "issue"}
BUG_KEYS = {"path", "lines", "description"}


class CaseError(ValueError):
    """A case or set that does not match the format."""


@dataclass(frozen=True)
class Bug:
    path: str
    first: int
    last: int
    description: str


@dataclass(frozen=True)
class Case:
    id: str
    kind: str
    category: str
    issue: str
    patch: str
    bug: Bug | None

    @property
    def seeded(self) -> bool:
        return self.kind == "seeded"


@dataclass(frozen=True)
class EvalSet:
    root: Path
    project: Path
    cases: tuple[Case, ...]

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


def parse_case(case_id: str, text: str, patch: str) -> Case:
    where = f"case {case_id}"
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise CaseError(f"{where}: {error}") from None
    if set(data) - {"bug"} != CASE_KEYS:
        raise CaseError(f"{where}: needs exactly {sorted(CASE_KEYS)} and an optional [bug]")
    if data["id"] != case_id:
        raise CaseError(f"{where}: id must match the directory name")
    kind = _text(data, "kind", where)
    if kind not in KINDS:
        raise CaseError(f"{where}: kind must be one of {KINDS}")
    if (kind == "seeded") != ("bug" in data):
        raise CaseError(f"{where}: a seeded case has a [bug], a clean one has none")
    if not patch.strip():
        raise CaseError(f"{where}: change.patch is empty")
    return Case(
        id=case_id,
        kind=kind,
        category=_text(data, "category", where),
        issue=_text(data, "issue", where),
        patch=patch,
        bug=_bug(data["bug"], where) if "bug" in data else None,
    )


def load_set(root: Path) -> EvalSet:
    project, cases_dir = root / "project", root / "cases"
    if not project.is_dir() or not cases_dir.is_dir():
        raise CaseError(f"{root} needs project/ and cases/")
    cases: list[Case] = []
    for folder in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
        toml, patch = folder / "case.toml", folder / "change.patch"
        if not toml.is_file() or not patch.is_file():
            raise CaseError(f"case {folder.name}: needs case.toml and change.patch")
        cases.append(
            parse_case(
                folder.name, toml.read_text(encoding="utf-8"), patch.read_text(encoding="utf-8")
            )
        )
    if not cases:
        raise CaseError(f"{cases_dir} holds no cases")
    return EvalSet(root, project, tuple(cases))
