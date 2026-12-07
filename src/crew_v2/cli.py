"""The command line: crew-v2 review, gate, fetch-issue, record-called, post-check and eval."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from crew_v2.evals import command as eval_command
from crew_v2.github.api import REPO_RE, SHA_RE, GitHub, GitHubError
from crew_v2.github.check import MAX_DAILY, MAX_ROUNDS, VERDICTS, Caps, check_run
from crew_v2.github.gate import (
    WORKFLOW_FILE,
    Decision,
    decide,
    dicts,
    gather,
    has_verdict,
    head_checks,
)
from crew_v2.github.issue import DEFAULT_PATTERN, fetch_issue, issue_number
from crew_v2.github.redact import PRIVATE, STRICT, load_scanner, screen, withhold
from crew_v2.github.rounds import read_record, record_for
from crew_v2.reviewer.issue import FileIssueSource, IssueSource, StaticIssueSource
from crew_v2.reviewer.record import MIN_SECRET, Outcome
from crew_v2.reviewer.review import DEFAULT_MODEL, LIVE_BUDGET_USD, ReviewRequest, review

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
WORKFLOW_FILE_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,99}\.ya?ml$")
STEP_OUTCOMES = ("success", "failure", "cancelled", "skipped", "")
TOKEN_ENV = "GH_TOKEN"
CLIENT_ID_ENV = "REVIEW_APP_CLIENT_ID"

Poster = Callable[[str, dict[str, Any]], None]


def _repo(value: str) -> str:
    if not REPO_RE.match(value):
        raise argparse.ArgumentTypeError("expected OWNER/NAME")
    return value


def _sha(value: str) -> str:
    if not SHA_RE.match(value):
        raise argparse.ArgumentTypeError("expected a full 40-character commit SHA")
    return value


def _slug(value: str) -> str:
    if not SLUG_RE.match(value):
        raise argparse.ArgumentTypeError("expected an app slug")
    return value


def _workflow_file(value: str) -> str:
    if not WORKFLOW_FILE_RE.match(value):
        raise argparse.ArgumentTypeError("expected a workflow file name such as review.yml")
    return value


def _positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError("expected a positive number")
    return int(value)


def _attempt_or_none(value: str) -> int:
    return 0 if value == "" else _positive(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="crew-v2")
    commands = parser.add_subparsers(dest="command", required=True)
    rev = commands.add_parser("review", help="review base...head and write a run record")
    rev.add_argument("--repo", type=Path, default=Path.cwd(), help="a git repository")
    rev.add_argument("--base", required=True, help="the base commit (main)")
    rev.add_argument("--head", required=True, help="the head commit under review")
    rev.add_argument("--issue-file", type=Path, help="the linked issue's text")
    rev.add_argument("--model", default=DEFAULT_MODEL)
    rev.add_argument("--max-budget-usd", type=float, default=LIVE_BUDGET_USD)
    rev.add_argument("--record", type=Path, required=True, help="where to write the run record")
    rev.add_argument(
        "--diff-base",
        default="",
        help="the pull request's base: the diff's base when --base already holds the head",
    )

    gate = commands.add_parser("gate", help="decide whether a pull request is reviewed (caps)")
    gate.add_argument("--repo", type=_repo, required=True)
    gate.add_argument("--pr", type=_positive, required=True)
    gate.add_argument("--sha", type=_sha, required=True)
    gate.add_argument("--app-slug", type=_slug, required=True)
    gate.add_argument("--run-id", type=_positive, required=True)
    gate.add_argument("--run-attempt", type=_positive, required=True)
    gate.add_argument("--output", type=Path, required=True, help="the step's GITHUB_OUTPUT")
    _add_caps(gate)
    gate.add_argument(
        "--workflow-file",
        type=_workflow_file,
        default=WORKFLOW_FILE,
        help="the workflow whose runs are counted: the caller's, when called",
    )

    fetch = commands.add_parser("fetch-issue", help="write the issue the branch names, if any")
    fetch.add_argument("--repo", type=_repo, required=True)
    fetch.add_argument("--branch", required=True, help="the pull request's head branch")
    fetch.add_argument("--pattern", default=DEFAULT_PATTERN, help="its first group: the number")
    fetch.add_argument("--output", type=Path, required=True, help="empty when there is none")

    called = commands.add_parser(
        "record-called", help="whether the model job counts as a daily run, as post-check reads it"
    )
    called.add_argument("--record", type=Path, required=True)
    called.add_argument("--sha", type=_sha, required=True)
    called.add_argument("--review-step", choices=STEP_OUTCOMES, required=True)
    called.add_argument("--output", type=Path, required=True, help="the step's GITHUB_OUTPUT")

    post = commands.add_parser("post-check", help="check a run record and post it as a check")
    post.add_argument("--record", type=Path, required=True)
    post.add_argument("--repo", type=_repo, required=True)
    post.add_argument("--sha", type=_sha, required=True)
    post.add_argument("--decision", choices=("review", "capped"), required=True)
    post.add_argument("--run-id", type=_positive, required=True, help="this workflow run")
    post.add_argument("--app-slug", type=_slug, default=None, help="the reviewer's app")
    post.add_argument("--output", type=Path, help="the step's GITHUB_OUTPUT")
    post.add_argument(
        "--model-attempt",
        type=_attempt_or_none,
        default=0,
        help="the attempt the model job ran in; empty when it did not run",
    )
    post.add_argument("--reason", default="")
    post.add_argument(
        "--model-job",
        choices=("success", "failure", "cancelled", "skipped"),
        default="skipped",
        help="the model job's result: a run whose record is unusable still counts as a round",
    )
    post.add_argument(
        "--review-step",
        choices=STEP_OUTCOMES,
        default="",
        help="the outcome of the model job's review step: skipped when setup failed first",
    )
    _add_caps(post)
    post.add_argument(
        "--screen",
        choices=(STRICT, PRIVATE),
        default=STRICT,
        help="private drops the e-mail, IP and hostname rules; only on a private repository",
    )
    drop = commands.add_parser("drop-record", help="delete this run's raw record artifact")
    drop.add_argument("--repo", type=_repo, required=True)
    drop.add_argument("--run-id", type=_positive, required=True)
    eval_command.add_parser(commands)
    return parser


def _add_caps(command: argparse.ArgumentParser) -> None:
    command.add_argument("--max-rounds", type=_positive, default=MAX_ROUNDS)
    command.add_argument("--max-daily", type=_positive, default=MAX_DAILY)


def main(argv: Sequence[str] | None = None, poster: Poster | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "eval":
        return eval_command.main(args)
    if args.command == "gate":
        return run_gate(args)
    if args.command == "post-check":
        return post_check(args, poster)
    if args.command == "drop-record":
        return drop_record(args)
    if args.command == "fetch-issue":
        return run_fetch_issue(args)
    if args.command == "record-called":
        return record_called(args)
    return run_review(args)


def run_review(args: argparse.Namespace) -> int:
    issue: IssueSource = (
        FileIssueSource(args.issue_file) if args.issue_file else StaticIssueSource(None)
    )
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    request = ReviewRequest(
        repo=args.repo,
        base=args.base,
        head=args.head,
        api_key=api_key,
        issue=issue,
        model=args.model,
        max_budget_usd=args.max_budget_usd,
        diff_base=args.diff_base,
    )
    record = asyncio.run(review(request))
    text = record.to_json()
    if len(api_key) >= MIN_SECRET:
        text = text.replace(api_key, "[redacted]")  # the record leaves this job (0007)
    args.record.write_text(text + "\n", encoding="utf-8")
    print(f"crew-v2: {record.outcome}{': ' + record.reason if record.reason else ''}")
    return 0 if record.outcome is Outcome.PASS else 1


def run_gate(args: argparse.Namespace) -> int:
    today = datetime.now(UTC).date().isoformat()
    try:
        api = GitHub(os.environ.get(TOKEN_ENV, ""))
        facts = gather(
            api,
            args.repo,
            args.pr,
            args.sha,
            args.app_slug,
            args.run_id,
            args.run_attempt,
            today,
            max_rounds=args.max_rounds,
            workflow_file=args.workflow_file,
        )
    except (GitHubError, KeyError, TypeError, ValueError) as error:
        # Still post a check, so the pull request says why nothing ran.
        print(f"crew-v2 gate: cannot read GitHub: {error}", file=sys.stderr)
        decision, counts = Decision("capped", "gate_error"), "counts unknown"
    else:
        decision = decide(
            facts.head_checks,
            facts.rounds,
            facts.daily,
            facts.old_run,
            facts.too_many_commits,
            max_rounds=args.max_rounds,
            max_daily=args.max_daily,
        )
        counts = (
            f"{facts.rounds} of {args.max_rounds} rounds, {facts.daily} of {args.max_daily} today"
        )
    with args.output.open("a", encoding="utf-8") as out:
        out.write(f"decision={decision.decision}\nreason={decision.reason}\n")
        out.write(f"attempt={args.run_attempt}\n")
    print(f"crew-v2 gate: {decision.decision} ({decision.reason or 'ok'}); {counts}")
    return 0


def run_fetch_issue(args: argparse.Namespace) -> int:
    """Write the linked issue's text, or nothing; any failure means no issue (0020)."""
    text: str | None = None
    number = issue_number(args.branch, args.pattern)
    if number is None:
        note = "the branch names no issue"
    else:
        try:
            text = fetch_issue(GitHub(os.environ.get(TOKEN_ENV, "")), args.repo, number)
        except (GitHubError, KeyError, TypeError, ValueError) as error:
            print(f"crew-v2 fetch-issue: {error}", file=sys.stderr)
        note = f"issue #{number}" if text else f"#{number} is not a readable issue"
    try:
        args.output.write_text(text or "", encoding="utf-8")
    except OSError as error:
        print(f"crew-v2 fetch-issue: cannot write the issue: {error}", file=sys.stderr)
        return 0
    print(f"crew-v2 fetch-issue: {note}")
    return 0


