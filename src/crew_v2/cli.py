"""The command line: crew-v2 review, gate, post-check and eval."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from crew_v2.evals import command as eval_command
from crew_v2.github.api import REPO_RE, SHA_RE, GitHub, GitHubError
from crew_v2.github.check import REASONS, VERDICTS, check_run
from crew_v2.github.gate import Decision, decide, dicts, gather, has_verdict, head_checks
from crew_v2.github.redact import (
    RecordError,
    invalid_record,
    load_record,
    load_scanner,
    screen,
    withhold,
)
from crew_v2.reviewer.issue import FileIssueSource, IssueSource, StaticIssueSource
from crew_v2.reviewer.record import MIN_SECRET, REFUSAL_REASONS, Outcome, RunRecord
from crew_v2.reviewer.review import DEFAULT_MODEL, LIVE_BUDGET_USD, ReviewRequest, review

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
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

    gate = commands.add_parser("gate", help="decide whether a pull request is reviewed (caps)")
    gate.add_argument("--repo", type=_repo, required=True)
    gate.add_argument("--pr", type=_positive, required=True)
    gate.add_argument("--sha", type=_sha, required=True)
    gate.add_argument("--app-slug", type=_slug, required=True)
    gate.add_argument("--run-id", type=_positive, required=True)
    gate.add_argument("--run-attempt", type=_positive, required=True)
    gate.add_argument("--output", type=Path, required=True, help="the step's GITHUB_OUTPUT")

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
        choices=("success", "failure", "cancelled", "skipped", ""),
        default="",
        help="the outcome of the model job's review step: skipped when setup failed first",
    )
    drop = commands.add_parser("drop-record", help="delete this run's raw record artifact")
    drop.add_argument("--repo", type=_repo, required=True)
    drop.add_argument("--run-id", type=_positive, required=True)
    eval_command.add_parser(commands)
    return parser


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
            api, args.repo, args.pr, args.sha, args.app_slug, args.run_id, args.run_attempt, today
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
        )
        counts = f"{facts.rounds} rounds, {facts.daily} today"
    with args.output.open("a", encoding="utf-8") as out:
        out.write(f"decision={decision.decision}\nreason={decision.reason}\n")
        out.write(f"attempt={args.run_attempt}\n")
    print(f"crew-v2 gate: {decision.decision} ({decision.reason or 'ok'}); {counts}")
    return 0


def _record_for(args: argparse.Namespace) -> RunRecord:
    if args.decision == "capped":
        reason = args.reason if args.reason in REASONS else "capped"
        return RunRecord(outcome=Outcome.CANNOT_RUN, reason=reason, head=args.sha)
    if args.model_job == "skipped":
        # The gate said review, yet the model job did not run: "Re-run failed jobs"
        # reused an earlier attempt's gate, and the model job refuses a stale gate.
        return RunRecord(outcome=Outcome.CANNOT_RUN, reason="stale_gate", head=args.sha)
    if args.model_attempt == 0:
        # The model job ran no step (cancelled while queued, no runner): any record
        # in the artifact is an earlier attempt's, so none is read, and no model ran.
        return invalid_record(args.sha, "no_record", "the model job ran no step")
    if not args.record.is_file() or not args.record.read_bytes().strip():
        # The model job starts with an empty record, so an attempt that dies early
        # replaces an earlier attempt's record instead of reposting it.
        record = invalid_record(args.sha, "no_record", "the model job left no record")
    else:
        try:
            record = load_record(args.record.read_text(encoding="utf-8"), args.sha)
        except RecordError as error:
            record = invalid_record(args.sha, "invalid_record", str(error))
        except UnicodeDecodeError:
            record = invalid_record(args.sha, "invalid_record", "the record is not UTF-8")
        else:
            # The record cannot say it skipped the model unless its outcome is one
            # that never calls it, or the API refused it before any token: the model
            # job ran, so count the round.
            record.model_called = record.model_called or not _no_model_outcome(record)
            return record
    # The model job may have paid for a run even though its record is unusable:
    # count it as a round, so the cap cannot be got round by a lost record. A review
    # step that never ran (checkout, uv sync or the fetch failed) called no model.
    record.model_called = args.model_job != "skipped" and args.review_step != "skipped"
    return record


NO_MODEL_OUTCOMES = {
    (Outcome.PASS, "no reviewable changes"),
    (Outcome.INCOMPLETE, "too_large"),
    (Outcome.CANNOT_RUN, "no_api_key"),
    (Outcome.CANNOT_RUN, "conflicting_credentials"),
}


def _no_model_outcome(record: RunRecord) -> bool:
    # A crash before the model (a bad config on main, a git error) says so itself:
    # review() sets model_called just before the call. The daily count reads the same flag.
    if record.outcome in (Outcome.PROTECTED, Outcome.CRASHED):
        return True
    if (
        record.outcome is Outcome.CANNOT_RUN
        and record.reason in REFUSAL_REASONS
        and record.spent_nothing
    ):
        return True  # the API refused the run before any token: nothing was spent
    return (record.outcome, record.reason) in NO_MODEL_OUTCOMES


RECORD_ARTIFACT = "review-record"


def drop_record(args: argparse.Namespace) -> int:
    """Delete the run's raw record: artifacts on a public repository are public (0019)."""
    try:
        api = GitHub(os.environ.get(TOKEN_ENV, ""))
        artifacts = api.paged(
            f"/repos/{args.repo}/actions/runs/{args.run_id}/artifacts", {}, key="artifacts"
        )
        ids = [  # one per model attempt: review-record-<attempt>
            a["id"]
            for a in dicts(artifacts)
            if str(a.get("name", "")).startswith(RECORD_ARTIFACT) and isinstance(a.get("id"), int)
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


def post_check(args: argparse.Namespace, poster: Poster | None = None) -> int:
    token = os.environ.get(TOKEN_ENV, "")
    record = _record_for(args)
    if record.outcome not in VERDICTS and _head_has_verdict(args, token):
        # A re-run that could not review must not post a newer failing check over a
        # verdict: the gate would skip every later run, and the head would stay red.
        print(f"crew-v2 post-check: {record.outcome} not posted; the head has a verdict")
        return 0
    payload = check_run(record, args.sha, args.run_id, args.model_attempt)
    secrets = [token, os.environ.get(CLIENT_ID_ENV, "")]
    rules = screen(payload, secrets, load_scanner(), record)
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
