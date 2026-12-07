import itertools
from typing import Any

import pytest

from crew_v2.github.check import CHECK_NAME
from crew_v2.github.gate import (
    MAX_PR_COMMITS,
    MODEL_JOB,
    MODEL_STEP,
    app_checks,
    decide,
    gather,
    model_job_ran,
    model_rounds,
)

SLUG = "crew-v2-reviewer"
RAN = {"steps": [{"name": MODEL_STEP, "conclusion": "success"}]}  # a job that called the model
HEAD = "h" * 40


RUN_IDS = itertools.count(1)


def check(
    outcome: str,
    ran: bool = True,
    slug: str = SLUG,
    name: str = CHECK_NAME,
    run: int = 0,
    attempt: int = 1,
) -> dict[str, Any]:
    """One check; each gets its own workflow run id unless one is given."""
    run_id = run or next(RUN_IDS)
    return {
        "name": name,
        "app": {"slug": slug},
        "external_id": f"crew-v2:{outcome}:{'model' if ran else 'nomodel'}:{run_id}:{attempt}",
    }


@pytest.mark.parametrize("outcome", ["pass", "fail", "protected", "incomplete"])
def test_a_verdict_on_the_head_skips(outcome: str) -> None:
    assert decide([check(outcome)], 0, 0).decision == "skip"


@pytest.mark.parametrize("outcome", ["cannot_run", "crashed"])
def test_no_verdict_can_be_retried(outcome: str) -> None:
    assert decide([check(outcome)], 0, 0).decision == "review"


def test_other_apps_and_names_are_ignored() -> None:
    runs = [check("pass", slug="someone-else"), check("pass", name="crew-v2 review (copy)")]
    runs.append({"name": CHECK_NAME, "app": None, "external_id": "crew-v2:pass:model:1:1"})
    assert app_checks(runs, SLUG) == []


def test_caps_in_order() -> None:
    assert decide([], 3, 0).reason == "round_cap"
    assert decide([], 2, 10).reason == "daily_cap"
    assert decide([], 3, 10).reason == "round_cap"
    assert decide([check("pass")], 3, 10).decision == "skip"
    assert decide([], 2, 9).decision == "review"


@pytest.mark.parametrize(
    ("job", "counts"),
    [
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "success", **RAN}, True),
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "failure", **RAN}, True),
        ({"name": MODEL_JOB, "status": "in_progress", "conclusion": None}, True),
        ({"name": MODEL_JOB, "status": "queued", "conclusion": None}, False),
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "skipped"}, False),
        ({"name": "review: gate", "status": "completed", "conclusion": "success"}, False),
        # A called workflow's jobs, as the caller's run lists them (0020).
        ({"name": "review / review: model", "status": "in_progress", "conclusion": None}, True),
        (
            {"name": "crew / review: model", "status": "completed", "conclusion": "success", **RAN},
            True,
        ),
        ({"name": "review / review: gate", "status": "in_progress", "conclusion": None}, False),
        ({"name": "review: model (copy)", "status": "in_progress", "conclusion": None}, False),
        ({"name": None, "status": "in_progress", "conclusion": None}, False),
    ],
)
def test_model_jobs_that_count(job: dict[str, Any], counts: bool) -> None:
    assert model_job_ran(job) is counts


class FakeAPI:
    def __init__(self, pages: dict[str, Any]) -> None:
        self.pages = pages
        self.calls: list[tuple[str, dict[str, str]]] = []

    def paged(self, path: str, params: dict[str, str], key: str | None = None) -> list[Any]:
        self.calls.append((path, params))
        data = self.pages.get(path, {key: []} if key else [])
        return data[key] if key else data


