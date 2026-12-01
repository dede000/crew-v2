"""The run record: written for every run, whatever its outcome (0009)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Outcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"  # at least one must-fix finding
    PROTECTED = "protected"  # touches a protected path: owner push required, no model call
    INCOMPLETE = "incomplete"  # a cap was hit or no valid output: no verdict, never a pass
    CANNOT_RUN = "cannot_run"  # a budget stop, an API error or a missing key
    CRASHED = "crashed"


# The three documented budget stops (0009), matched on their error text.
BUDGET_ERRORS = (
    ("credit_low", "credit balance is too low"),
    ("workspace_limit", "workspace api usage limits"),
    ("spend_limit", "enforced_spend_limit_reached"),
)


def classify_error(text: str) -> str:
    folded = text.casefold()
    for kind, needle in BUDGET_ERRORS:
        if needle in folded:
            return kind
    return "api_error"


def _strs() -> list[str]:
    return []


def _dicts() -> list[dict[str, Any]]:
    return []


@dataclass
class RunRecord:
    record_version: int = 1
    run_id: str = ""
    started_at: str = ""
    duration_ms: int = 0
    base: str = ""
    head: str = ""
    model: str = ""
    served_models: list[str] = field(default_factory=_strs)
    prompt_version: str = ""
    sdk_version: str = ""
    cli_version: str = ""
    outcome: Outcome = Outcome.CRASHED
    reason: str = ""
    error: str = ""
    protected: list[str] = field(default_factory=_strs)
    diff_lines: int = 0
    skipped_paths: list[str] = field(default_factory=_strs)
    summary: str = ""
    done_when: str = ""
    done_when_reason: str = ""
    findings: list[dict[str, Any]] = field(default_factory=_dicts)
    num_turns: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=_dicts)
    tokens: dict[str, dict[str, int]] = field(default_factory=lambda: dict[str, dict[str, int]]())
    cost_usd: float | None = None
    cost_sdk_usd: float | None = None
    priced_at_list: bool = False
    cost_notes: list[str] = field(default_factory=_strs)

    @property
    def conclusion(self) -> str:
        """The check conclusion: only a pass is a success (0008)."""
        return "success" if self.outcome is Outcome.PASS else "failure"

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=False)
