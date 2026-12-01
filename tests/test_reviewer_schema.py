from typing import Any

import pytest

from crew_v2.reviewer.schema import FINDINGS_SCHEMA, LIMITS, SchemaError, parse_review


def finding(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "path": "a.py",
        "line": 3,
        "severity": "must_fix",
        "title": "Off by one",
        "body": "The loop skips the last item.",
        "rule": None,
    }
    return {**base, **overrides}


def output(*findings: dict[str, Any]) -> dict[str, Any]:
    return {
        "summary": "One bug.",
        "done_when": {"met": "no", "reason": "the last item is lost"},
        "findings": list(findings),
    }


def test_valid_output_and_verdict() -> None:
    review = parse_review(output(finding(), finding(severity="note", line=None)))
    assert review.blocks
    assert review.done_when == "no"
    assert [f.severity for f in review.findings] == ["must_fix", "note"]
    assert not parse_review(output(finding(severity="should_fix"))).blocks
    assert not parse_review(output()).blocks


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "text",
        {"summary": "x", "findings": []},
        {**output(), "verdict": "pass"},
        output(finding(severity="blocker")),
        output(finding(line=0)),
        output(finding(line=True)),
        output(finding(line="3")),
        output(finding(path=None)),
        output({k: v for k, v in finding().items() if k != "rule"}),
        {**output(), "done_when": {"met": "maybe", "reason": ""}},
        {**output(), "findings": "none"},
        output(*[finding()] * 51),
    ],
)
def test_invalid_output_is_refused(raw: Any) -> None:
    with pytest.raises(SchemaError):
        parse_review(raw)


def test_text_is_capped() -> None:
    review = parse_review(output(finding(title="t" * 500, body="b" * 5000)))
    assert len(review.findings[0].title) == LIMITS["title"]
    assert len(review.findings[0].body) == LIMITS["body"]


def test_schema_matches_the_parser() -> None:
    assert set(FINDINGS_SCHEMA["required"]) == {"summary", "done_when", "findings"}
    assert FINDINGS_SCHEMA["additionalProperties"] is False
