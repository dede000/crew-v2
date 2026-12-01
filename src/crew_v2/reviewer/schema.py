"""The model's only output: a structured review (0007).

The JSON Schema goes to the SDK as the output format; parse_review checks the
result again in code and caps every text field, since the posting job (step 3)
must not trust the model's output either.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

SEVERITIES = ("must_fix", "should_fix", "note")
DONE_WHEN = ("yes", "no", "unclear", "no_issue")
MAX_FINDINGS = 50
LIMITS = {"summary": 2000, "reason": 1000, "path": 300, "title": 120, "body": 1500, "rule": 300}

_FINDING: dict[str, Any] = {
    "type": "object",
    "properties": {
        "path": {"type": "string"},
        "line": {"type": ["integer", "null"]},
        "severity": {"type": "string", "enum": list(SEVERITIES)},
        "title": {"type": "string"},
        "body": {"type": "string"},
        "rule": {"type": ["string", "null"]},
    },
    "required": ["path", "line", "severity", "title", "body", "rule"],
    "additionalProperties": False,
}

FINDINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "done_when": {
            "type": "object",
            "properties": {
                "met": {"type": "string", "enum": list(DONE_WHEN)},
                "reason": {"type": "string"},
            },
            "required": ["met", "reason"],
            "additionalProperties": False,
        },
        "findings": {"type": "array", "items": _FINDING},
    },
    "required": ["summary", "done_when", "findings"],
    "additionalProperties": False,
}


class SchemaError(ValueError):
    """The output does not match the schema."""


@dataclass(frozen=True)
class Finding:
    path: str
    line: int | None
    severity: str
    title: str
    body: str
    rule: str | None

    @property
    def must_fix(self) -> bool:
        return self.severity == "must_fix"


@dataclass(frozen=True)
class Review:
    summary: str
    done_when: str
    done_when_reason: str
    findings: tuple[Finding, ...]

    @property
    def blocks(self) -> bool:
        """The verdict, decided in code: only must-fix findings block (0008)."""
        return any(f.must_fix for f in self.findings)


def _object(value: object, where: str, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SchemaError(f"{where} must be an object")
    obj = cast(dict[str, object], value)
    if set(obj) != keys:
        raise SchemaError(f"{where} must have exactly the keys {sorted(keys)}")
    return obj


def _text(value: object, where: str, limit: int, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str):
        raise SchemaError(f"{where} must be a string")
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _required_text(value: object, where: str, limit: int) -> str:
    text = _text(value, where, limit)
    assert text is not None
    return text


def _choice(value: object, where: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise SchemaError(f"{where} must be one of {', '.join(choices)}")
    return cast(str, value)


def _finding(value: object, where: str) -> Finding:
    obj = _object(value, where, {"path", "line", "severity", "title", "body", "rule"})
    line = obj["line"]
    if line is not None and (not isinstance(line, int) or isinstance(line, bool) or line < 1):
        raise SchemaError(f"{where}.line must be a positive integer or null")
    return Finding(
        path=_required_text(obj["path"], f"{where}.path", LIMITS["path"]),
        line=line,
        severity=_choice(obj["severity"], f"{where}.severity", SEVERITIES),
        title=_required_text(obj["title"], f"{where}.title", LIMITS["title"]),
        body=_required_text(obj["body"], f"{where}.body", LIMITS["body"]),
        rule=_text(obj["rule"], f"{where}.rule", LIMITS["rule"], nullable=True),
    )


def parse_review(raw: object) -> Review:
    obj = _object(raw, "output", {"summary", "done_when", "findings"})
    done = _object(obj["done_when"], "done_when", {"met", "reason"})
    findings = obj["findings"]
    if not isinstance(findings, list):
        raise SchemaError("findings must be an array")
    items = cast(list[object], findings)
    if len(items) > MAX_FINDINGS:
        raise SchemaError(f"more than {MAX_FINDINGS} findings")
    return Review(
        summary=_required_text(obj["summary"], "summary", LIMITS["summary"]),
        done_when=_choice(done["met"], "done_when.met", DONE_WHEN),
        done_when_reason=_required_text(done["reason"], "done_when.reason", LIMITS["reason"]),
        findings=tuple(_finding(item, f"findings[{i}]") for i, item in enumerate(items)),
    )
