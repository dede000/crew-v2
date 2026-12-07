"""The posting job's checks before anything is posted (0007, 0019).

The record comes from the model job as an artifact, so it is untrusted:
load_record checks every field and the verdict against the findings, and any
problem becomes a crashed record. screen then runs the privacy rules over all
the text the check would publish; a hit withholds the text but keeps the verdict.
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
import re
import unicodedata
from collections.abc import Callable, Iterator
from typing import Any, cast

from crew_v2.github.check import SHADOW_NOTE
from crew_v2.reviewer.record import MAX_LIST, RECORD_VERSION, Outcome, RunRecord
from crew_v2.reviewer.schema import SchemaError, parse_review

MAX_TEXT = 5000  # any one string field
MAX_ITEMS = MAX_LIST  # any one list field; the model job trims to it
MAX_INT = 2**53  # any whole number: larger ones overflow a float
TEXT_FIELDS = (
    "run_id",
    "started_at",
    "base",
    "head",
    "model",
    "prompt_version",
    "sdk_version",
    "cli_version",
    "reason",
    "error",
    "summary",
    "done_when",
    "done_when_reason",
)
INT_FIELDS = ("record_version", "duration_ms", "diff_lines", "num_turns")
BOOL_FIELDS = ("priced_at_list", "model_called")
COST_FIELDS = ("cost_usd", "cost_sdk_usd")
TEXT_LIST_FIELDS = ("served_models", "protected", "skipped_paths", "cost_notes")
TOOL_CALL_KEYS = {"tool": str, "target": str, "allowed": bool, "reason": str, "duration_ms": int}
# Unix runner and home paths, and Windows paths under the usual roots. A bare
# "x:\" is not enough: JSON escapes such as "Fix:\n" would match it.
# Unix roots match as cased on disk, so a route such as /users/:id is not a path;
# Windows folder names match in any case, as Windows treats them.
LOCAL_PATH_RE = re.compile(
    r"(?<![\w.~-])/(?:home|Users|tmp|private|var/folders|github|runner|root)/"
    r"|\b[A-Za-z]:\\{1,2}(?i:Users|Windows|Temp|ProgramData|Program Files|actions-runner)\b"
)
SECRET_RULE = "a value of the posting job's own credentials"
STRICT, PRIVATE = "strict", "private"
# The rules the private profile drops: on a private repository its own addresses,
# hosts and e-mails are expected in a review and would withhold most verdicts.
# Secret shapes, the job's own secrets and local paths still withhold (0020).
# Exact names, so a renamed rule is kept rather than dropped.
PRIVATE_DROPS = frozenset(
    {
        "e-mail address outside the allowed domains",
        "IP address outside the documentation ranges",
        "local hostname",
    }
)
SCANNER_MISSING = "the privacy scanner could not be loaded"


class RecordError(ValueError):
    """The record is not one the model job could have written. The text names fields only."""


def _text(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise RecordError(f"{where} must be a string")
    return value[:MAX_TEXT]


def _int(value: object, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_INT:
        raise RecordError(f"{where} must be a whole number from 0 to 2**53")
    return value


def _list(value: object, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise RecordError(f"{where} must be a list")
    items = cast(list[Any], value)
    if len(items) > MAX_ITEMS:
        raise RecordError(f"{where} is too long")
    return items


def _tool_call(value: object, where: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(cast(dict[str, Any], value)) != set(TOOL_CALL_KEYS):
        raise RecordError(f"{where} must have exactly the keys {sorted(TOOL_CALL_KEYS)}")
    call = cast(dict[str, Any], value)
    out: dict[str, Any] = {}
    for key, kind in TOOL_CALL_KEYS.items():
        item = call[key]
        if key == "duration_ms" and item is None:
            out[key] = None
        elif kind is str:
            out[key] = _text(item, f"{where}.{key}")[:300]
        elif kind is bool:
            if not isinstance(item, bool):
                raise RecordError(f"{where}.{key} must be a boolean")
            out[key] = item
        else:
            out[key] = _int(item, f"{where}.{key}")
    return out


def _tokens(value: object) -> dict[str, dict[str, int]]:
    if not isinstance(value, dict):
        raise RecordError("tokens must be an object")
    out: dict[str, dict[str, int]] = {}
    for model, counts in cast(dict[str, Any], value).items():
        if not isinstance(counts, dict):
            raise RecordError("tokens must map models to counts")
        typed = cast(dict[str, Any], counts)
        out[model[:200]] = {str(k)[:100]: _int(v, "tokens") for k, v in typed.items()}
    return out


def _cost(value: object, where: str) -> float | None:
    if value is None:
        return None
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or (isinstance(value, int) and value > MAX_INT)
        or not math.isfinite(value)
        or value < 0
    ):
        raise RecordError(f"{where} must be a non-negative finite number or null")
    return float(value)


def load_record(text: str, head_sha: str) -> RunRecord:
    """A RunRecord built only from checked fields, for the commit being posted."""
    try:
        raw = json.loads(text)
    except ValueError:
        raise RecordError("the record is not JSON") from None
    if not isinstance(raw, dict):
        raise RecordError("the record must be an object")
    data = cast(dict[str, Any], raw)
    known = {f.name for f in dataclasses.fields(RunRecord)}
    if set(data) != known:
        raise RecordError("the record's keys do not match this version")
    record = RunRecord()
    for name in TEXT_FIELDS:
        setattr(record, name, _text(data[name], name))
    for name in INT_FIELDS:
        setattr(record, name, _int(data[name], name))
    for name in BOOL_FIELDS:
        if not isinstance(data[name], bool):
            raise RecordError(f"{name} must be a boolean")
        setattr(record, name, data[name])
    for name in COST_FIELDS:
        setattr(record, name, _cost(data[name], name))
    for name in TEXT_LIST_FIELDS:
        items = _list(data[name], name)
        setattr(record, name, [_text(item, name)[:500] for item in items])
    record.tool_calls = [
        _tool_call(c, "tool_calls") for c in _list(data["tool_calls"], "tool_calls")
    ]
    record.tokens = _tokens(data["tokens"])
    try:
        record.outcome = Outcome(data["outcome"])
    except ValueError:
        raise RecordError("outcome is not a known outcome") from None
    if record.record_version != RECORD_VERSION:
        raise RecordError(f"record_version is not {RECORD_VERSION}")
    if record.head != head_sha:
        raise RecordError("the record is for another commit")
    _check_review(record, data["findings"])
    return record


def _check_review(record: RunRecord, findings: object) -> None:
    """The model's output passes the schema again, and the verdict matches it (0007).

    A pass or fail is the model's verdict, so it needs a model run and a full
    review; the one pass without them is a change with nothing to review. A
    protected outcome names its paths and never called the model.
    """
    findings = _list(findings, "findings")
    empty = not (record.summary or record.done_when or record.done_when_reason or findings)
    if record.outcome is Outcome.PROTECTED and (not record.protected or record.model_called):
        raise RecordError("a protected outcome without protected paths, or with a model run")
    if record.outcome in (Outcome.PASS, Outcome.FAIL) and not record.model_called:
        if record.outcome is Outcome.PASS and record.reason == NOTHING_TO_REVIEW and empty:
            record.findings = []
            return
        raise RecordError("a verdict without a model run")
    if record.outcome in (Outcome.PASS, Outcome.FAIL) or not empty:
        try:
            review = parse_review(
                {
                    "summary": record.summary,
                    "done_when": {"met": record.done_when, "reason": record.done_when_reason},
                    "findings": findings,
                }
            )
        except SchemaError:
            raise RecordError("the findings do not match the schema") from None
        record.findings = [dataclasses.asdict(f) for f in review.findings]
        blocks = review.blocks
    else:
        record.findings = []
        blocks = False
    if record.outcome is Outcome.FAIL and not blocks:
        raise RecordError("a fail without a must-fix finding")
    if record.outcome is not Outcome.FAIL and blocks:
        raise RecordError("a must-fix finding without a fail")


NOTHING_TO_REVIEW = "no reviewable changes"


def invalid_record(head_sha: str, reason: str, why: str) -> RunRecord:
    return RunRecord(outcome=Outcome.CRASHED, reason=reason, error=why, head=head_sha)


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in cast(dict[str, Any], value).values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in cast(list[Any], value):
            yield from _strings(item)


Scanner = Callable[[str], list[str]]


def load_scanner(profile: str = STRICT) -> Scanner | None:
    """The generic rules of scripts/privacy_check.py, imported from main's checkout.

    The private profile, for a private repository only, leaves out PRIVATE_DROPS.
    """
    if profile not in (STRICT, PRIVATE):
        raise ValueError(f"unknown screening profile: {profile}")
    try:
        import privacy_check
    except ImportError:
        return None
    terms = privacy_check.Terms((), None)  # no private terms: they stay in privacy-main

    def scan(text: str) -> list[str]:
        rules = [finding.rule for finding in privacy_check.scan_text("output", text, terms)]
        return rules if profile == STRICT else [r for r in rules if r not in PRIVATE_DROPS]

    return scan


def screen(
    payload: dict[str, Any],
    secrets: list[str],
    scanner: Scanner | None,
    record: RunRecord | None = None,
) -> list[str]:
    """The rule names the output would break; empty when it may be posted.

    The payload is screened as posted, and the record's own strings before any
    escaping: the summary writes "@" as an entity that GitHub renders back, and
    the record's JSON in the text can be cut to fit.
    """
    if scanner is None:
        return [SCANNER_MISSING]
    rules: set[str] = set()
    values = [s for s in secrets if len(s) >= 8]
    raw = list(_strings(dataclasses.asdict(record))) if record is not None else []
    texts = [*_strings(payload.get("output")), *raw]
    # GitHub renders entities, so "&#64;" shows as "@", and format characters (zero-width
    # spaces and joiners, soft hyphens, byte-order marks) are not seen: scan the text as
    # a reader sees it too.
    seen = [_as_seen(text) for text in texts]
    texts += [text for text, raw_text in zip(seen, texts, strict=True) if text != raw_text]
    for text in texts:
        rules.update(scanner(text))
        if LOCAL_PATH_RE.search(text):
            rules.add("a local file path")
        if any(value in text for value in values):
            rules.add(SECRET_RULE)
    return sorted(rules)


def _as_seen(text: str) -> str:
    return "".join(c for c in html.unescape(text) if unicodedata.category(c) != "Cf")


def withhold(payload: dict[str, Any], record: RunRecord, rules: list[str]) -> dict[str, Any]:
    """The same verdict and conclusion, with none of the record's text."""
    verdict = record.outcome.value.replace("_", " ")
    return {
        **payload,
        "output": {
            "title": f"{verdict}: output withheld",
            "summary": (
                f"**Verdict: {verdict}**\n\n{SHADOW_NOTE}\n\n"
                f"Output withheld by the privacy check: {'; '.join(rules)}. "
                "The text is not kept: the raw record is deleted once the check is posted."
            ),
        },
    }
