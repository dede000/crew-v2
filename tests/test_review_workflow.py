"""The trusted review workflow keeps its security properties (0006, 0007, 0018, 0019)."""

import re
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from crew_v2.github.gate import MODEL_STEP

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
REVIEW = WORKFLOWS / "review.yml"
PIN_RE = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
GUARDS = (
    "github.event.pull_request.head.repo.full_name == github.repository",
    # pull_request_target runs the base branch's copy: only main's is the trusted one
    "github.event.pull_request.base.ref == github.event.repository.default_branch",
    "github.actor == github.repository_owner",
    "github.triggering_actor == github.repository_owner",  # a re-run keeps github.actor
    "github.event.pull_request.draft == false",
    "github.event.pull_request.state == 'open'",  # labelling a closed one starts nothing
    "(github.event.action != 'labeled' || github.event.label.name == 're-review')",
)


def load(path: Path) -> dict[str, Any]:
    data = cast(dict[Any, Any], yaml.safe_load(path.read_text(encoding="utf-8")))
    if True in data:  # YAML 1.1 reads the key "on" as a boolean
        data["on"] = data.pop(True)
    return cast(dict[str, Any], data)


@pytest.fixture(scope="module")
def flow() -> dict[str, Any]:
    return load(REVIEW)


def jobs(flow: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return cast(dict[str, dict[str, Any]], flow["jobs"])


def test_trigger_is_pull_request_target_only(flow: dict[str, Any]) -> None:
    assert flow["on"] == {
        "pull_request_target": {"types": ["opened", "ready_for_review", "labeled"]}
    }


def test_no_permissions_by_default_and_one_run_per_pull_request(flow: dict[str, Any]) -> None:
    assert flow["permissions"] == {}
    concurrency = flow["concurrency"]
    assert concurrency["cancel-in-progress"] is False
    group = " ".join(str(concurrency["group"]).split())
    # A skipped event gets a group of its own, so it cannot cancel a pending review.
    assert group == (
        "review-${{ github.event.pull_request.number }}-${{ "
        "(github.event.pull_request.head.repo.full_name != github.repository "
        "|| github.event.pull_request.base.ref != github.event.repository.default_branch "
        "|| github.actor != github.repository_owner "
        "|| github.triggering_actor != github.repository_owner "
        "|| github.event.pull_request.draft "
        "|| github.event.pull_request.state != 'open' "
        "|| (github.event.action == 'labeled' && github.event.label.name != 're-review')) "
        "&& github.run_id || 'review' }}"
    )


def test_three_jobs_none_named_like_the_check(flow: dict[str, Any]) -> None:
    names = {key: job["name"] for key, job in jobs(flow).items()}
    assert names == {"gate": "review: gate", "model": "review: model", "post": "review: post"}


@pytest.mark.parametrize(
    ("job", "permissions", "environment"),
    [
        (
            "gate",
            {"contents": "read", "checks": "read", "actions": "read", "pull-requests": "read"},
            None,
        ),
        ("model", {"contents": "read"}, "review-model"),
        ("post", {"contents": "read", "actions": "write"}, "review-post"),
    ],
)
def test_job_permissions_and_environments(
    flow: dict[str, Any], job: str, permissions: dict[str, str], environment: str | None
) -> None:
    spec = jobs(flow)[job]
    assert spec["permissions"] == permissions
    assert spec.get("environment") == environment
    assert isinstance(spec["timeout-minutes"], int) and spec["timeout-minutes"] <= 20


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_every_job_is_guarded(flow: dict[str, Any], job: str) -> None:
    condition = " ".join(str(jobs(flow)[job]["if"]).split())
    for guard in GUARDS:
        assert guard in condition


def test_job_order_and_conditions(flow: dict[str, Any]) -> None:
    model, post = jobs(flow)["model"], jobs(flow)["post"]
    assert model["needs"] == "gate"
    assert str(model["if"]).startswith("needs.gate.outputs.decision == 'review'")
    assert post["needs"] == ["gate", "model"]
    condition = " ".join(str(post["if"]).split())
    assert condition.startswith("always() && needs.gate.result == 'success'")
    both = "needs.gate.outputs.decision == 'review' || needs.gate.outputs.decision == 'capped'"
    assert both in condition


def dump(value: Any) -> str:
    return str(yaml.safe_dump(value))  # pyright: ignore[reportUnknownMemberType]


def steps(flow: dict[str, Any], job: str) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], jobs(flow)[job]["steps"])


