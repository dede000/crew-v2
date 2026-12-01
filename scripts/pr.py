"""Open or edit a pull request only after its text and commits pass the privacy check.

On a public repository a pull request's title and body are published the moment
they are posted, and an edit can leave the old text in the edit history. CI can
only report a leak afterwards, so this command checks first.

Usage:
    pr.py create FILE           open a pull request for the current branch
    pr.py edit NUMBER FILE      replace an open pull request's title and body

FILE holds the title on its first line, then a blank line, then the body
(Markdown). The branch must already be pushed, so the pre-push hook has checked
its commits.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

import privacy_check as pc


class PrError(Exception):
    """A reason not to post."""


def parse_pr_file(text: str) -> tuple[str, str]:
    """(title, body) from a file: the first line, then everything after the blank line."""
    lines = text.splitlines()
    title = lines[0].strip() if lines else ""
    if not title:
        raise PrError("the first line, the title, is empty")
    rest = lines[1:]
    if rest and rest[0].strip():
        raise PrError("the title must be one line, followed by a blank line")
    return title, "\n".join(rest[1:]).strip() + "\n"


def check_text(title: str, body: str, branch: str | None, terms: pc.Terms) -> list[pc.Finding]:
    findings = pc.scan_message("pull request title", title, terms)
    findings += pc.scan_message("pull request body", body, terms)
    if branch is not None:
        findings += pc.scan_message("branch name", branch, terms)
    return findings


def _git(*args: str) -> str:
    return pc.git(*args).decode().strip()


def _current_branch() -> str:
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if branch in ("HEAD", "main"):
        raise PrError("switch to the pull request's branch first")
    try:
        upstream = _git("rev-parse", "@{upstream}")
    except subprocess.CalledProcessError as err:
        raise PrError("push the branch first, so the pre-push hook checks its commits") from err
    if upstream != _git("rev-parse", "HEAD"):
        raise PrError("the branch has unpushed commits; push them first")
    return branch


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Privacy-checked pull requests")
    sub = parser.add_subparsers(dest="mode", required=True)
    create = sub.add_parser("create")
    create.add_argument("file")
    edit = sub.add_parser("edit")
    edit.add_argument("number")
    edit.add_argument("file")
    args = parser.parse_args(argv)

    try:
        terms = pc.Terms.load()
        if terms.source is None:
            raise PrError("no private terms found; see README.md")
        title, body = parse_pr_file(Path(args.file).read_text(encoding="utf-8"))
        branch = _current_branch() if args.mode == "create" else None
        findings = check_text(title, body, branch, terms)
        if branch is not None:
            findings += pc.scan_range(["origin/main..HEAD"], terms)
    except PrError as err:
        print(f"pr: {err}", file=sys.stderr)
        return 2
    for finding in findings:
        print(f"privacy: {finding}", file=sys.stderr)
    if findings:
        print(f"pr: not posted, {len(findings)} finding(s)", file=sys.stderr)
        return 1

    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as body_file:
        body_file.write(body)
        body_file.flush()
        if args.mode == "create":
            cmd = ["gh", "pr", "create", "--base", "main", "--head", str(branch)]
        else:
            cmd = ["gh", "pr", "edit", args.number]
        cmd += ["--title", title, "--body-file", body_file.name]
        return subprocess.run(cmd, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
