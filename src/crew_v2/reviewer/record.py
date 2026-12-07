"""The run record: written for every run, whatever its outcome (0009)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from enum import Enum, StrEnum
from typing import Any, cast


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


# What settle() records when the API refuses a run: classify_error's answers.
REFUSAL_REASONS = frozenset({"api_error", *(kind for kind, _ in BUDGET_ERRORS)})
# The model name the CLI gives its own stand-in reply for an API error.
SYNTHETIC_MODEL = "<synthetic>"


MAX_LIST = 500  # any one list field; the posting job refuses longer ones
# 2: the shadow check's records (model_called, checkout-relative paths, trimmed lists);
# the 2026-12-02 eval records are version 1.
RECORD_VERSION = 2


def _strs() -> list[str]:
    return []


def _dicts() -> list[dict[str, Any]]:
    return []


@dataclass
class RunRecord:
    record_version: int = RECORD_VERSION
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
    # The model was started and may have charged: the run counts as a round and a
    # daily run (0008). False for a run the API refused before any token (0019).
    model_called: bool = False

    @property
    def conclusion(self) -> str:
        """The check conclusion: only a pass is a success (0008)."""
        return "success" if self.outcome is Outcome.PASS else "failure"

    @property
    def spent_nothing(self) -> bool:
        """No tokens, both the recomputed and the SDK's cost known and $0, no real model.

        The recomputed cost comes from the token counts, so the SDK's own figure is
        what shows a charge the counts miss. A refused run still lists the CLI's
        stand-in reply as a served model; any other model answered.
        """
        return (
            not self.tokens
            and self.cost_usd == 0
            and self.cost_sdk_usd == 0
            and set(self.served_models) <= {SYNTHETIC_MODEL}
        )

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=False)

    def scrub(self, roots: list[tuple[str, str]]) -> None:
        """Replace each (prefix, stand-in) in every text field.

        The check output is public, so a record carries paths relative to the
        checkout, never the runner's temporary directory (0019).
        """

        def replace(text: str) -> str:
            for prefix, stand_in in roots:
                text = text.replace(prefix, stand_in)
            return text

        self._rewrite(replace)

    def redact(self, secret: str, stand_in: str = "[redacted]") -> None:
        """Remove a secret from every text field, also a start of it cut off by a length cap."""
        if len(secret) >= MIN_SECRET:
            self._rewrite(lambda text: _without(text, secret, stand_in))

    def trim_lists(self, limit: int = MAX_LIST) -> None:
        """Keep every list within the posting job's limit, saying how much was left out."""
        for name, value in vars(self).items():
            items = cast(list[Any], value) if isinstance(value, list) else None
            if items is None or len(items) <= limit:
                continue
            left_out = len(items) - (limit - 1)
            if name == "tool_calls":
                note: Any = {
                    "tool": "(left out)",
                    "target": f"{left_out} more tool calls",
                    "allowed": False,
                    "reason": "",
                    "duration_ms": 0,
                }
            else:
                note = f"{left_out} more left out"
            setattr(self, name, [*items[: limit - 1], note])

    def _rewrite(self, change: Callable[[str], str]) -> None:
        for name, value in vars(self).items():
            setattr(self, name, _rewritten(value, change))


MIN_SECRET = 8
# A cut-off start of a key is trimmed only this long: every Anthropic key begins
# with the same public 13 characters, which harmless text may end with.
MIN_CUT = 20


def _without(text: str, secret: str, stand_in: str) -> str:
    text = text.replace(secret, stand_in)
    tail = text.removesuffix("…")  # a length cap may have marked its cut
    for size in range(len(secret) - 1, MIN_CUT - 1, -1):
        if tail.endswith(secret[:size]):
            return tail[:-size] + stand_in
    return text


def _rewritten(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, Enum):  # Outcome is a StrEnum: keep the member
        return value
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [_rewritten(item, change) for item in cast(list[Any], value)]
    if isinstance(value, dict):
        items = cast(dict[str, Any], value).items()
        return {key: _rewritten(item, change) for key, item in items}
    return value