def test_secrets_only_where_they_belong(flow: dict[str, Any]) -> None:
    def secrets(job: str) -> set[str]:
        text = dump(jobs(flow)[job])
        return set(re.findall(r"secrets\.(\w+)", text))

    assert secrets("gate") == set()
    assert secrets("model") == {"ANTHROPIC_API_KEY"}
    assert secrets("post") == {"REVIEW_APP_CLIENT_ID", "REVIEW_APP_PRIVATE_KEY"}
    # The private key reaches only the token action, never a run step's environment.
    for step in steps(flow, "post"):
        if "run" in step:
            assert "REVIEW_APP_PRIVATE_KEY" not in dump(step)


def test_checkouts_are_mains_without_credentials(flow: dict[str, Any]) -> None:
    for job in ("gate", "model", "post"):
        checkout = [
            s for s in steps(flow, job) if str(s.get("uses", "")).startswith("actions/checkout@")
        ]
        assert len(checkout) == 1
        assert checkout[0]["with"]["persist-credentials"] is False
        assert "ref" not in checkout[0]["with"]  # the default branch, never the head
    model_checkout = next(
        s for s in steps(flow, "model") if str(s.get("uses", "")).startswith("actions/checkout@")
    )
    assert model_checkout["with"]["fetch-depth"] == 0


def test_no_cache_anywhere(flow: dict[str, Any]) -> None:
    for job in jobs(flow):
        for step in steps(flow, job):
            uses = str(step.get("uses", ""))
            assert not uses.startswith("actions/cache")
            if uses.startswith("astral-sh/setup-uv@"):
                assert step["with"]["enable-cache"] is False


def test_no_expression_inside_a_run_script(flow: dict[str, Any]) -> None:
    for job in jobs(flow):
        for step in steps(flow, job):
            if "run" in step:
                assert "${{" not in step["run"], step.get("name")


def test_the_model_step_keeps_a_verdict_and_the_record(flow: dict[str, Any]) -> None:
    review = next(s for s in steps(flow, "model") if "crew-v2 review" in str(s.get("run", "")))
    # Exit 1 counts as a verdict only when a record was written.
    assert (
        review["run"].rstrip().endswith('|| { [ $? -eq 1 ] && [ -s "$RUNNER_TEMP/record.json" ]; }')
    )
    first = steps(flow, "model")[0]
    assert first["run"].startswith(': > "$RUNNER_TEMP/record.json" && ')
    assert '--base "$GITHUB_SHA"' in review["run"]
    upload = next(s for s in steps(flow, "model") if "upload-artifact" in str(s.get("uses", "")))
    assert upload["if"] == "always()"
    assert upload["with"]["retention-days"] == 1  # public: the post job deletes it sooner
    # One name for every attempt: a re-run of the post job alone finds the record.
    # One artifact per model attempt: a post-only re-run finds its own attempt's record,
    # never an earlier attempt's.
    assert upload["with"]["name"] == "review-record-${{ github.run_attempt }}"
    assert upload["with"]["overwrite"] is True
    download = next(s for s in steps(flow, "post") if "download-artifact" in str(s.get("uses", "")))
    assert download["with"]["name"] == "review-record-${{ needs.model.outputs.attempt }}"


def test_the_post_step_knows_whether_the_model_ran(flow: dict[str, Any]) -> None:
    post = next(s for s in steps(flow, "post") if "post-check" in str(s.get("run", "")))
    assert post["env"]["MODEL_JOB"] == "${{ needs.model.result }}"
    assert '--model-job "$MODEL_JOB"' in post["run"]
    assert '--run-id "$GITHUB_RUN_ID"' in post["run"]
    assert post["env"]["MODEL_ATTEMPT"] == "${{ needs.model.outputs.attempt }}"
    assert '--model-attempt "$MODEL_ATTEMPT"' in post["run"]
    assert post["env"]["REVIEW_STEP"] == "${{ needs.model.outputs.review }}"
    assert '--review-step "$REVIEW_STEP"' in post["run"]


