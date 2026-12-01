"""The command line: crew-v2 review ... and crew-v2 eval ..."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from crew_v2.evals import command as eval_command
from crew_v2.reviewer.issue import FileIssueSource, IssueSource, StaticIssueSource
from crew_v2.reviewer.record import Outcome
from crew_v2.reviewer.review import DEFAULT_MODEL, LIVE_BUDGET_USD, ReviewRequest, review


def main(argv: Sequence[str] | None = None) -> int:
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
    eval_command.add_parser(commands)
    args = parser.parse_args(argv)
    if args.command == "eval":
        return eval_command.main(args)

    issue: IssueSource = (
        FileIssueSource(args.issue_file) if args.issue_file else StaticIssueSource(None)
    )
    request = ReviewRequest(
        repo=args.repo,
        base=args.base,
        head=args.head,
        api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        issue=issue,
        model=args.model,
        max_budget_usd=args.max_budget_usd,
    )
    record = asyncio.run(review(request))
    args.record.write_text(record.to_json() + "\n", encoding="utf-8")
    print(f"crew-v2: {record.outcome}{': ' + record.reason if record.reason else ''}")
    return 0 if record.outcome is Outcome.PASS else 1


if __name__ == "__main__":
    sys.exit(main())
