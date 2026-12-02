"""crew-v2 eval run | report.

Without --live or --fake, run only prints what a live sweep would cost at most.
A live sweep reads the eval key from a keychain item (0009) and passes it to
the SDK explicitly; it never goes into this process's environment.
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
from pathlib import Path
from typing import Any

from crew_v2.evals.cases import CaseError, load_set
from crew_v2.evals.compare import compare, render_comparison
from crew_v2.evals.fakes import fake_reviewer
from crew_v2.evals.judge import DEFAULT_JUDGE_MODEL, JUDGE_BUDGET_USD, LineJudge, ModelJudge
from crew_v2.evals.report import build_report, render
from crew_v2.evals.run import EVAL_RUN_USD, Sweep, live_reviewer, run_sweep, slug
from crew_v2.reviewer.prices import PRICES
from crew_v2.reviewer.review import DEFAULT_MODEL

KEYCHAIN_SERVICE = "crew-v2-eval"


class KeychainError(RuntimeError):
    pass


def keychain_key(service: str) -> str:
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        raise KeychainError("no 'security' command: the eval key lives in a macOS keychain") from None
    key = result.stdout.strip()
    if result.returncode or not key:
        raise KeychainError(f"no keychain item named {service!r}")
    return key


def add_parser(commands: Any) -> None:
    ev = commands.add_parser("eval", help="run or report an eval sweep")
    sub = ev.add_subparsers(dest="eval_command", required=True)
    run = sub.add_parser("run", help="review every case, judge it, write a report")
    run.add_argument("--set", type=Path, default=Path("evals/public"), dest="set_path")
    run.add_argument("--out", type=Path, required=True, help="results directory")
    run.add_argument("--model", default=DEFAULT_MODEL)
    run.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    run.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    run.add_argument("--max-run-usd", type=float, default=EVAL_RUN_USD)
    run.add_argument("--max-sweep-usd", type=float, help="the sweep's hard stop (live only)")
    run.add_argument("--keychain-service", default=KEYCHAIN_SERVICE)
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="spend money: call the models")
    mode.add_argument("--fake", action="store_true", help="offline: fake reviewer and judge")
    report = sub.add_parser("report", help="print the report for each model in a directory")
    report.add_argument("--out", type=Path, required=True)
    compare = sub.add_parser("compare", help="compare two sweeps case by case (paired)")
    compare.add_argument("a", type=Path, help="one model's results: <out>/<model>")
    compare.add_argument("b", type=Path, help="another model's, or another run's")
    compare.add_argument(
        "--at",
        choices=("any", "should-fix", "must-fix"),
        default="any",
        help="the minimum severity a catch is counted at (default: any)",
    )


def main(args: argparse.Namespace) -> int:
    if args.eval_command == "report":
        return _report(args.out)
    if args.eval_command == "compare":
        return _compare(args.a, args.b, args.at.replace("-", "_"))
    try:
        eval_set = load_set(args.set_path)
        cases = eval_set.select([c for c in args.cases.split(",") if c])
    except CaseError as error:
        print(f"crew-v2 eval: {error}")
        return 2
    seeded = sum(1 for c in cases if c.seeded)
    worst = len(cases) * args.max_run_usd + seeded * JUDGE_BUDGET_USD
    if args.fake:
        print(f"{len(cases)} cases ({seeded} seeded), offline: fake reviewer and judge, no cost")
    else:
        print(
            f"{len(cases)} cases ({seeded} seeded) on {args.model}, judged by "
            f"{args.judge_model}: at most ${worst:.2f} at ${args.max_run_usd:.2f} a run "
            f"(the SDK cap is an estimate and can overshoot)"
        )
    if not (args.live or args.fake):
        print("nothing run: add --live --max-sweep-usd N to spend, or --fake to try it offline")
        return 0
    if args.live and args.max_sweep_usd is None:
        print("crew-v2 eval: a live sweep needs --max-sweep-usd")
        return 2
    unpriced = [m for m in (args.model, args.judge_model) if m not in PRICES]
    if args.live and unpriced:
        print(f"crew-v2 eval: no price for {', '.join(unpriced)}: the sweep budget would be blind")
        return 2
    model = "fake" if args.fake else args.model
    if args.fake:
        key, reviewer, judge = "", fake_reviewer, LineJudge()
    else:
        try:
            key = keychain_key(args.keychain_service)
        except KeychainError as error:
            print(f"crew-v2 eval: {error}")
            return 2
        reviewer, judge = live_reviewer, ModelJudge(key, args.judge_model)
    sweep = Sweep(
        out=args.out / slug(model),
        model=model,
        api_key=key,
        max_run_usd=args.max_run_usd,
        max_sweep_usd=args.max_sweep_usd if args.live else float("inf"),
    )
    result = asyncio.run(run_sweep(eval_set, cases, sweep, reviewer, judge))
    if result.stopped:
        print(f"stopped: {result.stopped}")
    text = render(build_report(sweep.out))
    sweep.out.mkdir(parents=True, exist_ok=True)  # a sweep that ran nothing has no folder yet
    (sweep.out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return 1 if result.stopped else 0


def _compare(a: Path, b: Path, at: str = "any") -> int:
    missing = [str(p) for p in (a, b) if not (p / "judgements").is_dir()]
    if missing:
        print(f"crew-v2 eval: no judgements under {', '.join(missing)}")
        return 2
    print(render_comparison(compare(a, b, at)))
    return 0


def _report(out: Path) -> int:
    models = sorted(p for p in out.iterdir() if (p / "records").is_dir()) if out.is_dir() else []
    if not models:
        print(f"crew-v2 eval: no results under {out}")
        return 2
    for model in models:
        print(render(build_report(model)))
    return 0