def test_the_model_job_marks_whether_it_called_the_model(flow: dict[str, Any]) -> None:
    names = [s.get("name") for s in steps(flow, "model")]
    marker = steps(flow, "model")[names.index(MODEL_STEP)]
    assert " ".join(str(marker["if"]).split()) == (
        "always() && steps.called.outputs.called != 'false'"
    )
    assert names.index("Read whether the model was called") < names.index(MODEL_STEP)
    # A review step that never ran (setup failed) called no model: no daily run.
    called = steps(flow, "model")[names.index("Read whether the model was called")]
    assert called["env"]["REVIEW_STEP"] == "${{ steps.review.outcome }}"
    assert called["run"].startswith('if [ "$REVIEW_STEP" = skipped ]; then echo "called=false"')
    # Otherwise the record is read by post-check's own rule, so both caps agree.
    assert "crew-v2 record-called" in called["run"] and "jq" not in called["run"]
    assert '--sha "$HEAD_SHA"' in called["run"]
    assert called["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    review = next(s for s in steps(flow, "model") if "crew-v2 review" in str(s.get("run", "")))
    assert review["id"] == "review"
    assert jobs(flow)["model"]["outputs"]["review"] == "${{ steps.review.outcome }}"


def test_the_post_job_deletes_the_raw_record_after_posting(flow: dict[str, Any]) -> None:
    names = [str(s.get("run", "")) for s in steps(flow, "post")]
    posted = next(i for i, run in enumerate(names) if "post-check" in run)
    dropped = next(i for i, run in enumerate(names) if "drop-record" in run)
    assert dropped > posted
    drop = steps(flow, "post")[dropped]
    assert drop["env"]["GH_TOKEN"] == "${{ github.token }}"
    condition = " ".join(str(drop["if"]).split())
    assert condition.startswith("always() && ")  # also when posting failed...
    # ...and when it never ran: only a record the screen passed clean is kept, so a
    # re-run of this job can still post it. A record nobody screened is deleted.
    assert (
        "(steps.post.outcome == 'success' || steps.post.outputs.screened != 'clean')" in condition
    )
    assert '--output "$GITHUB_OUTPUT"' in steps(flow, "post")[posted]["run"]
    post = steps(flow, "post")[posted]
    assert '--app-slug "$REVIEW_APP_SLUG"' in post["run"]


def test_the_model_job_runs_only_on_this_attempts_gate(flow: dict[str, Any]) -> None:
    # "Re-run failed jobs" reuses the gate's outputs; the model must not run on them.
    gate, model = jobs(flow)["gate"], jobs(flow)["model"]
    assert gate["outputs"]["attempt"] == "${{ steps.gate.outputs.attempt }}"
    condition = " ".join(str(model["if"]).split())
    assert "needs.gate.outputs.attempt == github.run_attempt" in condition
    assert model["outputs"]["attempt"] == "${{ steps.attempt.outputs.attempt }}"
    assert (
        'echo "attempt=$GITHUB_RUN_ATTEMPT" >> "$GITHUB_OUTPUT"' in steps(flow, "model")[0]["run"]
    )
    gate = next(s for s in steps(flow, "gate") if "crew-v2 gate" in str(s.get("run", "")))
    assert '--run-attempt "$GITHUB_RUN_ATTEMPT"' in gate["run"]


def test_the_app_token_is_checks_write_only(flow: dict[str, Any]) -> None:
    token = next(
        s for s in steps(flow, "post") if "create-github-app-token" in str(s.get("uses", ""))
    )
    perms = {k: v for k, v in token["with"].items() if k.startswith("permission-")}
    assert perms == {"permission-checks": "write"}
    assert "owner" not in token["with"] and "repositories" not in token["with"]


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_every_action_is_pinned_by_full_sha(path: Path) -> None:
    for job in jobs(load(path)).values():
        for step in cast(list[dict[str, Any]], job.get("steps", [])):
            if "uses" in step:
                assert PIN_RE.match(step["uses"]), step["uses"]
