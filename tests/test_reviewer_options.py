import json
from pathlib import Path

import pytest
from claude_agent_sdk import ClaudeAgentOptions

from crew_v2.reviewer.guard import ISSUE_TOOL, Guard
from crew_v2.reviewer.issue import StaticIssueSource, issue_server
from crew_v2.reviewer.options import (
    DEFAULT_BASE_URL,
    DISALLOWED_TOOLS,
    build_options,
    conflicting_env,
)
from crew_v2.reviewer.schema import FINDINGS_SCHEMA


def options(tmp_path: Path, api_key: str = "sk-test") -> ClaudeAgentOptions:
    guard = Guard(tmp_path, excluded=(), read_budget=5)
    return build_options(
        cwd=tmp_path,
        config_dir=tmp_path / "config",
        model="claude-sonnet-5-5",
        api_key=api_key,
        guard=guard,
        issue=issue_server(StaticIssueSource(None)),
        system_prompt="prompt",
        max_turns=9,
        max_budget_usd=0.75,
    )


def test_every_security_option(tmp_path: Path) -> None:
    o = options(tmp_path)
    assert o.setting_sources == []
    assert o.strict_mcp_config is True
    assert list(o.mcp_servers) == ["crew"]  # pyright: ignore[reportArgumentType]
    assert o.tools == ["Read", "Grep", "Glob"]
    # The file tools must not be pre-approved: a whole-tool allow also approves
    # reads outside the working directory (0014).
    assert o.allowed_tools == [ISSUE_TOOL]
    for tool in ("Bash", "WebFetch", "WebSearch", "Agent", "Skill", "Write", "Edit"):
        assert tool in o.disallowed_tools
    assert o.disallowed_tools == DISALLOWED_TOOLS
    assert o.permission_mode == "dontAsk"
    assert o.skills == []
    assert o.agents is None
    assert o.fallback_model is None
    assert o.add_dirs == []
    assert o.verbatim_prompts is True
    assert o.settings is not None
    settings = json.loads(o.settings)
    assert settings == {"permissions": {"blockReadsOutsideWorkingDirectories": True}}
    assert "disableAllHooks" not in o.settings
    hooks = o.hooks or {}
    assert set(hooks) == {"PreToolUse", "PostToolUse"}
    for matchers in hooks.values():
        assert [(m.matcher, m.on_failure) for m in matchers] == [(None, "block")]
    assert o.output_format == {"type": "json_schema", "schema": FINDINGS_SCHEMA}
    assert (o.max_turns, o.max_budget_usd, o.model) == (9, 0.75, "claude-sonnet-5-5")
    assert o.cwd == str(tmp_path)
    assert o.env == {
        "ANTHROPIC_API_KEY": "sk-test",
        "ANTHROPIC_BASE_URL": DEFAULT_BASE_URL,
        "CLAUDE_CONFIG_DIR": str(tmp_path / "config"),
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_AUTOUPDATER": "1",
    }


def test_an_explicit_key_is_required(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="API key"):
        options(tmp_path, api_key="")


def test_conflicting_credentials() -> None:
    assert conflicting_env({"ANTHROPIC_API_KEY": "x", "PATH": "/bin"}) == []
    found = conflicting_env({"CLAUDE_CODE_OAUTH_TOKEN": "t", "ANTHROPIC_AUTH_TOKEN": "u"})
    assert found == ["ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"]
