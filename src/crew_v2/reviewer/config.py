"""The consumer's reviewer config, read as text from the base commit (0007).

The file lives at .crew-v2/reviewer.toml in the consumer. It is read from the
base commit, never from the branch under review, so a change cannot rewrite
what judges it. Globs use pathlib's full_match: "**" spans directories, a bare
"*.lock" matches only at the top level.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, cast

CONFIG_PATH = ".crew-v2/reviewer.toml"

DEFAULT_MUST_FIX = (
    "A defect the change introduces that would ship a bug, break the build or the tests, "
    "lose or leak data, open a security hole, or leave the linked issue's 'done when' unmet."
)


class ConfigError(ValueError):
    """The config file is malformed."""


@dataclass(frozen=True)
class RuleFile:
    path: str
    applies_to: tuple[str, ...]


@dataclass(frozen=True)
class ReviewerConfig:
    instructions: tuple[str, ...] = ("AGENTS.md", "CLAUDE.md")
    rules: tuple[RuleFile, ...] = ()
    must_fix: str = DEFAULT_MUST_FIX
    protected: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    max_diff_lines: int = 1800
    read_budget: int = 60
    max_turns: int = 30


def matches(path: str, patterns: Iterable[str]) -> bool:
    """Whether a repository path matches any of the globs."""
    pure = PurePosixPath(path)
    return any(pure.full_match(pattern) for pattern in patterns)


def _strings(data: dict[str, Any], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value: object = data.get(key, default)
    if not isinstance(value, list | tuple):
        raise ConfigError(f"{key} must be a list of strings")
    items = tuple(cast(list[object] | tuple[object, ...], value))
    if not all(isinstance(item, str) for item in items):
        raise ConfigError(f"{key} must be a list of strings")
    return cast(tuple[str, ...], items)


def _int(data: dict[str, Any], key: str, default: int) -> int:
    value = data.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{key} must be a positive integer")
    return value


_KEYS = {
    "instructions",
    "rules",
    "must_fix",
    "protected",
    "excluded",
    "max_diff_lines",
    "read_budget",
    "max_turns",
}


def parse_config(text: str) -> ReviewerConfig:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"not valid TOML: {error}") from None
    unknown = sorted(set(data) - _KEYS)
    if unknown:
        raise ConfigError(f"unknown keys: {', '.join(unknown)}")
    defaults = ReviewerConfig()
    rules: list[RuleFile] = []
    raw_rules: object = data.get("rules", [])
    if not isinstance(raw_rules, list):
        raise ConfigError("rules must be an array of tables")
    for entry in cast(list[object], raw_rules):
        if not isinstance(entry, dict):
            raise ConfigError("each rule must be a table")
        table = cast(dict[str, Any], entry)
        if not isinstance(table.get("path"), str) or set(table) - {"path", "applies_to"}:
            raise ConfigError("each rule needs a path and may have applies_to")
        rules.append(RuleFile(table["path"], _strings(table, "applies_to", ("**",))))
    must_fix = data.get("must_fix", defaults.must_fix)
    if not isinstance(must_fix, str) or not must_fix.strip():
        raise ConfigError("must_fix must be a non-empty string")
    return ReviewerConfig(
        instructions=_strings(data, "instructions", defaults.instructions),
        rules=tuple(rules),
        must_fix=must_fix.strip(),
        protected=_strings(data, "protected", ()),
        excluded=_strings(data, "excluded", ()),
        max_diff_lines=_int(data, "max_diff_lines", defaults.max_diff_lines),
        read_budget=_int(data, "read_budget", defaults.read_budget),
        max_turns=_int(data, "max_turns", defaults.max_turns),
    )