def record_called(args: argparse.Namespace) -> int:
    """The model job's own reading of its record, by the rule post-check counts rounds with."""
    if args.review_step == "skipped":
        called = False  # setup failed before the review: no model ran
    else:
        called = read_record(args.record, args.sha, args.review_step).model_called
    with args.output.open("a", encoding="utf-8") as out:
        out.write(f"called={'true' if called else 'false'}\n")
    print(f"crew-v2 record-called: {'true' if called else 'false'}")
    return 0


RECORD_ARTIFACT = "review-record"
ISSUE_ARTIFACT = "review-issue"  # the linked issue's text, from the gate job to the model job


def drop_record(args: argparse.Namespace) -> int:
    """Delete the run's raw record and issue text: a public repository's artifacts are public."""
    try:
        api = GitHub(os.environ.get(TOKEN_ENV, ""))
        artifacts = api.paged(
            f"/repos/{args.repo}/actions/runs/{args.run_id}/artifacts", {}, key="artifacts"
        )
        ids = [  # one per attempt: review-record-<attempt>, review-issue-<attempt>
            a["id"]
            for a in dicts(artifacts)
            if str(a.get("name", "")).startswith((RECORD_ARTIFACT, ISSUE_ARTIFACT))
            and isinstance(a.get("id"), int)
        ]
        for artifact_id in ids:
            api.delete(f"/repos/{args.repo}/actions/artifacts/{artifact_id}")
    except (GitHubError, KeyError, TypeError) as error:
        print(f"crew-v2 drop-record: {error}", file=sys.stderr)
        return 1
    print(f"crew-v2 drop-record: {len(ids)} deleted")
    return 0


