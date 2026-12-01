# crew-v2

A service built on the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) that works beside an AI coding crew. Its first job is an independent code reviewer whose verdict GitHub requires before `main` moves. A groomer and an on-call agent may follow.

**Status:** milestone 1a, step 1: the repository skeleton, CI and the privacy check. Nothing reviews anything yet. The plan and its reasons are in [`docs/decisions/`](docs/decisions/README.md); [0012](docs/decisions/0012-milestone-1-the-reviewer.md) has the build order.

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

## Privacy check

The repository is public, and the service works for private repositories. `scripts/privacy_check.py` keeps their data and personal details out. It reads file content, commit authors and committers, commit messages and their trailers, and pull request text, and runs:

- before each commit (`pre-commit`: staged files and the identity; `commit-msg`: the message),
- before each push (`pre-push`: every outgoing commit),
- in CI, on every pull request (its commits, title, body and branch name) and on `main` (the full history).

Its rules: commit identities must be GitHub `noreply` addresses; any other e-mail address may appear only on a reserved domain (`example.com`, `.invalid`, …); no token or private-key shapes; no private network addresses or local hostnames; and no private term from a list kept outside the repository (locally a file named by `CREW_V2_PRIVATE_TERMS`, by default `~/.config/crew-v2/private-terms.txt`; in CI the `PRIVACY_TERMS` secret). A finding names the place and the rule, never the matched text, since CI logs are public.

```sh
uv run python scripts/privacy_check.py history   # every commit and every blob reachable from HEAD
```

## Licence

[MIT](LICENSE)
