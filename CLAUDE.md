# Working in this repository

Public repository. Read `README.md` (privacy check) and `docs/decisions/` before changing anything.

- Before the first commit in a copy: `git config core.hooksPath .githooks`. Never `--no-verify`.
- Open or edit pull requests only with `uv run python scripts/pr.py create|edit`, never `gh pr create` or `gh pr edit` directly (0013). Write the text to a file outside the repository first.
- No `Co-Authored-By` or other trailers with e-mail addresses; the commit-msg hook refuses them.
- Name the first consumer only as "the consumer". Nothing from it, and no hostnames, addresses or personal details, goes into files, commits or pull request text.
- Checks: `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`, `uv run pytest`. Install with `uv sync --locked`.
