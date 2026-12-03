"""The PreToolUse guard and the tool log (0007, 0014).

The guard runs for every tool call with on_failure="block", so a crash in it
blocks the call. It allows only the reviewer's tools and their known input
keys, keeps every path inside the checkout after resolving symlinks, keeps .git
and excluded paths out, and stops the run when the read budget is spent.
Returning {} means "no objection": the permission rules still apply after it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from claude_agent_sdk import HookContext, HookInput, HookJSONOutput

from crew_v2.reviewer.config import matches

ISSUE_TOOL = "mcp__crew__get_issue"
OUTPUT_TOOL = "StructuredOutput"  # how the CLI delivers the structured result

ALLOWED_KEYS: dict[str, frozenset[str]] = {
    "Read": frozenset({"file_path", "offset", "limit", "pages"}),
    "Grep": frozenset(
        {
            "pattern",
            "path",
            "glob",
            "type",
            "output_mode",
            "-i",
            "-n",
            "-A",
            "-B",
            "-C",
            "context",
            "head_limit",
            "offset",
            "multiline",
        }
    ),
    "Glob": frozenset({"pattern", "path"}),
    ISSUE_TOOL: frozenset(),
}
PATH_KEYS = ("file_path", "path")
PATTERN_KEYS = {"Glob": "pattern", "Grep": "glob"}


@dataclass
class ToolCall:
    tool: str
    target: str
    allowed: bool
    reason: str = ""
    duration_ms: int | None = None


def _deny(reason: str) -> HookJSONOutput:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


class Guard:
    def __init__(self, root: Path, excluded: tuple[str, ...], read_budget: int) -> None:
        self.root = Path(os.path.realpath(root))
        self.given_root = Path(os.path.abspath(root))
        self.excluded = excluded
        self.read_budget = read_budget
        self.reads = 0
        self.budget_hit = False
        self.calls: dict[str, ToolCall] = {}

    # -- the decision, kept free of SDK types so it is easy to test ----------

    def check(self, tool: str, args: Mapping[str, Any]) -> str | None:
        """Why the call is refused, or None when the guard has no objection."""
        if tool == OUTPUT_TOOL:
            return None
        if tool not in ALLOWED_KEYS:
            return f"{tool} is not available to the reviewer"
        unknown = sorted(set(args) - ALLOWED_KEYS[tool])
        if unknown:
            return f"unexpected input for {tool}: {', '.join(unknown)}"
        for key in PATH_KEYS:
            if key in args and args[key] is not None:
                problem = self._path_problem(args[key])
                if problem:
                    return problem
        pattern_key = PATTERN_KEYS.get(tool)
        if pattern_key and args.get(pattern_key) is not None:
            problem = _pattern_problem(args[pattern_key])
            if problem:
                return problem
        return None

    def _path_problem(self, raw: object) -> str | None:
        if not isinstance(raw, str) or not raw:
            return "a path must be a non-empty string"
        if _home_form(raw):  # the CLI's tools may expand it to the runner's home
            return "the path is outside the checkout"
        path = Path(raw)
        if not path.is_absolute():
            path = self.root / path
        real = Path(os.path.realpath(path))
        if not real.is_relative_to(self.root):
            return "the path is outside the checkout"
        relative = real.relative_to(self.root)
        if any(part.lower() == ".git" for part in relative.parts):
            return ".git is not part of the review"
        if relative.parts and matches(relative.as_posix(), self.excluded):
            return "the path is excluded from the review"
        return None

    def _target(self, tool: str, args: Mapping[str, Any]) -> str:
        """What the call aimed at, for the public record: a checkout-relative path.

        A path, absolute or relative, is normalised against the checkout: inside
        it loses the checkout prefix, outside it is recorded only as being
        outside (0019).
        """
        for key in ("file_path", "path", "pattern", "glob"):
            value = args.get(key)
            if not isinstance(value, str) or (tool == "Grep" and key == "pattern"):
                continue  # a Grep regex is search text, not a target: not published
            if key in PATH_KEYS:
                return self._relative(value)[:200]
            if key == PATTERN_KEYS.get(tool) and _pattern_problem(value):
                return OUTSIDE  # an absolute, ~ or .. pattern: refused, and not published
            return value[:200]
        return "." if tool == "Grep" else ""  # a Grep with no path searches the checkout

    def _relative(self, raw: str) -> str:
        if _home_form(raw):
            return OUTSIDE
        # normpath folds ".." first: a path that climbs out is outside, however it is spelled.
        path = Path(os.path.normpath(self.given_root / raw))
        for root in (self.given_root, self.root):
            if path == root:
                return "."
            if path.is_relative_to(root):
                return path.relative_to(root).as_posix()
        return OUTSIDE

    # -- the SDK hooks --------------------------------------------------------

    async def pre_tool_use(
        self, hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] != "PreToolUse":
            return {}
        tool = hook_input["tool_name"]
        args = hook_input["tool_input"]
        call = ToolCall(tool, self._target(tool, args), allowed=False)
        self.calls[tool_use_id or f"call-{len(self.calls)}"] = call
        reason = self.check(tool, args)
        if reason:
            call.reason = reason
            return _deny(reason)
        if tool != OUTPUT_TOOL:
            if self.reads >= self.read_budget:
                self.budget_hit = True
                call.reason = "read budget spent"
                # Refuse this call and end the run: no verdict without the reads (0007).
                return {
                    "continue_": False,
                    "stopReason": "read budget spent",
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "read budget spent",
                    },
                }
            self.reads += 1
        call.allowed = True
        return {}

    async def post_tool_use(
        self, hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] == "PostToolUse" and tool_use_id in self.calls:
            self.calls[tool_use_id].duration_ms = hook_input.get("duration_ms")
        return {}

    def log(self) -> list[dict[str, Any]]:
        return [
            {
                "tool": c.tool,
                "target": c.target,
                "allowed": c.allowed,
                "reason": c.reason,
                "duration_ms": c.duration_ms,
            }
            for c in self.calls.values()
        ]


OUTSIDE = "<outside the checkout>"


def _home_form(raw: str) -> bool:
    """~, ~/..., ~user and ~user/...: what a shell expands.

    A first part with a dot (~notes.md) is read as a file name, so ~first.last/...
    is not caught; the realpath check still keeps the read inside the checkout.
    """
    if raw == "~" or raw.startswith("~/"):
        return True
    return raw.startswith("~") and "." not in raw.split("/", 1)[0]


def _pattern_problem(raw: object) -> str | None:
    if not isinstance(raw, str):
        return "a pattern must be a string"
    if raw.startswith(("/", "~")) or ".." in raw.replace("\\", "/").split("/"):
        return "the pattern reaches outside the checkout"
    return None
