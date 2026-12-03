from typing import Any

import pytest

from crew_v2.github.check import CHECK_NAME
from crew_v2.github.gate import MODEL_JOB, app_checks, decide, gather, model_job_ran

SLUG = "crew-v2-reviewer"
HEAD = "h" * 40


def check(
    outcome: str, ran: bool = True, slug: str = SLUG, name: str = CHECK_NAME
) -> dict[str, Any]:
    return {
        "name": name,
        "app": {"slug": slug},
        "external_id": f"crew-v2:{outcome}:{'model' if ran else 'nomodel'}",
    }


@pytest.mark.parametrize("outcome", ["pass", "fail", "protected", "incomplete"])
def test_a_verdict_on_the_head_skips(outcome: str) -> None:
    assert decide([check(outcome)], 0, 0).decision == "skip"


@pytest.mark.parametrize("outcome", ["cannot_run", "crashed"])
def test_no_verdict_can_be_retried(outcome: str) -> None:
    assert decide([check(outcome)], 0, 0).decision == "review"


def test_other_apps_and_names_are_ignored() -> None:
    runs = [check("pass", slug="someone-else"), check("pass", name="crew-v2 review (copy)")]
    runs.append({"name": CHECK_NAME, "app": None, "external_id": "crew-v2:pass:model"})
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
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "success"}, True),
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "failure"}, True),
        ({"name": MODEL_JOB, "status": "in_progress", "conclusion": None}, True),
        ({"name": MODEL_JOB, "status": "completed", "conclusion": "skipped"}, False),
        ({"name": "review: gate", "status": "completed", "conclusion": "success"}, False),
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
                "workflow_runs": [{"id": 1}, {"id": 2}, {"id": 99}]
            },
            f"/repos/{repo}/actions/runs/1/jobs": {
                "jobs": [
                    {"name": MODEL_JOB, "status": "completed", "conclusion": "success"},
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
                    },
                    {"name": MODEL_JOB, "status": "queued", "conclusion": None, "run_attempt": 2},
                ]
            },
        }
    )
    head_checks, rounds, daily = gather(
        api, repo, 7, HEAD, SLUG, run_id=99, run_attempt=2, today="2026-12-03"
    )
    assert len(head_checks) == 1
    assert rounds == 2  # two model runs on the old commit; the head's crash had no model
    assert daily == 2  # run 1, and this run's earlier attempt; not this attempt
    assert (f"/repos/{repo}/actions/runs/1/jobs", {"filter": "all"}) in api.calls
    assert (
        f"/repos/{repo}/actions/workflows/review.yml/runs",
        {"created": ">=2026-12-03"},
    ) in api.calls
    assert decide(head_checks, rounds, daily).decision == "review"
