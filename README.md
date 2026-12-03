# crew-v2

A service built on the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) that works beside an AI coding crew. Its first job is an independent code reviewer whose verdict GitHub requires before `main` moves. A groomer and an on-call agent may follow.

**Status:** milestone 1a, step 3: the reviewer core and the public eval sets are built and swept (results below), and the enforcement spike has run (results in [0005](docs/decisions/0005-pull-request-for-review-fast-forward-for-merge.md), consequences in [0018](docs/decisions/0018-what-the-enforcement-spike-changed.md)). The reviewer's app and workflow are built for shadow mode on this repository ([0019](docs/decisions/0019-the-reviewers-app-and-workflow-as-built.md)); nothing requires its check yet. The plan and its reasons are in [`docs/decisions/`](docs/decisions/README.md); [0012](docs/decisions/0012-milestone-1-the-reviewer.md) has the build order.

## Who wrote what

The code is written in interactive AI coding sessions (Claude Code). The owner decides the design, reads every pull request and can explain the SDK core unaided ([0011](docs/decisions/0011-public-from-the-first-commit.md)). The decision records were drafted by an AI session from the owner's answers in a design interview.

## Development

Requires [uv](https://docs.astral.sh/uv/). Python and every dependency come from `uv.lock`.

```sh
uv sync --locked
git config core.hooksPath .githooks   # once per clone: the privacy hooks
uv run ruff check && uv run ruff format --check
uv run pyright
uv run pytest
```

## The reviewer core

`src/crew_v2/reviewer/` reviews the change `base...head` of a git repository and writes a run record ([0007](docs/decisions/0007-the-reviewer-reads-and-reports-nothing-else.md), [0014](docs/decisions/0014-the-reviewer-core-as-built.md)). The steps run in this order:
1. **Config.** It reads `.crew-v2/reviewer.toml` from the base commit.
2. **Gates, without a model.** A change that touches a protected path fails as "owner push required". One that is too large is "incomplete".
3. **Checkout.** It writes the head commit's files, without `.git` and symlinks, into a temporary directory.
4. **Model.** It runs the model through the Agent SDK with Read, Grep and Glob on that directory, plus a tool that returns the linked issue. None of the branch's own settings, hooks or MCP servers load.
5. **Verdict.** The model returns findings; code checks them and fails the run on any must-fix finding.

```sh
ANTHROPIC_API_KEY=... uv run crew-v2 review --base main --head HEAD --issue-file issue.md --record run.json
```

The tests run the bundled Claude Code CLI against a scripted fake of the API on 127.0.0.1, so they need no key and no network. `tests/test_reviewer_isolation.py` checks the isolation. It plants hooks, an `env` redirect, an MCP server, a symlink and a CLAUDE.md canary on a branch, and checks that none of them takes effect.

## In shadow on this repository

When the owner opens a ready pull request here, or adds the `re-review` label, [`.github/workflows/review.yml`](.github/workflows/review.yml) reviews it. The workflow runs from `main` under `pull_request_target`. It posts the verdict as the check `crew-v2 review` from the reviewer's own GitHub App ([0019](docs/decisions/0019-the-reviewers-app-and-workflow-as-built.md)):
- only `pass` is a success;
- a change to the workflows, hooks, `scripts/`, reviewer config, `uv.lock`, `pyproject.toml`, `.python-version`, `uv.toml` or the reviewer's own code (`src/crew_v2/`) fails as "owner push required", without a model call ([`.crew-v2/reviewer.toml`](.crew-v2/reviewer.toml));
- at most three rounds per pull request and ten runs a day.

Nothing requires the check yet. It becomes required only when the bar in [0008](docs/decisions/0008-shadow-first-then-required.md) is met.

## The public eval set

[`evals/public/`](evals/public/README.md) holds 25 small changes to a synthetic Python project: 20 seed one bug each and 5 are clean ([0010](docs/decisions/0010-two-eval-sets.md), [0015](docs/decisions/0015-the-public-eval-set-as-built.md)). `crew-v2 eval run` reviews each change, has a judge model decide whether the seeded bug was found, and reports the following, each with its interval and case count:
- the catch rate;
- clean changes failed;
- false alarms per clean review;
- cost per review.

Without `--live` it spends nothing: it prints the worst-case cost, or runs offline with `--fake`.

**Sweeps** (2 December 2026, judged by Opus 5.5; [records and reports](evals/results/2026-12-02-public/README.md)):

| Metric | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| Seeded bugs caught at must-fix (95% CI 84% to 100%) | 20/20 | 20/20 | 20/20 |
| Clean changes failed (95% CI 0% to 43%) | 0/5 | 0/5 | 0/5 |
| False alarms per clean review (n = 5) | 0.00 | 0.00 | 0.00 |
| Cost per review (n = 25) | $0.001 | $0.015 | $0.041 |

**The set is a floor: every model clears it, and it does not rank them.** A harder synthetic set ([`evals/hard/`](evals/hard/README.md), [0016](docs/decisions/0016-a-harder-public-set-that-separates-models.md)) was meant to rank them, and it did not either. Haiku, Sonnet and Opus 5.5 each caught 14 or 15 of its 16 seeded bugs, and in a paired comparison Haiku and Opus agreed on every one ([results](evals/results/2026-12-02-hard/README.md)). A probe of real regressions from public Python projects, fixed after the models' training cutoff ([`evals/real/`](evals/real/README.md), [0017](docs/decisions/0017-a-public-set-of-real-regressions.md)), was harder: each model caught 3 of 7 at should-fix or above. But Haiku and Opus differed no more than two Haiku runs did ([results](evals/results/2026-12-02-real-probe/README.md)). Models are compared on false alarms, cost and shadow reviews of real pull requests.

## Privacy check

The repository is public, and the service works for private repositories. `scripts/privacy_check.py` keeps their data and personal details out. Its rules: commit identities must be GitHub `noreply` addresses; any other e-mail address may appear only on a reserved domain (`example.com`, `.invalid`, …); no token or private-key shapes; no private network addresses or local hostnames; and no private term from a list kept outside the repository (locally a file named by `CREW_V2_PRIVATE_TERMS`, by default `~/.config/crew-v2/private-terms.txt`; in CI the `PRIVACY_TERMS` secret of the `privacy-main` environment, which only runs on `main` can read). A finding names the place and the rule, never the matched text, since CI logs are public.

**Only the local steps prevent a leak; CI only detects one** ([0013](docs/decisions/0013-privacy-local-gates-prevent-ci-detects.md)). Anything pushed or posted to a public repository is visible at once.

| When | What is checked | Prevents |
|---|---|---|
| `pre-commit` hook | staged files, the commit identity | yes |
| `commit-msg` hook | the message and its trailers | yes |
| `pre-push` hook | every outgoing commit and blob | yes |
| `scripts/pr.py create\|edit` | pull request title, body, branch name and commits, before posting | yes |
| CI, every pull request | its commits, title, body and branch name, without the private terms | no, it reports |
| CI, every push to `main` | the full history, with the private terms | no, it reports |

The hooks work only in a copy where `git config core.hooksPath .githooks` has run; outside CI, `pytest` fails until it has. `git commit --no-verify` or `git push --no-verify` skips them, and `gh pr create` skips `pr.py`: these are stated limits, not enforced ones.

```sh
uv run python scripts/privacy_check.py history   # every commit and every blob reachable from HEAD
uv run python scripts/pr.py create pr.md         # pr.md: the title, a blank line, the body
```

**If something leaks anyway:** edit the pull request text and delete the old revision from its edit history; for a pushed commit, rewrite the branch and ask GitHub Support to purge cached views. Treat the text as already copied.

## Licence

[MIT](LICENSE)
