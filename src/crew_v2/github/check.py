"""A run record becomes a check run (0008, 0019).

The check is named `crew-v2 review` and sits on the head commit. Only a pass is a
success; every other outcome is a failure, never neutral, because neutral
counts as passing once the check is required (0008). The output is public.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from crew_v2.reviewer.record import Outcome, RunRecord

CHECK_NAME = "crew-v2 review"
MAX_TEXT = 65_535  # GitHub's limit for a check run's summary and text
MAX_ANNOTATIONS = 50  # per request
MAX_TITLE = 200
EXTERNAL_ID_PREFIX = "crew-v2"
VERDICTS = frozenset({Outcome.PASS, Outcome.FAIL, Outcome.PROTECTED, Outcome.INCOMPLETE})
OWNER_NOTE = "This pull request goes to the owner: no further automatic reviews."
SHADOW_NOTE = "Shadow mode: nothing requires this check yet (0008)."
LEVELS = {"must_fix": "failure", "should_fix": "warning", "note": "notice"}
MAX_ROUNDS = 3  # model runs per pull request (0009)
MAX_DAILY = 10  # model runs a day on this repository


@dataclass(frozen=True)
class Caps:
    """The caps a workflow passes to the gate and the posting job; the defaults are ours."""

    max_rounds: int = MAX_ROUNDS
    max_daily: int = MAX_DAILY


# Filled in with the caps the workflow passed, so the check shows the real numbers.
CAP_REASONS = {
    "round_cap": "{max_rounds} rounds of review already ran on this pull request",
    "too_many_commits": "the pull request has more commits than the gate can count",
    "daily_cap": (
        "the daily cap of {max_daily} review runs is reached; "
        "add the re-review label again tomorrow (UTC)"
    ),
}
# The gate said no for a reason the owner can clear: the re-review label tries again.
RETRY_REASONS = {
    "gate_error": "the gate could not read GitHub; add the re-review label again",
    "stale_gate": "a re-run of failed jobs skips the gate; re-run all jobs or add the label again",
    "old_run": "a run from an earlier day cannot be re-run; add the re-review label again",
}
REASONS = {**CAP_REASONS, **RETRY_REASONS}
# Reasons a model job's record gives that need a word of explanation.
RUN_REASONS = {
    "head_in_base": (
        "the head commit is already in the base branch, so there is no change left to review"
    ),
}


def reason_text(reason: str, caps: Caps | None = None) -> str:
    """What a reason means, with the caps' real numbers; an unknown reason as it is."""
    template = REASONS.get(reason) or RUN_REASONS.get(reason)
    if template is None:
        return reason
    caps = caps or Caps()
    return template.format(max_rounds=caps.max_rounds, max_daily=caps.max_daily)


# Markdown that could render as HTML, a mention or a table break; "&" first, so
# text written as an entity (&#64;) shows as typed and is not rendered.
CELL_ESCAPES = (
    ("\\", "\\\\"),
    # Markdown punctuation, so links, images and emphasis stay text.
    ("[", "\\["),
    ("]", "\\]"),
    ("(", "\\("),
    (")", "\\)"),
    ("!", "\\!"),
    ("*", "\\*"),
    ("_", "\\_"),
    ("`", "\\`"),
    ("#", "\\#"),
    ("~", "\\~"),
    ("&", "&amp;"),
    ("|", "\\|"),
    ("<", "&lt;"),
    (">", "&gt;"),
    ("@", "@\u200b"),  # GitHub decodes &#64; before it finds mentions
)


def external_id(record: RunRecord, run_id: int, model_attempt: int) -> str:
    """Marks the outcome, whether the model ran, and which model run, for the gate.

    The workflow run id and the model job's attempt name one model run: a
    re-run of the posting job alone posts the same pair again and is counted
    once, a re-run that runs the model again is a new pair (0019).
    """
    ran = "model" if record.model_called else "nomodel"
    return f"{EXTERNAL_ID_PREFIX}:{record.outcome.value}:{ran}:{run_id}:{model_attempt}"


def parse_external_id(value: str | None) -> tuple[Outcome, bool, int, int] | None:
    """(outcome, model ran, run id, model attempt) from an id this module wrote, else None."""
    parts = (value or "").split(":")
    if (
        len(parts) != 5
        or parts[0] != EXTERNAL_ID_PREFIX
        or parts[2] not in ("model", "nomodel")
        or not (parts[3].isdigit() and parts[4].isdigit())
    ):
        return None
    try:
        return Outcome(parts[1]), parts[2] == "model", int(parts[3]), int(parts[4])
    except ValueError:
        return None