def _api_poster(token: str) -> Poster:
    api = GitHub(token)

    def send(path: str, body: dict[str, Any]) -> None:
        api.post(path, body)

    return send


def _head_has_verdict(args: argparse.Namespace, token: str) -> bool:
    if not args.app_slug:
        return False
    try:
        return has_verdict(head_checks(GitHub(token), args.repo, args.sha, args.app_slug))
    except (GitHubError, KeyError, TypeError) as error:
        print(f"crew-v2 post-check: cannot read the head's checks: {error}", file=sys.stderr)
        return False  # post: a check that may hide a verdict beats no check


def _screen_profile(args: argparse.Namespace) -> str:
    """The private profile only when the event says the repository is private."""
    if args.screen != PRIVATE:
        return STRICT
    if _event_repo_private(args.repo):
        return PRIVATE
    print(
        "crew-v2 post-check: --screen private needs a private repository; screening strictly",
        file=sys.stderr,
    )
    return STRICT


def _event_repo_private(repo: str) -> bool:
    """Read from the event GitHub wrote for this run, not from anything a workflow passes."""
    path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not path:
        return False
    try:
        event: object = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    if not isinstance(event, dict):
        return False
    repository: object = cast(dict[str, Any], event).get("repository")
    if not isinstance(repository, dict):
        return False
    facts = cast(dict[str, Any], repository)
    name = facts.get("full_name")
    return (
        facts.get("private") is True
        and isinstance(name, str)
        and name.casefold() == repo.casefold()
    )


def post_check(args: argparse.Namespace, poster: Poster | None = None) -> int:
    token = os.environ.get(TOKEN_ENV, "")
    record = record_for(
        decision=args.decision,
        reason=args.reason,
        sha=args.sha,
        model_job=args.model_job,
        model_attempt=args.model_attempt,
        record_path=args.record,
        review_step=args.review_step,
    )
    if record.outcome not in VERDICTS and _head_has_verdict(args, token):
        # A re-run that could not review must not post a newer failing check over a
        # verdict: the gate would skip every later run, and the head would stay red.
        print(f"crew-v2 post-check: {record.outcome} not posted; the head has a verdict")
        return 0
    caps = Caps(args.max_rounds, args.max_daily)
    payload = check_run(record, args.sha, args.run_id, args.model_attempt, caps)
    secrets = [token, os.environ.get(CLIENT_ID_ENV, "")]
    rules = screen(payload, secrets, load_scanner(_screen_profile(args)), record)
    if rules:
        payload = withhold(payload, record, rules)
    if args.output:
        # The workflow keeps a clean record when posting fails, so a re-run can post
        # it; a record whose text was withheld is deleted either way (0019).
        with args.output.open("a", encoding="utf-8") as out:
            out.write(f"screened={'withheld' if rules else 'clean'}\n")
    try:
        send = poster or _api_poster(token)
        send(f"/repos/{args.repo}/check-runs", payload)
    except GitHubError as error:
        print(f"crew-v2 post-check: {error}", file=sys.stderr)
        return 1
    withheld = " (output withheld)" if rules else ""
    print(f"crew-v2 post-check: {record.outcome} -> {payload['conclusion']}{withheld}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
