"""A sweep: each case is reviewed once, judged, and written to disk as it finishes.

Results live in <out>/<model>/records/<case>.json and judgements/<case>.json,
so a crash or a stop loses nothing and a rerun only does what is missing. The
report is computed from those files alone.

Stops: a sweep never starts a review that could take its spend past
max_sweep_usd, and it ends at the first budget error (0009). A run that hits
a cap is recorded as not finished, never as a miss (0010).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

from crew_v2.evals.cases import Case, EvalSet
from crew_v2.evals.judge import Judge
from crew_v2.evals.materialise import materialise
from crew_v2.reviewer.issue import StaticIssueSource
from crew_v2.reviewer.options import DEFAULT_BASE_URL
from crew_v2.reviewer.record import Outcome, RunRecord
from crew_v2.reviewer.review import ReviewRequest, review

EVAL_RUN_USD = 2.00  # per-run cap for evals: higher than live (0010)
STOPS = ("credit_low", "workspace_limit", "spend_limit")

Reviewer = Callable[[Case, ReviewRequest], Awaitable[RunRecord]]
Log = Callable[[str], None]


async def live_reviewer(case: Case, request: ReviewRequest) -> RunRecord:
    return await review(request)


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", model)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def read_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Sweep:
    out: Path  # <out>/<model>
    model: str
    api_key: str
    max_run_usd: float | None
    max_sweep_usd: float
    base_url: str = DEFAULT_BASE_URL

    @property
    def records(self) -> Path:
        return self.out / "records"

    @property
    def judgements(self) -> Path:
        return self.out / "judgements"


def spent(out: Path) -> float:
    """Recomputed cost so far: reviews plus judgements."""
    total = 0.0
    for path in sorted((out / "records").glob("*.json")):
        total += float(read_json(path).get("cost_usd") or 0.0)
    for path in sorted((out / "judgements").glob("*.json")):
        total += float(read_json(path).get("judge_cost_usd") or 0.0)
    return total


def done(record: Mapping[str, Any]) -> bool:
    """A budget stop is retried on the next sweep; every other outcome stands."""
    return not (record.get("outcome") == Outcome.CANNOT_RUN and record.get("reason") in STOPS)


@dataclass
class SweepResult:
    reviewed: int = 0
    judged: int = 0
    stopped: str = ""


async def run_sweep(
    eval_set: EvalSet,
    cases: tuple[Case, ...],
    sweep: Sweep,
    reviewer: Reviewer,
    judge: Judge,
    log: Log = print,
) -> SweepResult:
    result = SweepResult()
    for case in cases:
        record_path = sweep.records / f"{case.id}.json"
        judgement_path = sweep.judgements / f"{case.id}.json"
        record = read_json(record_path) if record_path.exists() else None
        if record is None or not done(record):
            used = spent(sweep.out)
            if used + (sweep.max_run_usd or 0.0) > sweep.max_sweep_usd:
                result.stopped = f"sweep budget: ${used:.2f} spent of ${sweep.max_sweep_usd:.2f}"
                break
            judgement_path.unlink(missing_ok=True)
            with tempfile.TemporaryDirectory(prefix="crew-v2-eval-") as tmp:
                change = materialise(eval_set.project, case.patch, Path(tmp, "repo"))
                request = ReviewRequest(
                    repo=change.repo,
                    base=change.base,
                    head=change.head,
                    api_key=sweep.api_key,
                    issue=StaticIssueSource(case.issue),
                    model=sweep.model,
                    max_budget_usd=sweep.max_run_usd,
                    base_url=sweep.base_url,
                )
                run = await reviewer(case, request)
            record = cast(dict[str, Any], json.loads(run.to_json()))
            write_json(record_path, record)
            result.reviewed += 1
            cost = run.cost_usd or 0.0
            log(f"{case.id}: {run.outcome}{' (' + run.reason + ')' if run.reason else ''} ${cost:.4f}")
            if not done(record):
                result.stopped = f"budget stop: {run.reason}"
                break
        if not judgement_path.exists():
            judgement = await judge(case, record)
            write_json(judgement_path, asdict(judgement))
            result.judged += 1
    return result