def test_gather_counts_rounds_and_todays_model_jobs() -> None:
    repo = "o/r"
    old = "o" * 40
    api = FakeAPI(
        {
            f"/repos/{repo}/commits/{HEAD}/check-runs": {"check_runs": [check("crashed", False)]},
            f"/repos/{repo}/commits/{old}/check-runs": {
                "check_runs": [check("fail"), check("fail"), check("protected", False)]
            },
            f"/repos/{repo}/pulls/7/commits": [{"sha": old}, {"sha": HEAD}],
            f"/repos/{repo}/actions/workflows/review.yml/runs": {
                "workflow_runs": [
                    {"id": 1},
                    {"id": 2},
                    {"id": 3},
                    {"id": 99, "created_at": "2026-12-03T08:00:00Z"},
                ]
            },
            f"/repos/{repo}/actions/runs/3/jobs": {
                "jobs": [  # yesterday's run: one model job yesterday, one re-run today
                    {
                        "name": MODEL_JOB,
                        "status": "completed",
                        "conclusion": "success",
                        "started_at": "2026-12-02T23:58:00Z",
                        **RAN,
                    },
                    {
                        "name": MODEL_JOB,
                        "status": "completed",
                        "conclusion": "failure",
                        "started_at": "2026-12-03T00:02:00Z",
                        **RAN,
                    },
                ]
            },
            f"/repos/{repo}/actions/runs/1/jobs": {
                "jobs": [
                    {
                        "name": MODEL_JOB,
                        "status": "completed",
                        "conclusion": "success",
                        "started_at": "2026-12-03T09:00:00Z",
                        **RAN,
                    },
                    {"name": "review: gate", "status": "completed", "conclusion": "success"},
                ]
            },
            f"/repos/{repo}/actions/runs/2/jobs": {
                "jobs": [{"name": MODEL_JOB, "status": "completed", "conclusion": "skipped"}]
            },
            f"/repos/{repo}/actions/runs/99/jobs": {
                "jobs": [
                    {
                        "name": MODEL_JOB,
                        "status": "completed",
                        "conclusion": "success",
                        "run_attempt": 1,
                        "started_at": "2026-12-03T08:01:00Z",
                        **RAN,
                    },
                    {"name": MODEL_JOB, "status": "queued", "conclusion": None, "run_attempt": 2},
                ]
            },
        }
    )
    head_checks, rounds, daily, old_run, too_many = gather(
        api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=2, today="2026-12-03"
    )
    assert len(head_checks) == 1
    assert rounds == 2  # two model runs on the old commit; the head's crash had no model
    assert daily == 3  # run 1, run 3's job today, this run's earlier attempt; not this one
    assert not old_run and not too_many
    assert (f"/repos/{repo}/actions/runs/1/jobs", {"filter": "all"}) in api.calls
    assert (
        f"/repos/{repo}/actions/workflows/review.yml/runs",
        {"created": ">=2026-12-02"},
    ) in api.calls
    assert decide(head_checks, rounds, daily).decision == "review"


def test_a_reposted_check_counts_its_run_once() -> None:
    assert model_rounds([check("fail", run=5), check("fail", run=5), check("fail", run=6)]) == 2
    assert model_rounds([check("protected", ran=False, run=7)]) == 0


def test_each_model_attempt_is_a_round() -> None:
    checks = [check("crashed", run=5, attempt=1), check("crashed", run=5, attempt=2)]
    assert model_rounds([*checks, check("crashed", run=5, attempt=2)]) == 2


@pytest.mark.parametrize(
    ("attempt", "created", "old"),
    [
        (1, "2026-12-02T23:59:00Z", False),  # a first attempt is never a re-run
        (2, "2026-12-03T01:00:00Z", False),
        (2, "2026-12-02T23:59:00Z", True),
        (2, None, True),  # created before yesterday: not in the list
    ],
)
def test_a_rerun_of_an_older_run_is_refused(attempt: int, created: str | None, old: bool) -> None:
    repo = "o/r"
    runs = [{"id": 99, "created_at": created}] if created else []
    api = FakeAPI({f"/repos/{repo}/actions/workflows/review.yml/runs": {"workflow_runs": runs}})
    facts = gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=attempt, today="2026-12-03")
    assert facts.old_run is old
    assert decide([], 0, 0, facts.old_run).reason == ("old_run" if old else "")


@pytest.mark.parametrize(
    ("job", "counted"),
    [
        (
            {
                "status": "completed",
                "conclusion": "success",
                "started_at": "2026-12-03T01:00:00Z",
                **RAN,
            },
            True,
        ),
        ({"status": "in_progress", "conclusion": None, "started_at": None}, True),
        ({"status": "queued", "conclusion": None}, False),  # its gate may yet skip it
        ({"status": "queued", "conclusion": None, "started_at": "2026-12-03T09:00:00Z"}, False),
        ({"status": "completed", "conclusion": "cancelled"}, False),  # cancelled while queued
        (
            {
                "status": "completed",
                "conclusion": "cancelled",
                "started_at": "2026-12-03T09:00:00Z",
                "steps": [],
            },
            False,
        ),
        (
            {"status": "completed", "conclusion": "success", "started_at": "2026-12-02T23:00:00Z"},
            False,
        ),
    ],
)
def test_only_model_jobs_that_ran_today_count(job: dict[str, Any], counted: bool) -> None:
    repo = "o/r"
    api = FakeAPI(
        {
            f"/repos/{repo}/actions/workflows/review.yml/runs": {"workflow_runs": [{"id": 5}]},
            f"/repos/{repo}/actions/runs/5/jobs": {"jobs": [{"name": MODEL_JOB, **job}]},
        }
    )
    facts = gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=1, today="2026-12-03")
    assert facts.daily == (1 if counted else 0)


