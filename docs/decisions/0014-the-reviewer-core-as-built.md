# 0014 The reviewer core as built

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-07, when the GitHub issue fetcher came (0020)

## Context
0007 names the SDK options for the reviewer. Building the core and running the bundled CLI (Claude Code 2.1.332, Python SDK 0.2.189) against a scripted fake of the Messages API on 127.0.0.1 showed what that list leaves open:
- **The file tools in `allowed_tools`.** With Read, Grep and Glob pre-approved and no other setting, a Read of a file outside the working directory succeeded. With only the issue tool pre-approved, plus `dontAsk` and `blockReadsOutsideWorkingDirectories`, reads inside the checkout work and the outside read is denied.
- **The structured result.** It reaches the PreToolUse hook as a call to a tool named `StructuredOutput`. A guard that allows only the file tools would block the result.
- **`@path` mentions.** The CLI expands them in a prompt unless told not to, and the prompt carries the diff.
- **The environment.** `env` is merged over the parent process's environment. The CLI reads the user's configuration directory, which can hold a subscription login and mods that approve calls.
- **`disableAllHooks`.** It exists as a setting; whether it also silences the SDK's own callbacks is not documented.
- **`.git` and symlinks.** A plain checkout keeps both. The guard refuses them, but a hook sees a tool's input, not what Grep or Glob walk through.

## Decision
**The checkout.** The service writes the head commit's blobs into a temporary directory with `git ls-tree` and `git cat-file`. It leaves out `.git`, symlinks, submodules and any path with a `..` or `.git` part. What it leaves out is named to the model and in the run record. No checkout filter or attribute runs.

**Options beyond 0007.**
- **`allowed_tools` holds only the issue tool.** The file tools come from `tools` and need no approval inside the working directory. Outside it they would need approval, and `dontAsk` denies them. No allow rule names a file tool, path-scoped or not. This replaces 0007's "with path-scoped allow rules".
- **`permissions.blockReadsOutsideWorkingDirectories`** is passed as flag settings.
- **`verbatim_prompts=True`.**
- **Credentials and configuration.** `CLAUDE_CONFIG_DIR` points at a new, empty directory for each run. The key and the API endpoint are passed explicitly. A run refuses to start when the environment holds a credential the CLI could prefer: `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN` or a cloud-provider switch.
- **`disableAllHooks` is not set.** `setting_sources=[]` and the empty configuration directory already keep the settings hooks out, and the guard must not be silenced.
- **No extras:** `skills=[]`, no subagents, no fallback model.

**The guard.** It allows Read, Grep, Glob, the issue tool and `StructuredOutput`, each only with known input keys. A path must resolve, symlinks included, inside the checkout and outside `.git` and the excluded paths. Glob and Grep patterns may not be absolute or contain `..`. When the read budget is spent, it refuses the call and ends the run, which then has no verdict. Otherwise it returns no objection rather than an allow, so the permission rules still apply after it.

**The verdict is computed in code.** The model returns a summary, its view of the issue's "done when" and the findings. Code checks the output against the schema again, caps every field, and fails the run when any finding is must-fix.

**Outcomes.** Only pass is a success.
- **pass.**
- **fail:** a must-fix finding.
- **protected:** the change touches a protected path, so the owner must push it; no model call.
- **incomplete:** too large, the turn, budget or read cap hit, or no valid output.
- **cannot run:** a budget stop, another API error, no key, or conflicting credentials.
- **crashed.**

**The config** is TOML at `.crew-v2/reviewer.toml` in the consumer, read from the base commit. Without it, the defaults apply.

**The issue tool** sits behind an interface. Step 2 backs it with a file. The GitHub fetcher came in step 4, not with the app in step 3 as first planned; `reviewer.yml` uses it (0020).

**Cost.** Each model is priced separately, from the result's per-model usage and the service's own price table. Per-request prompt sizes, counted once per message id, decide Haiku 5.5's long-prompt tier. Unknown models and anything not billed at first-party list price are flagged.

**Proof.** `tests/test_reviewer_isolation.py` runs the bundled CLI against the fake API, locally and in CI, with no key and no network.
- **The fixture.** The head commit carries settings hooks, an `env` redirect, local settings, `.mcp.json`, a symlink to a file outside the checkout, and an `@path` to that file. The base holds CLAUDE.md and `.claude/rules` canaries that the config does not name.
- **The test asserts:**
  - none of those takes effect;
  - the model is offered exactly the reviewer's tools;
  - only the key passed in reaches the API, with no bearer token;
  - with no guard at all, the permission settings alone refuse outside Read, Grep and Glob;
  - a guard that raises blocks even a read inside the checkout. Its control, without `on_failure="block"`, lets the read through.
  - a spent read budget ends the run as incomplete.
- **The positive control** sets `setting_sources=["project"]` and shows that the hook runs, the redirect applies and the canary is loaded.

## Alternatives rejected
- **Pre-approve the file tools.** Measured to approve reads outside the checkout.
- **A checkout with `.git`, guarded.** The guard sees inputs, not what a search walks through.
- **`git archive` for the export.** It honours `export-ignore` from the branch's own `.gitattributes`, so a branch could hide files from the reviewer.
- **`disableAllHooks`.** It might switch off the guard, and it is not needed.
- **The verdict from the model.** Text in the branch could steer the model into saying "pass".
- **`jsonschema` as a dependency.** The schema is small; a plain check is easier to read and needs no dependency.
- **Deferring the fixture test to the enforcement spike.** The loopback fake gives the same proof with no key, on every pull request.

## Consequences
- Raising the SDK pin reruns the isolation test in CI.
- The price table was read from the pricing page on 1 December 2026. It is dated in the code and is re-read when a model is added.
- The guard refuses input keys it does not know. A CLI release that adds one makes the reviewer fail visibly until the list grows.
- The fake API speaks only the streaming subset the CLI uses. A protocol change shows up as a failing test, not a silent pass.
- Not built yet: the GitHub issue fetcher, the posting job and a live run. The first live run waits for the owner.