def _cap(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _cell(value: object) -> str:
    """One line of inert text: no HTML, mention, link, image, emphasis or table break."""
    text = " ".join(str(value).split())
    for char, escaped in CELL_ESCAPES:
        text = text.replace(char, escaped)
    return AUTOLINK_RE.sub(lambda m: m.group(0) + ZERO_WIDTH, text)


# GitHub links a bare "scheme://" or "www." by itself; a zero-width space between
# the parts keeps the text as typed and the link dead.
ZERO_WIDTH = "\u200b"
AUTOLINK_RE = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]*:(?=//)|www(?=\.))")


def title(record: RunRecord) -> str:
    text = record.outcome.value.replace("_", " ")
    if record.reason:
        text += f": {record.reason}"
    if record.findings:
        must = sum(1 for f in record.findings if f.get("severity") == "must_fix")
        text += f" ({len(record.findings)} findings, {must} must-fix)"
    return _cap(" ".join(text.split()), MAX_TITLE)


def _place(finding: dict[str, Any]) -> str:
    line = finding.get("line")
    return f"{finding.get('path', '')}:{line}" if line else str(finding.get("path", ""))


def summary(record: RunRecord, caps: Caps | None = None) -> str:
    verdict = record.outcome.value.replace("_", " ")
    head = f"**Verdict: {verdict}**"
    if record.reason:
        head += f" ({_cell(reason_text(record.reason, caps))})"
    lines = [head, "", SHADOW_NOTE]
    if record.outcome is Outcome.INCOMPLETE or record.reason in ("round_cap", "too_many_commits"):
        lines += ["", OWNER_NOTE]
    if record.protected:
        lines += ["", "Protected paths touched, so the owner pushes this change:"]
        lines += [f"- {_cell(path)}" for path in record.protected[:20]]
    if record.summary:
        lines += ["", "**Summary.** " + _cell(record.summary)]
    if record.done_when:
        lines += ["", f"**Done when:** {_cell(record.done_when)}. {_cell(record.done_when_reason)}"]
    if record.findings:
        lines += ["", "| Severity | Where | Finding |", "|---|---|---|"]
        lines += [
            f"| {_cell(f.get('severity', ''))} | {_cell(_place(f))} | {_cell(f.get('title', ''))} |"
            for f in record.findings
        ]
    lines += ["", _facts(record)]
    return _cap("\n".join(lines), MAX_TEXT)


def _facts(record: RunRecord) -> str:
    if record.cost_usd is None:
        cost = "unknown"
    else:
        cost = "$" + f"{record.cost_usd:.4f}"
        if not record.priced_at_list:
            cost += " (not at list price)"
    served = ", ".join(record.served_models) or "none"
    return (
        f"Model {_cell(record.model or 'none')} (served: {_cell(served)}); "
        f"prompt {_cell(record.prompt_version)}; SDK {_cell(record.sdk_version)}; "
        f"CLI {_cell(record.cli_version)}. Cost {cost}; {record.num_turns} turns; "
        f"{record.duration_ms / 1000:.0f} s. Run {_cell(record.run_id)}."
    )


def text(record: RunRecord) -> str:
    """The record as JSON, cut to fit: the tool calls go first, then the tail."""
    fence_open, fence_close = "```json\n", "\n```"
    room = MAX_TEXT - len(fence_open) - len(fence_close)
    data = asdict(record)
    body = _fenced_json(data)
    if len(body) > room:
        data["tool_calls"] = f"{len(record.tool_calls)} tool calls left out to fit"
        body = _fenced_json(data)
    if len(body) > room:
        note = "\n... cut to fit GitHub's limit"
        body = body[: room - len(note)] + note
    return fence_open + body + fence_close


def _fenced_json(data: dict[str, Any]) -> str:
    """JSON with no backtick in it, so nothing in the record can close the fence.

    A backtick only occurs inside a JSON string, where its unicode escape is the
    same character.
    """
    return json.dumps(data, indent=2).replace("`", "\\u0060")


def _relative(path: object) -> bool:
    if not isinstance(path, str) or not path or path.startswith(("/", "\\")) or ":" in path:
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def line_annotations(record: RunRecord) -> list[dict[str, Any]]:
    """Findings that name a line on a plain repository path, at most 50."""
    out: list[dict[str, Any]] = []
    for finding in record.findings:
        line, path = finding.get("line"), finding.get("path")
        if not isinstance(line, int) or isinstance(line, bool) or line < 1 or not _relative(path):
            continue
        out.append(
            {
                "path": path,
                "start_line": line,
                "end_line": line,
                "annotation_level": LEVELS.get(str(finding.get("severity")), "notice"),
                "title": _cap(" ".join(str(finding.get("title", "")).split()), 255),
                "message": _cap(str(finding.get("body", "")) or "(no text)", 4000),
            }
        )
        if len(out) == MAX_ANNOTATIONS:
            break
    return out


def check_run(
    record: RunRecord,
    head_sha: str,
    run_id: int,
    model_attempt: int = 0,
    caps: Caps | None = None,
) -> dict[str, Any]:
    """The body of POST /repos/{owner}/{repo}/check-runs."""
    return {
        "name": CHECK_NAME,
        "head_sha": head_sha,
        "status": "completed",
        "conclusion": record.conclusion,
        "external_id": external_id(record, run_id, model_attempt),
        "output": {
            "title": title(record),
            "summary": summary(record, caps),
            "text": text(record),
            "annotations": line_annotations(record),
        },
    }
