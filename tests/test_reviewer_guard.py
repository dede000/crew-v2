import asyncio
import os
from pathlib import Path
from typing import Any, cast

import pytest
from claude_agent_sdk import HookContext, HookInput

from crew_v2.reviewer.guard import ISSUE_TOOL, OUTPUT_TOOL, Guard


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    root = tmp_path / "checkout"
    (root / "src").mkdir(parents=True)
    (root / "src/a.py").write_text("x = 1\n")
    (root / ".git").mkdir()
    (root / "uv.lock").write_text("lock\n")
    (tmp_path / "secret.txt").write_text("secret")
    (root / "file-link").symlink_to(tmp_path / "secret.txt")
    (root / "dir-link").symlink_to(tmp_path)
    return root


@pytest.fixture
def guard(checkout: Path) -> Guard:
    return Guard(checkout, excluded=("uv.lock",), read_budget=3)


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Read", {"file_path": "src/a.py"}),
        ("Read", {"file_path": "~notes.md"}),  # a file name, not the home directory
        ("Read", {"file_path": "/CHECKOUT/src/a.py", "offset": 1, "limit": 5}),
        ("Grep", {"pattern": "x", "path": None}),
        ("Grep", {"pattern": "x", "glob": "**/*.py", "-n": True}),
        ("Glob", {"pattern": "src/**/*.py"}),
        (ISSUE_TOOL, {}),
        (OUTPUT_TOOL, {"summary": "anything goes here; the schema is checked after"}),
    ],
)
def test_allowed(guard: Guard, checkout: Path, tool: str, args: dict[str, Any]) -> None:
    args = {
        k: v.replace("/CHECKOUT", str(checkout)) if isinstance(v, str) else v
        for k, v in args.items()
    }
    assert guard.check(tool, args) is None


@pytest.mark.parametrize(
    ("tool", "args", "reason"),
    [
        ("Bash", {"command": "cat /etc/passwd"}, "not available"),
        ("WebFetch", {"url": "https://example.com"}, "not available"),
        ("Write", {"file_path": "a", "content": "b"}, "not available"),
        ("mcp__other__tool", {}, "not available"),
        ("Read", {"file_path": "src/a.py", "extra": 1}, "unexpected input"),
        ("Read", {"file_path": "../secret.txt"}, "outside the checkout"),
        ("Read", {"file_path": "/etc/passwd"}, "outside the checkout"),
        ("Read", {"file_path": "~/.bashrc"}, "outside the checkout"),
        ("Read", {"file_path": "~runner/.bashrc"}, "outside the checkout"),
        ("Read", {"file_path": "~"}, "outside the checkout"),
        ("Read", {"file_path": "~runner"}, "outside the checkout"),
        ("Read", {"file_path": "file-link"}, "outside the checkout"),
        ("Read", {"file_path": "dir-link/secret.txt"}, "outside the checkout"),
        ("Grep", {"pattern": "x", "path": "dir-link"}, "outside the checkout"),
        ("Read", {"file_path": ".git/config"}, ".git"),
        ("Read", {"file_path": ".GIT/config"}, ".git"),
        ("Read", {"file_path": "uv.lock"}, "excluded"),
        ("Read", {"file_path": ""}, "non-empty"),
        ("Read", {"file_path": 7}, "non-empty"),
        ("Glob", {"pattern": "../**/*"}, "outside"),
        ("Glob", {"pattern": "/etc/*"}, "outside"),
        ("Glob", {"pattern": "~/.ssh/*"}, "outside"),
        ("Grep", {"pattern": "x", "glob": "../../*"}, "outside"),
    ],
)
def test_denied(guard: Guard, tool: str, args: dict[str, Any], reason: str) -> None:
    problem = guard.check(tool, args)
    assert problem is not None
    assert reason in problem


def _pre(tool: str, args: dict[str, Any]) -> HookInput:
    return cast(
        HookInput,
        {
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": args,
            "tool_use_id": "t",
            "session_id": "s",
            "transcript_path": "",
            "cwd": "",
        },
    )


CONTEXT = cast(HookContext, {"signal": None})


def test_hook_returns_empty_dict_to_allow_and_deny_output_to_refuse(guard: Guard) -> None:
    allowed = asyncio.run(guard.pre_tool_use(_pre("Read", {"file_path": "src/a.py"}), "1", CONTEXT))
    assert allowed == {}
    denied = asyncio.run(guard.pre_tool_use(_pre("Bash", {"command": "ls"}), "2", CONTEXT))
    output = cast(dict[str, Any], denied)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    log = guard.log()
    assert [(c["tool"], c["allowed"]) for c in log] == [("Read", True), ("Bash", False)]


def test_read_budget_stops_the_run(guard: Guard) -> None:
    for i in range(3):
        call = guard.pre_tool_use(_pre("Grep", {"pattern": "x"}), str(i), CONTEXT)
        assert asyncio.run(call) == {}
    final = asyncio.run(guard.pre_tool_use(_pre("Grep", {"pattern": "x"}), "4", CONTEXT))
    assert cast(dict[str, Any], final)["continue_"] is False
    assert cast(dict[str, Any], final)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert guard.budget_hit
    # The structured result is not a read and is never counted.
    assert asyncio.run(guard.pre_tool_use(_pre(OUTPUT_TOOL, {}), "5", CONTEXT)) == {}


def test_root_is_resolved(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "alias").symlink_to(real)
    guard = Guard(tmp_path / "alias", excluded=(), read_budget=1)
    assert guard.root == Path(os.path.realpath(real))
    assert guard.check("Read", {"file_path": str(real / "x")}) is None


def test_logged_targets_are_relative_to_the_checkout(guard: Guard, checkout: Path) -> None:
    calls = [
        ("Read", {"file_path": str(checkout / "src/a.py")}),
        ("Read", {"file_path": os.path.realpath(checkout / "src/a.py")}),
        ("Grep", {"pattern": "x", "path": str(checkout)}),
        ("Read", {"file_path": str(checkout.parent / "secret.txt")}),
        ("Read", {"file_path": "src/a.py"}),
        ("Glob", {"pattern": "src/**/*.py"}),
        ("Read", {"file_path": str(checkout) + "/../../../home/runner/.ssh/id_rsa"}),
        ("Read", {"file_path": "src/../../secret.txt"}),
        ("Glob", {"pattern": "/etc/**"}),
        ("Grep", {"pattern": "/api/v1", "glob": "~/x/*.py"}),
        ("Read", {"file_path": "~/.bashrc"}),
        ("Grep", {"pattern": "/home/runner/work"}),
    ]
    for i, (tool, args) in enumerate(calls):
        asyncio.run(guard.pre_tool_use(_pre(tool, args), str(i), CONTEXT))
    targets = [c["target"] for c in guard.log()]
    assert targets == [
        "src/a.py",
        "src/a.py",
        ".",
        "<outside the checkout>",
        "src/a.py",
        "src/**/*.py",
        "<outside the checkout>",
        "<outside the checkout>",
        "<outside the checkout>",
        "<outside the checkout>",  # the Grep's glob; its regex is not published
        "<outside the checkout>",
        ".",  # a Grep with no path searches the checkout; the regex is not published
    ]
