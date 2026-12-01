"""The SDK options, named one by one (0007, 0014). Each security field has a test.

What keeps the branch's own code and settings away from the key:
- setting_sources=[] and strict_mcp_config: no settings file, hook, env block,
  CLAUDE.md or MCP server from the checkout (or from anyone's home directory).
- An empty CLAUDE_CONFIG_DIR: no user settings, mods or subscription login.
- tools lists the three file tools; everything else is also disallowed.
- dontAsk with only the issue tool pre-approved: reads inside the checkout need
  no approval, reads outside it would, so they are denied. Read, Grep and Glob
  are deliberately NOT in allowed_tools: a whole-tool allow also approves reads
  outside the working directory (measured, 0014).
- blockReadsOutsideWorkingDirectories, and the guard as a fail-closed hook.
- verbatim_prompts: an "@path" in the diff cannot make the CLI read a file.
- The API endpoint is pinned and the key is passed explicitly.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, McpSdkServerConfig

from crew_v2.reviewer.guard import ISSUE_TOOL, Guard
from crew_v2.reviewer.schema import FINDINGS_SCHEMA

TOOLS = ["Read", "Grep", "Glob"]
DISALLOWED_TOOLS = [
    "Bash",
    "WebFetch",
    "WebSearch",
    "Agent",
    "Task",
    "Skill",
    "Write",
    "Edit",
    "NotebookEdit",
    "TodoWrite",
]
DEFAULT_BASE_URL = "https://api.anthropic.com"
SETTINGS = {"permissions": {"blockReadsOutsideWorkingDirectories": True}}

# Credentials the CLI could prefer over the explicit key. The model job must not have them.
CONFLICTING_ENV = (
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


def conflicting_env(environ: Mapping[str, str]) -> list[str]:
    return [name for name in CONFLICTING_ENV if environ.get(name)]


def build_options(
    *,
    cwd: Path,
    config_dir: Path,
    model: str,
    api_key: str,
    guard: Guard,
    issue: McpSdkServerConfig,
    system_prompt: str,
    max_turns: int,
    max_budget_usd: float | None,
    base_url: str = DEFAULT_BASE_URL,
) -> ClaudeAgentOptions:
    if not api_key:
        raise ValueError("the reviewer needs an explicit API key")
    return ClaudeAgentOptions(
        model=model,
        fallback_model=None,
        system_prompt=system_prompt,
        cwd=str(cwd),
        add_dirs=[],
        setting_sources=[],
        strict_mcp_config=True,
        mcp_servers={"crew": issue},
        tools=list(TOOLS),
        allowed_tools=[ISSUE_TOOL],
        disallowed_tools=list(DISALLOWED_TOOLS),
        permission_mode="dontAsk",
        skills=[],
        agents=None,
        settings=json.dumps(SETTINGS),
        hooks={
            "PreToolUse": [HookMatcher(hooks=[guard.pre_tool_use], on_failure="block")],
            "PostToolUse": [HookMatcher(hooks=[guard.post_tool_use], on_failure="block")],
        },
        output_format={"type": "json_schema", "schema": FINDINGS_SCHEMA},
        verbatim_prompts=True,
        max_turns=max_turns,
        max_budget_usd=max_budget_usd,
        env={
            "ANTHROPIC_API_KEY": api_key,
            "ANTHROPIC_BASE_URL": base_url,
            "CLAUDE_CONFIG_DIR": str(config_dir),
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
        },
    )