def test_runs_whose_jobs_were_all_skipped_are_not_listed() -> None:
    repo = "o/r"
    api = FakeAPI(
        {
            f"/repos/{repo}/actions/workflows/review.yml/runs": {
                "workflow_runs": [{"id": 5, "conclusion": "skipped", "run_attempt": 1}, {"id": 6}]
            },
            f"/repos/{repo}/actions/runs/6/jobs": {"jobs": []},
        }
    )
    gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=1, today="2026-12-03")
    listed = [p for p, _ in api.calls if p.endswith("/jobs")]
    assert listed == [f"/repos/{repo}/actions/runs/6/jobs"]


def test_a_skipped_rerun_still_counts_its_earlier_attempts() -> None:
    # Another user's re-run skips every job, so the run reads "skipped"; its first
    # attempt called the model today and still counts.
    repo = "o/r"
    first = {
        "name": MODEL_JOB,
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        "started_at": "2026-12-03T09:00:00Z",
        **RAN,
    }
    rerun = {"name": MODEL_JOB, "status": "completed", "conclusion": "skipped", "run_attempt": 2}
    api = FakeAPI(
        {
            f"/repos/{repo}/actions/workflows/review.yml/runs": {
                "workflow_runs": [{"id": 5, "conclusion": "skipped", "run_attempt": 2}]
            },
            f"/repos/{repo}/actions/runs/5/jobs": {"jobs": [first, rerun]},
        }
    )
    facts = gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=1, today="2026-12-03")
    assert facts.daily == 1


def test_rounds_stop_at_the_cap_newest_commit_first() -> None:
    repo = "o/r"
    shas = [c * 40 for c in "abcdef"]
    pages: dict[str, Any] = {f"/repos/{repo}/pulls/7/commits": [{"sha": s} for s in shas]}
    for sha in shas:
        pages[f"/repos/{repo}/commits/{sha}/check-runs"] = {"check_runs": [check("fail")]}
    api = FakeAPI(pages)
    facts = gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=1, today="2026-12-03")
    assert facts.rounds == 3
    listed = [p for p, _ in api.calls if p.endswith("/check-runs") and HEAD not in p]
    assert listed == [
        f"/repos/{repo}/commits/{s}/check-runs" for s in ("f" * 40, "e" * 40, "d" * 40)
    ]


def test_too_many_commits_goes_to_the_owner() -> None:
    repo = "o/r"
    commits = [{"sha": f"{i:040x}"} for i in range(MAX_PR_COMMITS)]
    api = FakeAPI({f"/repos/{repo}/pulls/7/commits": commits})
    facts = gather(api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=1, today="2026-12-03")
    assert facts.too_many_commits
    assert decide([], 0, 0, False, True).reason == "too_many_commits"
    assert len([p for p, _ in api.calls if p.endswith("/check-runs")]) == 1  # the head only


@pytest.mark.parametrize(
    ("steps", "counted"),
    [
        ([{"name": MODEL_STEP, "conclusion": "success"}], True),
        ([{"name": MODEL_STEP, "conclusion": "skipped"}], False),  # protected, too large
        ([{"name": "Set up job", "conclusion": "failure"}], True),  # may have called it
        ([], False),  # never got a runner
    ],
)
def test_a_model_job_counts_only_if_it_called_the_model(
    steps: list[dict[str, Any]], counted: bool
) -> None:
    job = {"name": MODEL_JOB, "status": "completed", "conclusion": "success", "steps": steps}
    assert model_job_ran(job) is counted


def test_gather_reads_the_callers_workflow_and_its_round_cap() -> None:
    repo = "o/r"
    shas = [c * 40 for c in "abcdefg"]
    pages: dict[str, Any] = {f"/repos/{repo}/pulls/7/commits": [{"sha": s} for s in shas]}
    for sha in shas:
        pages[f"/repos/{repo}/commits/{sha}/check-runs"] = {"check_runs": [check("fail")]}
    pages[f"/repos/{repo}/actions/workflows/crew-review.yml/runs"] = {"workflow_runs": [{"id": 5}]}
    called = {
        "name": "review / " + MODEL_JOB,
        "status": "completed",
        "conclusion": "success",
        "started_at": "2026-12-03T09:00:00Z",
        **RAN,
    }
    pages[f"/repos/{repo}/actions/runs/5/jobs"] = {"jobs": [called]}
    api = FakeAPI(pages)
    facts = gather(
        api,
        repo,
        7,
        HEAD,
        SLUG,
        run_id=99,
        run_attempt=1,
        today="2026-12-03",
        max_rounds=5,
        workflow_file="crew-review.yml",
    )
    assert facts.rounds == 5 and facts.daily == 1
    assert decide([], facts.rounds, facts.daily, max_rounds=5).reason == "round_cap"
    assert decide([], 4, 29, max_rounds=5, max_daily=30).decision == "review"
    assert decide([], 4, 30, max_rounds=5, max_daily=30).reason == "daily_cap"
