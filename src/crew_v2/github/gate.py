"""The trusted workflow's run caps (0008, 0009, 0019): pure decisions over API lists.

Order: no run on a commit that already has a verdict (skip, nothing posted);
then at most max_rounds model rounds per pull request; then at most max_daily
model runs a day (by default 3 and 10, this repository's; a consumer's workflow
passes its own). A capped run still gets a check, posted as cannot_run.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, NamedTuple, Protocol, cast

from crew_v2.github.check import CHECK_NAME, MAX_DAILY, MAX_ROUNDS, VERDICTS, parse_external_id

WORKFLOW_FILE = "review.yml"  # the file whose runs are counted: the caller's, when called
MODEL_JOB = "review: model"
# A called workflow's jobs are named "<caller job id> / <job name>" (0020).
CALLED_SUFFIX = " / " + MODEL_JOB
MODEL_STEP = "The model was called"  # skipped when the run ended before the model
# GitHub lists at most 250 of a pull request's commits; the gate walks at most 100,
# one API call each, and a longer pull request goes to the owner.
MAX_PR_COMMITS = 100


@dataclass(frozen=True)
class Decision:
    decision: str  # review, skip or capped
    reason: str


def dicts(items: Iterable[Any]) -> list[dict[str, Any]]:
    """The items of an API list that are objects."""
    return [cast(dict[str, Any], item) for item in items if isinstance(item, dict)]


def app_checks(check_runs: Iterable[Any], app_slug: str) -> list[dict[str, Any]]:
    """The review checks posted by the reviewer's own app; same-named others are ignored."""
    out: list[dict[str, Any]] = []
    for run in dicts(check_runs):
        app = dicts([run.get("app")])
        if run.get("name") == CHECK_NAME and app and app[0].get("slug") == app_slug:
            out.append(run)
    return out


def has_verdict(checks: Iterable[dict[str, Any]]) -> bool:
    """A verdict is pass, fail, protected or incomplete; cannot_run and crashed may be retried."""
    for run in checks:
        parsed = parse_external_id(run.get("external_id"))
        if parsed and parsed[0] in VERDICTS:
            return True
    return False


def model_rounds(checks: Iterable[dict[str, Any]]) -> int:
    """Model runs, each (workflow run, model attempt) once however often its check was posted."""
    runs = {
        (p[2], p[3]) for run in checks if (p := parse_external_id(run.get("external_id"))) and p[1]
    }
    return len(runs)


def model_job_ran(job: dict[str, Any]) -> bool:
    """A model job that called, or may yet call, the model.

    A job counts while it runs, not while it is queued (its gate may yet skip it).
    A finished job counts only if its "model was called" step ran: a protected,
    too large or empty change ends before the model, and a run the API refused
    before any token spent nothing (0019); both cost nothing. A job with no steps
    never got a runner. The job is this workflow's own, or the reusable workflow's
    as a caller lists it (0020).
    """
    name = job.get("name")
    if not isinstance(name, str) or not (name == MODEL_JOB or name.endswith(CALLED_SUFFIX)):
        return False
    if job.get("status") != "completed":
        return job.get("status") == "in_progress"
    if job.get("conclusion") == "skipped":
        return False
    steps = dicts(job.get("steps") or [])
    if not steps:
        return False
    step = next((s for s in steps if s.get("name") == MODEL_STEP), None)
    return step is None or step.get("conclusion") != "skipped"


def decide(
    head_checks: list[dict[str, Any]],
    rounds: int,
    daily: int,
    old_run: bool = False,
    too_many_commits: bool = False,
    max_rounds: int = MAX_ROUNDS,
    max_daily: int = MAX_DAILY,
) -> Decision:
    if has_verdict(head_checks):
        return Decision("skip", "the head commit already has a verdict")
    if old_run:
        return Decision("capped", "old_run")
    if too_many_commits:
        return Decision("capped", "too_many_commits")
    if rounds >= max_rounds:
        return Decision("capped", "round_cap")
    if daily >= max_daily:
        return Decision("capped", "daily_cap")
    return Decision("review", "")


def _attempt(job: dict[str, Any]) -> int:
    attempt = job.get("run_attempt")
    return attempt if isinstance(attempt, int) else 1


