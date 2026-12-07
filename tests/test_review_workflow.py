"""The review workflows keep their security properties (0006, 0007, 0018, 0019, 0020).

review.yml reviews this repository's own pull requests. reviewer.yml is the same three
jobs as a reusable workflow that a consumer calls, and docs/caller/review.yml is the
reference caller a consumer copies.
"""

import re
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from crew_v2.github.check import MAX_DAILY, MAX_ROUNDS
from crew_v2.github.gate import MODEL_STEP
from crew_v2.github.issue import DEFAULT_PATTERN
from crew_v2.github.redact import PRIVATE, STRICT
from crew_v2.reviewer.review import DEFAULT_MODEL, LIVE_BUDGET_USD

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
REVIEW = WORKFLOWS / "review.yml"
REVIEWER = WORKFLOWS / "reviewer.yml"
CALLER = ROOT / "docs" / "caller" / "review.yml"
PIN_RE = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
CALLED = "github.event_name == 'pull_request_target'"  # the callee cannot rely on a trigger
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
PIN = "${{ job.workflow_sha }}"  # the SHA the caller pinned reviewer.yml at (0020)
SECRETS = ("ANTHROPIC_API_KEY", "REVIEW_APP_CLIENT_ID", "REVIEW_APP_PRIVATE_KEY")


def load(path: Path) -> dict[str, Any]:
    data = cast(dict[Any, Any], yaml.safe_load(path.read_text(encoding="utf-8")))
    if True in data:  # YAML 1.1 reads the key "on" as a boolean
        data["on"] = data.pop(True)
    return cast(dict[str, Any], data)


@pytest.fixture(scope="module", params=[REVIEW, REVIEWER], ids=lambda p: p.name)
def flow(request: pytest.FixtureRequest) -> dict[str, Any]:
    return load(cast(Path, request.param))


@pytest.fixture(scope="module")
def own() -> dict[str, Any]:
    return load(REVIEW)


@pytest.fixture(scope="module")
def called() -> dict[str, Any]:
    return load(REVIEWER)


@pytest.fixture(scope="module")
def caller() -> dict[str, Any]:
    return load(CALLER)


def is_called(flow: dict[str, Any]) -> bool:
    return "workflow_call" in flow["on"]


def flat(value: Any) -> str:
    return " ".join(str(value).split())


def jobs(flow: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return cast(dict[str, dict[str, Any]], flow["jobs"])


def dump(value: Any) -> str:
    return str(yaml.safe_dump(value))  # pyright: ignore[reportUnknownMemberType]


def steps(flow: dict[str, Any], job: str) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], jobs(flow)[job]["steps"])


def step_running(flow: dict[str, Any], job: str, command: str) -> dict[str, Any]:
    return next(s for s in steps(flow, job) if command in str(s.get("run", "")))


def uses(flow: dict[str, Any], job: str, action: str) -> list[dict[str, Any]]:
    return [s for s in steps(flow, job) if str(s.get("uses", "")).startswith(f"{action}@")]


def commands(flow: dict[str, Any], job: str) -> list[str]:
    """The crew-v2 commands a job runs, in order."""
    return [
        m.group(1)
        for s in steps(flow, job)
        for m in re.finditer(r"crew-v2 ([a-z-]+) --", str(s.get("run", "")))
    ]


def flags(run: str, command: str) -> set[str]:
    text = flat(run)
    start = text.index(f"crew-v2 {command} ")
    return set(re.findall(r"(--[a-z-]+) ", text[start:].split("||")[0]))


# Both workflows


