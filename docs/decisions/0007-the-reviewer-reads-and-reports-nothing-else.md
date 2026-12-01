# 0007 The reviewer reads and reports, nothing else

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The review workflow runs with secrets while reading text an agent wrote. That text can try to steer the reviewer. The reviewer must also stay independent of any one project.

A design audit found "read-only tools" untrue as first written. By default the SDK loads the branch's own settings, so its hooks, `env` block and MCP servers run beside the keys. A tool allow-list blocks nothing, and a hook that raises lets the call through. A branch could also edit the rules that judge it.

## Decision
**Capabilities.** Read, Grep and Glob on a checkout of the head commit, plus one tool that fetches the linked issue. No shell, no network tools, no running the branch's code or tests. The model's only output is a structured list of findings.

**SDK options, named.** The branch's settings never load:
- `setting_sources=[]` and `strict_mcp_config=True`; settings hooks disabled.
- An explicit `tools` list, with Bash, WebFetch, WebSearch, Agent and Skill also in `disallowed_tools`, and `permission_mode='dontAsk'`.
- `blockReadsOutsideWorkingDirectories` on, with path-scoped allow rules.
- A realpath guard, as a PreToolUse callback with `on_failure='block'`, that refuses `.git/` and anything that resolves outside the checkout, symlinks included.
- The SDK pinned at 0.2.177 or later, which `on_failure` needs.
- The service runs from its own directory; the checkout is only the SDK's `cwd`, fetched without persisted credentials.

A fixture test proves it: a branch carrying a SessionStart hook and an `env` override, asserting that neither takes effect.

**Inputs.** Everything that defines the judgement is read as plain text from the **base** commit, never from the branch and never as Claude Code settings.
1. The diff against main, plus whatever surrounding code it chooses to read from the head checkout.
2. The repository's agent instructions and the rule files whose paths match the touched files (base).
3. The linked issue's "done when", so it can say whether the change does what was asked. The issue is found from the branch-name convention and treated as data.
4. A small config file in the consumer (base) naming the rule locations, what counts as "must fix", the protected paths, the generated and excluded paths the reviewer skips, and a read budget.

**Protected paths fail without a model.** Before any model call, a deterministic step fails the check when the diff touches a path the base config marks protected: "owner push required". Path-restricting rulesets are not available on the plan in use.

**Two jobs.** The model job holds only the API key and produces the findings. A separate posting job holds the app key and posts them, after it:
- validates the findings against the schema;
- runs the pattern check for local paths, addresses and e-mail addresses, plus secret and token patterns and exact matches of the job's own secrets;
- caps the length of each finding.

The workflow posts, never the model.

**SDK features used on purpose in milestone 1.** Structured output for findings; the named tool list and permission mode; the realpath guard and one hook that logs every tool call; the issue tool; turn and budget limits with cost reporting per run. Subagents and resumable sessions wait for the later jobs, where they have a real use.

## Alternatives rejected
- **Let the reviewer run the tests.** CI already runs them on the same commit, and executing agent-written code beside secrets is the classic way such workflows are compromised.
- **A free-text review posted by the model.** Harder to gate, to count and to evaluate.
- **Give it the project's long-term memory.** That store is private and lives on the developer's machine; it would be a dependency and a privacy problem before the first job works.
- **SDK defaults with an allow-list of tools.** The defaults load the branch's hooks and `env`, and the allow-list restricts nothing.
- **Read the rules and config from the branch.** The change under review could rewrite what judges it.
- **One job holding both keys.** Anything the model is steered into reading could reach the post, and the app key would sit beside the branch's text.

## Consequences
- The reviewer cannot catch what only execution shows.
- Findings are machine-readable, which the evals (0010) and run records (0009) depend on.
- A change to the rules, the reviewer config or a protected path takes effect only after it reaches main; protected paths always need the owner.
- Large diffs are bounded by the excluded paths and the read budget. Measured on the first consumer, one merge in ten changes more than about 1,800 lines without generated files, and more than about 8,000 with them. A run that hits its cap has no verdict; 0008 handles that outcome.
- Raising the pinned SDK version means rerunning the fixture test.