class Reader(Protocol):
    def paged(self, path: str, params: dict[str, str], key: str | None = None) -> list[Any]: ...


def head_checks(api: Reader, repo: str, sha: str, app_slug: str) -> list[dict[str, Any]]:
    """The reviewer app's checks on one commit."""
    return _checks(api, repo, sha, app_slug)


def _checks(api: Reader, repo: str, sha: str, app_slug: str) -> list[dict[str, Any]]:
    runs = api.paged(
        f"/repos/{repo}/commits/{sha}/check-runs",
        {"check_name": CHECK_NAME, "filter": "all"},
        key="check_runs",
    )
    return app_checks(runs, app_slug)


class Facts(NamedTuple):
    head_checks: list[dict[str, Any]]
    rounds: int  # model runs on the pull request's current commits
    daily: int  # model jobs started today (UTC), this attempt left out
    old_run: bool  # a re-run of a run created before today
    too_many_commits: bool = False


def gather(
    api: Reader,
    repo: str,
    pr: int,
    sha: str,
    app_slug: str,
    run_id: int,
    run_attempt: int,
    today: str,
    max_rounds: int = MAX_ROUNDS,
    workflow_file: str = WORKFLOW_FILE,
) -> Facts:
    """What the gate decides on, read from GitHub.

    Rounds are counted on the pull request's current commits, so a rebase
    starts the count again (0018: a rebased re-review is not a round). Model
    jobs are counted by the day they started, over every attempt of the runs
    created since yesterday; for this run, only its earlier attempts. A re-run
    keeps its run's creation date, so a re-run of an older run is refused
    rather than counted (0019). Runs are read from workflow_file: the workflow
    that calls the reviewer, on a consumer (0020).
    """
    head_checks = _checks(api, repo, sha, app_slug)
    commits = api.paged(f"/repos/{repo}/pulls/{pr}/commits", {})
    if len(commits) >= MAX_PR_COMMITS:
        # Counting rounds costs one call per commit, and past 250 GitHub lists only
        # the oldest, missing the recent heads: the pull request goes to the owner (0019).
        return Facts(head_checks, 0, 0, False, too_many_commits=True)
    pr_checks: list[dict[str, Any]] = []
    # Newest first, and stop at the cap: one listing per commit is the gate's main
    # API cost, and a round sits on a commit that was the head when it ran.
    for commit in reversed(dicts(commits)):
        commit_sha = commit.get("sha")
        if isinstance(commit_sha, str):
            checks = head_checks if commit_sha == sha else _checks(api, repo, commit_sha, app_slug)
            pr_checks.extend(checks)
            if model_rounds(pr_checks) >= max_rounds:
                break
    rounds = model_rounds(pr_checks)
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    runs = dicts(
        api.paged(
            f"/repos/{repo}/actions/workflows/{workflow_file}/runs",
            {"created": f">={yesterday}"},
            key="workflow_runs",
        )
    )
    this_run = next((run for run in runs if run.get("id") == run_id), None)
    created = str(this_run.get("created_at") or "") if this_run else ""
    old_run = run_attempt > 1 and not created.startswith(today)
    daily = 0
    for run in runs:
        if not isinstance(run.get("id"), int):
            continue
        if run.get("conclusion") == "skipped" and run.get("run_attempt") == 1:
            # Every job skipped (another label, a draft): none ran. A run's conclusion
            # is its latest attempt's, so a skipped re-run is read job by job: an
            # earlier attempt may have called the model.
            continue
        jobs = dicts(
            api.paged(f"/repos/{repo}/actions/runs/{run['id']}/jobs", {"filter": "all"}, key="jobs")
        )
        if run["id"] == run_id:
            jobs = [job for job in jobs if _attempt(job) < run_attempt]
        daily += sum(1 for job in jobs if model_job_ran(job) and _started_on(job, today))
    return Facts(head_checks, rounds, daily, old_run)


def _started_on(job: dict[str, Any], today: str) -> bool:
    """A job that started today, or is running now; a queued one may yet be skipped."""
    started = job.get("started_at")
    return job.get("status") == "in_progress" or (
        isinstance(started, str) and started.startswith(today)
    )