def test_no_permissions_by_default_and_one_run_per_pull_request(flow: dict[str, Any]) -> None:
    assert flow["permissions"] == {}
    concurrency = flow["concurrency"]
    assert concurrency["cancel-in-progress"] is False
    group = flat(concurrency["group"])
    prefix, called_guard = (
        ("reviewer", f"{CALLED.replace('==', '!=')} || ") if is_called(flow) else ("review", "")
    )
    # A skipped event gets a group of its own, so it cannot cancel a pending review.
    assert group == (
        f"{prefix}-${{{{ github.event.pull_request.number }}}}-${{{{ "
        f"({called_guard}github.event.pull_request.head.repo.full_name != github.repository "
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
    if is_called(flow) and job == "gate":
        permissions = {**permissions, "issues": "read"}  # the issue the branch names
    assert spec["permissions"] == permissions
    assert spec.get("environment") == environment
    assert isinstance(spec["timeout-minutes"], int) and spec["timeout-minutes"] <= 20


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_every_job_is_guarded(flow: dict[str, Any], job: str) -> None:
    condition = flat(jobs(flow)[job]["if"])
    for guard in GUARDS:
        assert guard in condition
    if is_called(flow):
        assert CALLED in condition


def test_job_order_and_conditions(flow: dict[str, Any]) -> None:
    model, post = jobs(flow)["model"], jobs(flow)["post"]
    assert model["needs"] == "gate"
    assert str(model["if"]).startswith("needs.gate.outputs.decision == 'review'")
    assert post["needs"] == ["gate", "model"]
    condition = flat(post["if"])
    assert condition.startswith("always() && needs.gate.result == 'success'")
    both = "needs.gate.outputs.decision == 'review' || needs.gate.outputs.decision == 'capped'"
    assert both in condition


def test_secrets_only_where_they_belong(flow: dict[str, Any]) -> None:
    def secrets(job: str) -> set[str]:
        text = dump(jobs(flow)[job])
        return set(re.findall(r"secrets\.(\w+)", text))

    assert secrets("gate") == set()
    assert secrets("model") == {"ANTHROPIC_API_KEY"}
    assert secrets("post") == {"REVIEW_APP_CLIENT_ID", "REVIEW_APP_PRIVATE_KEY"}
    # The key reaches only the review step.
    holders = [s.get("id") for s in steps(flow, "model") if "ANTHROPIC_API_KEY" in dump(s)]
    assert holders == ["review"]
    # The private key reaches only the token action, never a run step's environment.
    for step in steps(flow, "post"):
        if "run" in step:
            assert "REVIEW_APP_PRIVATE_KEY" not in dump(step)


def test_no_cache_anywhere(flow: dict[str, Any]) -> None:
    for job in jobs(flow):
        for step in steps(flow, job):
            action = str(step.get("uses", ""))
            assert not action.startswith("actions/cache")
            if action.startswith("astral-sh/setup-uv@"):
                assert step["with"]["enable-cache"] is False


def test_no_expression_inside_a_run_script(flow: dict[str, Any]) -> None:
    for job in jobs(flow):
        for step in steps(flow, job):
            if "run" in step:
                assert "${{" not in step["run"], step.get("name")


def test_the_model_step_keeps_a_verdict_and_the_record(flow: dict[str, Any]) -> None:
    review = step_running(flow, "model", "crew-v2 review")
    # Exit 1 counts as a verdict only when a record was written.
    assert (
        review["run"].rstrip().endswith('|| { [ $? -eq 1 ] && [ -s "$RUNNER_TEMP/record.json" ]; }')
    )
    first = steps(flow, "model")[0]
    assert first["run"].startswith(': > "$RUNNER_TEMP/record.json" && ')
    assert '--base "$GITHUB_SHA"' in review["run"]
    upload = next(s for s in uses(flow, "model", "actions/upload-artifact"))
    assert upload["if"] == "always()"
    assert upload["with"]["retention-days"] == 1  # the post job deletes it sooner
    # One artifact per model attempt: a post-only re-run finds its own attempt's record,
    # never an earlier attempt's.
    assert upload["with"]["name"] == "review-record-${{ github.run_attempt }}"
    assert upload["with"]["overwrite"] is True
    download = next(s for s in uses(flow, "post", "actions/download-artifact"))
    assert download["with"]["name"] == "review-record-${{ needs.model.outputs.attempt }}"


def test_the_post_step_knows_whether_the_model_ran(flow: dict[str, Any]) -> None:
    post = step_running(flow, "post", "post-check")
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
    assert flat(marker["if"]) == "always() && steps.called.outputs.called != 'false'"
    assert names.index("Read whether the model was called") < names.index(MODEL_STEP)
    # A review step that never ran (setup failed) called no model: no daily run.
    called = steps(flow, "model")[names.index("Read whether the model was called")]
    assert called["env"]["REVIEW_STEP"] == "${{ steps.review.outcome }}"
    assert called["run"].startswith('if [ "$REVIEW_STEP" = skipped ]; then echo "called=false"')
    # Otherwise the record is read by post-check's own rule, so both caps agree.
    assert "crew-v2 record-called" in called["run"] and "jq" not in called["run"]
    assert '--sha "$HEAD_SHA"' in called["run"]
    assert called["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    review = step_running(flow, "model", "crew-v2 review")
    assert review["id"] == "review"
    assert jobs(flow)["model"]["outputs"]["review"] == "${{ steps.review.outcome }}"


def test_the_post_job_deletes_the_raw_record_after_posting(flow: dict[str, Any]) -> None:
    runs = [str(s.get("run", "")) for s in steps(flow, "post")]
    posted = next(i for i, run in enumerate(runs) if "post-check" in run)
    dropped = next(i for i, run in enumerate(runs) if "drop-record" in run)
    assert dropped > posted
    drop = steps(flow, "post")[dropped]
    assert drop["env"]["GH_TOKEN"] == "${{ github.token }}"
    condition = flat(drop["if"])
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
    condition = flat(model["if"])
    assert "needs.gate.outputs.attempt == github.run_attempt" in condition
    assert model["outputs"]["attempt"] == "${{ steps.attempt.outputs.attempt }}"
    assert (
        'echo "attempt=$GITHUB_RUN_ATTEMPT" >> "$GITHUB_OUTPUT"' in steps(flow, "model")[0]["run"]
    )
    assert (
        '--run-attempt "$GITHUB_RUN_ATTEMPT"' in step_running(flow, "gate", "crew-v2 gate")["run"]
    )


def test_the_app_token_is_checks_write_only(flow: dict[str, Any]) -> None:
    token = next(s for s in uses(flow, "post", "actions/create-github-app-token"))
    perms = {k: v for k, v in token["with"].items() if k.startswith("permission-")}
    assert perms == {"permission-checks": "write"}
    assert "owner" not in token["with"] and "repositories" not in token["with"]


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_every_action_is_pinned_by_full_sha(path: Path) -> None:
    for job in jobs(load(path)).values():
        for step in cast(list[dict[str, Any]], job.get("steps", [])):
            if "uses" in step:
                assert PIN_RE.match(step["uses"]), step["uses"]


# review.yml: this repository's own pull requests


def test_review_is_triggered_by_pull_request_target_only(own: dict[str, Any]) -> None:
    assert own["on"] == {
        "pull_request_target": {"types": ["opened", "ready_for_review", "labeled"]}
    }


def test_review_checks_out_main_without_credentials(own: dict[str, Any]) -> None:
    for job in ("gate", "model", "post"):
        checkout = uses(own, job, "actions/checkout")
        assert len(checkout) == 1
        assert checkout[0]["with"]["persist-credentials"] is False
        assert "ref" not in checkout[0]["with"]  # the default branch, never the head
    assert uses(own, "model", "actions/checkout")[0]["with"]["fetch-depth"] == 0


# reviewer.yml: the reusable workflow a consumer calls


def test_reviewer_is_only_called(called: dict[str, Any]) -> None:
    assert list(called["on"]) == ["workflow_call"]
    call = called["on"]["workflow_call"]
    assert set(call) == {"inputs", "secrets"}
    # Optional, as the spike ran them: a caller that passes none gets empty values (0020).
    assert call["secrets"] == {name: {"required": False} for name in SECRETS}


def test_reviewer_inputs_default_to_the_code(called: dict[str, Any]) -> None:
    inputs = cast(dict[str, dict[str, Any]], called["on"]["workflow_call"]["inputs"])
    defaults = {name: spec.get("default") for name, spec in inputs.items()}
    assert defaults == {
        "app_slug": None,
        "model": DEFAULT_MODEL,
        "max_budget_usd": LIVE_BUDGET_USD,
        "max_rounds": MAX_ROUNDS,
        "max_daily": MAX_DAILY,
        "issue_pattern": DEFAULT_PATTERN,
        "screen": STRICT,
    }
    assert inputs["app_slug"]["required"] is True
    for name in ("max_budget_usd", "max_rounds", "max_daily"):
        assert inputs[name]["type"] == "number"
    assert PRIVATE in inputs["screen"]["description"]
    # Inputs reach scripts only through env, each under one name.
    env = cast(dict[str, str], called["env"])
    assert sorted(env.values()) == sorted(f"${{{{ inputs.{name} }}}}" for name in inputs)


def crew_checkout(step: dict[str, Any]) -> bool:
    return str(step.get("with", {}).get("path")) == "crew-v2"


@pytest.mark.parametrize("job", ["gate", "post"])
def test_gate_and_post_never_check_out_the_caller(called: dict[str, Any], job: str) -> None:
    # Only this repository's code at the pin: none of the caller's main runs beside
    # the gate's token or the app's key.
    checkouts = uses(called, job, "actions/checkout")
    assert len(checkouts) == 1
    assert checkouts[0]["with"] == {
        "repository": "${{ job.workflow_repository }}",
        "ref": PIN,
        "path": "crew-v2",
        "persist-credentials": False,
    }


def test_the_model_job_checks_out_the_caller_only_as_data(called: dict[str, Any]) -> None:
    checkouts = uses(called, "model", "actions/checkout")
    target = [s for s in checkouts if not crew_checkout(s)]
    assert target == [
        {
            "uses": target[0]["uses"],
            "with": {"path": "target", "fetch-depth": 0, "persist-credentials": False},
        }
    ]
    crew = [s for s in checkouts if crew_checkout(s)]
    assert len(crew) == 1 and crew[0]["with"]["ref"] == PIN
    review = step_running(called, "model", "crew-v2 review")
    assert '--repo "$GITHUB_WORKSPACE/target"' in review["run"]


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_the_pin_is_checked_before_uv_runs(called: dict[str, Any], job: str) -> None:
    # An empty job.workflow_sha would check out crew-v2's default branch instead.
    found = steps(called, job)
    at = next(i for i, s in enumerate(found) if crew_checkout(s))
    check = found[at + 1]
    assert check["env"] == {"PIN": PIN}
    assert check["run"] == (
        '[[ "$PIN" =~ ^[0-9a-f]{40}$ ]] && [ "$(git -C crew-v2 rev-parse HEAD)" = "$PIN" ]'
    )
    first_uv = next(i for i, s in enumerate(found) if "uv " in str(s.get("run", "")))
    assert first_uv > at + 1


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_uv_runs_only_from_crew_v2(called: dict[str, Any], job: str) -> None:
    # Never from the caller's checkout, whose uv.toml or pyproject.toml uv would read.
    for step in steps(called, job):
        run = flat(step.get("run", ""))
        for command in re.findall(r"\buv (?:run|sync)\b[^|;&]*", run):
            assert step.get("working-directory") == "crew-v2" or "--directory crew-v2" in command, (
                step.get("name")
            )


@pytest.mark.parametrize(
    ("job", "name"),
    [
        ("model", "Read whether the model was called"),
        ("post", "Delete the raw record and the issue (the check holds what may be shown)"),
    ],
)
def test_steps_that_run_after_a_failed_setup_need_no_checkout(
    called: dict[str, Any], job: str, name: str
) -> None:
    # They run always(): a failed checkout leaves no crew-v2/ to start in.
    step = next(s for s in steps(called, job) if s.get("name") == name)
    assert "working-directory" not in step


def test_the_record_is_deleted_even_without_crew_v2(called: dict[str, Any]) -> None:
    step = step_running(called, "post", "drop-record")
    assert step["shell"] == "bash"  # -eo pipefail: a failed listing is not a silent success
    drop = flat(step["run"])
    _, fallback = drop.split(" || ", 1)
    assert fallback.startswith(
        'gh api --paginate "repos/$REPO/actions/runs/$GITHUB_RUN_ID/artifacts"'
    )
    assert 'startswith("review-record-")' in fallback and 'startswith("review-issue-")' in fallback
    assert fallback.endswith('| xargs -r -I{} gh api -X DELETE "repos/$REPO/actions/artifacts/{}"')


def test_the_head_fetch_leaves_no_credential(called: dict[str, Any]) -> None:
    fetch = next(s for s in steps(called, "model") if "git -C target fetch" in str(s.get("run")))
    run = fetch["run"]
    assert "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.extraheader" in run  # never in a file
    assert 'echo "::add-mask::$auth"' in run
    assert "grep -qiE 'extraheader|authorization|x-access-token' target/.git/config" in run
    assert fetch["env"]["GH_TOKEN"] == "${{ github.token }}"
    names = [s.get("name") for s in steps(called, "model")]
    assert names.index(fetch["name"]) < names.index(
        "Review (exit 1 with a record is a verdict other than pass; the check carries it)"
    )


def test_gate_and_post_apply_the_same_caps(called: dict[str, Any]) -> None:
    gate = step_running(called, "gate", "crew-v2 gate")["run"]
    post = step_running(called, "post", "post-check")["run"]
    for run in (gate, post):
        assert '--max-rounds "$REVIEW_MAX_ROUNDS"' in run
        assert '--max-daily "$REVIEW_MAX_DAILY"' in run
    assert '--screen "$REVIEW_SCREEN"' in post


def test_the_gate_counts_the_callers_workflow_file(called: dict[str, Any]) -> None:
    # GitHub lists the run under the caller's file (0020); GITHUB_WORKFLOW_REF names it.
    run = flat(step_running(called, "gate", "crew-v2 gate")["run"])
    assert run.startswith('caller="${GITHUB_WORKFLOW_REF%@*}" && uv run')
    assert '--workflow-file "${caller##*/}"' in run


def test_post_screens_with_this_repositorys_rules(called: dict[str, Any]) -> None:
    post = step_running(called, "post", "post-check")
    assert post["env"]["PYTHONPATH"] == "${{ github.workspace }}/crew-v2/scripts"


def test_the_issue_goes_from_the_gate_to_the_model(called: dict[str, Any]) -> None:
    gate = steps(called, "gate")
    at = next(i for i, s in enumerate(gate) if s.get("id") == "gate")
    fetch, upload = gate[at + 1], gate[at + 2]
    # Only for a review, and a failure never costs the review.
    for step in (fetch, upload):
        assert step["if"] == "steps.gate.outputs.decision == 'review'"
        assert step["continue-on-error"] is True
    assert "crew-v2 fetch-issue" in fetch["run"]
    assert fetch["env"]["BRANCH"] == "${{ github.event.pull_request.head.ref }}"
    assert fetch["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert '--pattern "$REVIEW_ISSUE_PATTERN"' in fetch["run"]
    assert '--output "$RUNNER_TEMP/issue.md"' in fetch["run"]
    assert str(upload["uses"]).startswith("actions/upload-artifact@")
    assert upload["with"]["name"] == "review-issue-${{ github.run_attempt }}"
    assert upload["with"]["retention-days"] == 1
    # Without the gate's issue the model job reads the pull request's text, as in review.yml.
    model = steps(called, "model")
    download = next(i for i, s in enumerate(model) if "download-artifact" in str(s.get("uses")))
    assert model[download]["with"]["name"] == "review-issue-${{ needs.gate.outputs.attempt }}"
    assert model[download]["continue-on-error"] is True
    fallback = model[download + 1]
    assert flat(fallback["run"]) == (
        'mkdir -p "$RUNNER_TEMP/issue" && if [ ! -s "$RUNNER_TEMP/issue/issue.md" ]; '
        'then printf \'%s\\n\\n%s\\n\' "$PR_TITLE" "$PR_BODY" > "$RUNNER_TEMP/issue/issue.md"; fi'
    )
    assert fallback["env"] == {
        "PR_TITLE": "${{ github.event.pull_request.title }}",
        "PR_BODY": "${{ github.event.pull_request.body }}",
    }
    review = step_running(called, "model", "crew-v2 review")
    assert '--issue-file "$RUNNER_TEMP/issue/issue.md"' in review["run"]


def test_a_bad_screen_stops_the_gate_before_any_model_run(called: dict[str, Any]) -> None:
    gate = steps(called, "gate")
    names = [s.get("name") for s in gate]
    check = gate[names.index("The caller's choices are ones the commands take")]
    assert names.index(check["name"]) < names.index("Caps and skip")
    assert flat(check["run"]).startswith(f'case "$REVIEW_SCREEN" in {STRICT}|{PRIVATE}) ;; *) echo')
    assert flat(check["run"]).endswith("exit 1 ;; esac")


def test_the_review_takes_the_callers_choices(called: dict[str, Any]) -> None:
    review = step_running(called, "model", "crew-v2 review")
    assert '--diff-base "$BASE_SHA"' in review["run"]
    assert review["env"]["BASE_SHA"] == "${{ github.event.pull_request.base.sha }}"
    assert '--model "$REVIEW_MODEL"' in review["run"]
    assert '--max-budget-usd "$REVIEW_BUDGET_USD"' in review["run"]


# Parity: reviewer.yml is review.yml plus an allowed list of differences

# review.yml's steps that reviewer.yml names otherwise, or replaces (with the issue).
RENAMED = {
    "Delete the raw record (a public artifact; the check holds what may be shown)": (
        "Delete the raw record and the issue (the check holds what may be shown)"
    ),
}
REPLACED = {"The pull request's text stands in for the linked issue"}
EXTRA_FLAGS = {
    "gate": {"--max-rounds", "--max-daily", "--workflow-file"},
    "fetch-issue": {"--repo", "--branch", "--pattern", "--output"},
    "review": {"--diff-base", "--max-budget-usd"},
    "record-called": set[str](),
    "post-check": {"--max-rounds", "--max-daily", "--screen"},
    "drop-record": set[str](),
}


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_parity_of_the_jobs(own: dict[str, Any], called: dict[str, Any], job: str) -> None:
    mine, theirs = jobs(own)[job], jobs(called)[job]
    for key in ("name", "needs", "runs-on", "timeout-minutes", "environment", "outputs"):
        assert mine.get(key) == theirs.get(key), key
    # The same condition, with the event checked as well.
    assert flat(theirs["if"]).replace(f"{CALLED} && ", "", 1) == flat(mine["if"])
    # The same actions at the same pins; reviewer.yml adds only the issue's hand-over,
    # with the pins review.yml uses elsewhere.
    pins = {str(s["uses"]) for s in steps(own, job) if "uses" in s}
    added = {str(s["uses"]) for s in steps(called, job) if "uses" in s} - pins
    everywhere = {str(s["uses"]) for j in jobs(own) for s in steps(own, j) if "uses" in s}
    assert added <= everywhere
    assert {pin.split("@")[0] for pin in added} <= {
        "actions/upload-artifact",
        "actions/download-artifact",
    }


@pytest.mark.parametrize("job", ["gate", "model", "post"])
def test_parity_of_the_steps(own: dict[str, Any], called: dict[str, Any], job: str) -> None:
    # Every named step of review.yml is in reviewer.yml, in order, with the same
    # condition, id and error handling.
    theirs = {str(s["name"]): s for s in steps(called, job) if "name" in s}
    order = [str(s["name"]) for s in steps(called, job) if "name" in s]
    mine = [s for s in steps(own, job) if "name" in s and s["name"] not in REPLACED]
    named = [RENAMED.get(str(s["name"]), str(s["name"])) for s in mine]
    assert [order.index(name) for name in named] == sorted(order.index(name) for name in named)
    for step, name in zip(mine, named, strict=True):
        other = theirs[name]
        for key in ("if", "id", "continue-on-error"):
            assert flat(step.get(key)) == flat(other.get(key)), (step["name"], key)
    # The same commands, each with at least review.yml's flags.
    assert [c for c in commands(called, job) if c != "fetch-issue"] == commands(own, job)
    for command in commands(called, job):
        run = str(step_running(called, job, f"crew-v2 {command} ")["run"])
        extra = flags(run, command)
        if command in commands(own, job):
            base = flags(str(step_running(own, job, f"crew-v2 {command} ")["run"]), command)
            assert base <= extra, command
            extra -= base
        assert extra <= EXTRA_FLAGS[command], command


def test_parity_of_the_record_deletion(own: dict[str, Any], called: dict[str, Any]) -> None:
    mine = step_running(own, "post", "drop-record")
    theirs = step_running(called, "post", "drop-record")
    assert flat(mine["if"]) == flat(theirs["if"])
    assert mine["env"] == theirs["env"]


# docs/caller/review.yml: the reference caller


def test_the_caller_is_pull_request_target_with_no_default_permissions(
    caller: dict[str, Any], own: dict[str, Any]
) -> None:
    assert caller["on"] == own["on"]
    assert caller["permissions"] == {}
    # The group lives in reviewer.yml; a second one here would only add waiting.
    assert "concurrency" not in caller
    assert list(jobs(caller)) == ["review"]
    assert "concurrency" not in jobs(caller)["review"]


def test_the_caller_pins_reviewer_by_full_sha(caller: dict[str, Any]) -> None:
    uses_ = str(jobs(caller)["review"]["uses"])
    assert re.fullmatch(r"dede000/crew-v2/\.github/workflows/reviewer\.yml@[0-9a-f]{40}", uses_)


def test_the_caller_passes_the_three_secrets_by_name(caller: dict[str, Any]) -> None:
    # Never "inherit", and each by its own name: a called job reads an environment's
    # secret only when the caller passes it (0020).
    passed = jobs(caller)["review"]["secrets"]
    assert passed == {name: f"${{{{ secrets.{name} }}}}" for name in SECRETS}


def test_the_caller_passes_only_declared_inputs(
    caller: dict[str, Any], called: dict[str, Any]
) -> None:
    passed = cast(dict[str, Any], jobs(caller)["review"]["with"])
    declared = called["on"]["workflow_call"]["inputs"]
    assert set(passed) <= set(declared)
    assert {name for name, spec in declared.items() if spec.get("required")} <= set(passed)
    assert passed["max_daily"] == 30 and passed["max_budget_usd"] == 0.75  # 0020
    assert passed["screen"] in (STRICT, PRIVATE)


def test_the_caller_grants_what_the_called_jobs_need(
    caller: dict[str, Any], called: dict[str, Any]
) -> None:
    # A called job cannot exceed its caller's permissions.
    rank = {"none": 0, "read": 1, "write": 2}
    granted = cast(dict[str, str], jobs(caller)["review"]["permissions"])
    needed: dict[str, str] = {}
    for spec in jobs(called).values():
        for scope, level in cast(dict[str, str], spec["permissions"]).items():
            if rank[level] > rank[needed.get(scope, "none")]:
                needed[scope] = level
    assert granted == needed


def test_the_caller_has_the_kill_switch_and_the_guards(caller: dict[str, Any]) -> None:
    condition = flat(jobs(caller)["review"]["if"])
    # An unset variable means on: the consumer creates it "off" (0020).
    assert condition.startswith("vars.CREW_V2_REVIEW != 'off' && ")
    for guard in GUARDS:
        assert guard in condition
