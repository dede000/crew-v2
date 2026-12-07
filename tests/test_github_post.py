import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from crew_v2 import cli
from crew_v2.github.api import GitHubError
from crew_v2.github.gate import Facts
from crew_v2.reviewer.issue import StaticIssueSource
from crew_v2.reviewer.record import Outcome, RunRecord
from crew_v2.reviewer.review import ReviewRequest, review

SHA = "d" * 40
REPO = "owner/name"


class Poster:
    def __init__(self, fail: bool = False) -> None:
        self.posts: list[tuple[str, dict[str, Any]]] = []
        self.fail = fail

    def __call__(self, path: str, body: dict[str, Any]) -> None:
        if self.fail:
            raise GitHubError("POST /x: HTTP 403 forbidden")
        self.posts.append((path, body))


@pytest.fixture(autouse=True)
def no_head_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    def none(args: Any, token: str) -> bool:
        return False

    monkeypatch.setattr(cli, "_head_has_verdict", none)


@pytest.fixture(autouse=True)
def token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GH_TOKEN", "ghs_not-a-real-token-value")
    monkeypatch.setenv("REVIEW_APP_CLIENT_ID", "Iv-not-a-client-id")


def post(tmp_path: Path, *extra: str, poster: Poster | None = None) -> tuple[int, Poster]:
    poster = poster or Poster()
    argv = ["post-check", "--record", str(tmp_path / "record.json"), "--repo", REPO, "--sha", SHA]
    argv += ["--run-id", "42"]
    if "--model-job" not in extra:
        argv += ["--model-job", "success", "--model-attempt", "1"]
    return cli.main([*argv, *extra], poster=poster), poster


def test_capped_posts_cannot_run(tmp_path: Path) -> None:
    code, poster = post(tmp_path, "--decision", "capped", "--reason", "daily_cap")
    assert code == 0
    path, body = poster.posts[0]
    assert path == f"/repos/{REPO}/check-runs"
    assert body["conclusion"] == "failure"
    assert body["external_id"] == "crew-v2:cannot_run:nomodel:42:1"
    assert "daily cap" in body["output"]["summary"]
    assert "tomorrow" in body["output"]["summary"]
    assert "goes to the owner" not in body["output"]["summary"]  # the label works again


def test_no_record_posts_crashed(tmp_path: Path) -> None:
    _, poster = post(tmp_path, "--decision", "review")
    body = poster.posts[0][1]
    assert body["external_id"] == "crew-v2:crashed:model:42:1"
    assert body["output"]["title"] == "crashed: no_record"


@pytest.mark.parametrize("job", ["success", "failure", "cancelled"])
def test_a_lost_record_still_counts_as_a_round(tmp_path: Path, job: str) -> None:
    _, poster = post(tmp_path, "--decision", "review", "--model-job", job, "--model-attempt", "2")
    assert poster.posts[0][1]["external_id"] == "crew-v2:crashed:model:42:2"


def test_a_skipped_model_job_after_a_review_decision_is_a_stale_gate(tmp_path: Path) -> None:
    (tmp_path / "record.json").write_text(RunRecord(outcome=Outcome.PASS, head=SHA).to_json())
    _, poster = post(
        tmp_path, "--decision", "review", "--model-job", "skipped", "--model-attempt", ""
    )
    body = poster.posts[0][1]
    assert body["output"]["title"] == "cannot run: stale_gate"
    assert body["external_id"] == "crew-v2:cannot_run:nomodel:42:0"
    assert "re-run all jobs" in body["output"]["summary"]


def test_an_early_stop_keeps_its_reason(tmp_path: Path) -> None:
    request = ReviewRequest(
        repo=tmp_path, base="main", head=SHA, api_key="", issue=StaticIssueSource(None)
    )
    record = asyncio.run(review(request, environ={}))
    assert record.head == SHA
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(
        tmp_path, "--decision", "review", "--model-job", "success", "--model-attempt", "1"
    )
    body = poster.posts[0][1]
    assert body["output"]["title"] == "cannot run: no_api_key"
    assert body["external_id"] == "crew-v2:cannot_run:nomodel:42:1"


def test_a_record_for_another_commit_posts_crashed(tmp_path: Path) -> None:
    other = RunRecord(outcome=Outcome.PASS, head="e" * 40)
    (tmp_path / "record.json").write_text(other.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    assert poster.posts[0][1]["output"]["title"] == "crashed: invalid_record"
    assert poster.posts[0][1]["conclusion"] == "failure"


def test_a_good_record_is_posted(tmp_path: Path) -> None:
    finding = {
        "path": "a.py",
        "line": 1,
        "severity": "must_fix",
        "title": "t",
        "body": "b",
        "rule": None,
    }
    record = RunRecord(
        outcome=Outcome.FAIL,
        reason="must-fix findings",
        head=SHA,
        summary="s",
        done_when="yes",
        done_when_reason="r",
        findings=[finding],
        model_called=True,
    )
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    body = poster.posts[0][1]
    assert body["external_id"] == "crew-v2:fail:model:42:1"
    assert body["output"]["annotations"][0]["path"] == "a.py"
    assert json.loads(body["output"]["text"].split("\n", 1)[1].rsplit("\n", 1)[0])["head"] == SHA


def test_a_leak_is_withheld(tmp_path: Path) -> None:
    record = RunRecord(outcome=Outcome.CRASHED, head=SHA, error="ghs_not-a-real-token-value")
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    body = poster.posts[0][1]
    assert "output withheld" in body["output"]["title"]
    assert "ghs_not" not in json.dumps(body)


@pytest.mark.parametrize(
    ("summary", "screened"), [("fine", "clean"), ("see /home/runner/x", "withheld")]
)
def test_post_check_says_whether_the_record_was_clean(
    tmp_path: Path, summary: str, screened: str
) -> None:
    record = RunRecord(outcome=Outcome.CRASHED, reason="OSError", head=SHA, error=summary)
    (tmp_path / "record.json").write_text(record.to_json())
    output = tmp_path / "out"
    post(tmp_path, "--decision", "review", "--output", str(output))
    assert output.read_text() == f"screened={screened}\n"


def test_a_failed_post_exits_non_zero(tmp_path: Path) -> None:
    code, _ = post(
        tmp_path, "--decision", "capped", "--reason", "round_cap", poster=Poster(fail=True)
    )
    assert code == 1


@pytest.mark.parametrize(
    "argv",
    [
        ["--repo", "not a repo", "--sha", SHA],
        ["--repo", REPO, "--sha", "HEAD"],
        ["--repo", REPO, "--sha", SHA, "--decision", "skip"],
    ],
)
def test_arguments_are_checked(tmp_path: Path, argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["post-check", "--record", "r.json", "--decision", "review", *argv])


def test_review_strips_its_api_key_from_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = "sk-" + "ant-test-0123456789abcdef"  # built from parts: the source stays clean
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)

    async def fake_review(request: Any) -> RunRecord:
        assert request.api_key == key
        return RunRecord(outcome=Outcome.CANNOT_RUN, error=f"bad key {key}")

    monkeypatch.setattr(cli, "review", fake_review)
    out = tmp_path / "run.json"
    code = cli.main(["review", "--base", "main", "--head", "HEAD", "--record", str(out)])
    assert code == 1
    text = out.read_text()
    assert key not in text and "[redacted]" in text


def test_gate_writes_its_decision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_gather(*args: Any, **kwargs: Any) -> Facts:
        return Facts([], 3, 0, False)

    monkeypatch.setattr(cli, "gather", fake_gather)
    output = tmp_path / "out"
    argv = ["gate", "--repo", REPO, "--pr", "5", "--sha", SHA, "--app-slug", "crew-v2-reviewer"]
    argv += ["--run-id", "9", "--run-attempt", "1"]
    assert cli.main([*argv, "--output", str(output)]) == 0
    assert output.read_text() == "decision=capped\nreason=round_cap\nattempt=1\n"


def test_a_gate_that_cannot_read_github_still_posts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(*args: Any) -> Facts:
        raise GitHubError("GET /repos/o/r/pulls/5/commits: HTTP 502")

    monkeypatch.setattr(cli, "gather", failing)
    output = tmp_path / "out"
    argv = ["gate", "--repo", REPO, "--pr", "5", "--sha", SHA, "--app-slug", "crew-v2-reviewer"]
    argv += ["--run-id", "9", "--run-attempt", "2", "--output", str(output)]
    assert cli.main(argv) == 0
    assert output.read_text() == "decision=capped\nreason=gate_error\nattempt=2\n"
    _, poster = post(tmp_path, "--decision", "capped", "--reason", "gate_error")
    summary = poster.posts[0][1]["output"]["summary"]
    assert "add the re-review label again" in summary and "goes to the owner" not in summary


def test_a_gate_without_a_token_still_posts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GH_TOKEN")
    output = tmp_path / "out"
    argv = ["gate", "--repo", REPO, "--pr", "5", "--sha", SHA, "--app-slug", "crew-v2-reviewer"]
    argv += ["--run-id", "9", "--run-attempt", "1", "--output", str(output)]
    assert cli.main(argv) == 0
    assert "reason=gate_error" in output.read_text()


def test_a_short_key_does_not_break_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "e")

    async def fake_review(request: Any) -> RunRecord:
        return RunRecord(outcome=Outcome.CANNOT_RUN, reason="api_error", head=SHA)

    monkeypatch.setattr(cli, "review", fake_review)
    out = tmp_path / "run.json"
    cli.main(["review", "--base", "main", "--head", "HEAD", "--record", str(out)])
    assert json.loads(out.read_text())["record_version"] == 2


def test_an_empty_record_is_no_record(tmp_path: Path) -> None:
    (tmp_path / "record.json").write_text("")
    _, poster = post(
        tmp_path, "--decision", "review", "--model-job", "failure", "--model-attempt", "1"
    )
    body = poster.posts[0][1]
    assert body["output"]["title"] == "crashed: no_record"
    assert body["external_id"] == "crew-v2:crashed:model:42:1"


@pytest.mark.parametrize(("step", "called"), [("skipped", False), ("failure", True), ("", True)])
def test_a_setup_failure_before_the_review_step_uses_no_round(
    tmp_path: Path, step: str, called: bool
) -> None:
    (tmp_path / "record.json").write_text("")
    _, poster = post(
        tmp_path,
        "--decision",
        "review",
        "--model-job",
        "failure",
        "--model-attempt",
        "1",
        "--review-step",
        step,
    )
    body = poster.posts[0][1]
    assert body["output"]["title"] == "crashed: no_record"
    model = "model" if called else "nomodel"
    assert body["external_id"] == f"crew-v2:crashed:{model}:42:1"


@pytest.mark.parametrize("job", ["failure", "cancelled"])
def test_a_model_job_that_ran_no_step_reads_no_record(tmp_path: Path, job: str) -> None:
    # An earlier attempt's record may still be in the run's artifact: it is not read.
    record = RunRecord(outcome=Outcome.CANNOT_RUN, reason="api_error", head=SHA, model_called=True)
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review", "--model-job", job, "--model-attempt", "")
    body = poster.posts[0][1]
    assert body["output"]["title"] == "crashed: no_record"
    assert body["external_id"] == "crew-v2:crashed:nomodel:42:0"


@pytest.mark.parametrize(
    ("outcome", "reason", "counted"),
    [
        (Outcome.CRASHED, "ConfigError", False),  # a crash says whether it reached the model
        (Outcome.CANNOT_RUN, "api_error", True),  # cost unknown: counted
        (Outcome.INCOMPLETE, "max_turns", True),
        (Outcome.INCOMPLETE, "too_large", False),
        (Outcome.CANNOT_RUN, "no_api_key", False),
    ],
)
def test_a_record_cannot_claim_it_skipped_the_model(
    tmp_path: Path, outcome: Outcome, reason: str, counted: bool
) -> None:
    record = RunRecord(outcome=outcome, reason=reason, head=SHA, model_called=False)
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    ran = "model" if counted else "nomodel"
    assert poster.posts[0][1]["external_id"] == f"crew-v2:{outcome.value}:{ran}:42:1"


@pytest.mark.parametrize(
    ("tokens", "cost", "sdk_cost", "counted"),
    [
        ({}, 0.0, 0.0, False),  # refused before any token: a bad key, a rate limit
        ({"claude-sonnet-5-5": {"input": 10}}, 0.0, 0.0, True),
        ({}, 0.01, 0.0, True),
        ({}, None, 0.0, True),
        ({}, 0.0, 0.01, True),  # the SDK saw a charge the token counts miss
        ({}, 0.0, None, True),
    ],
)
def test_a_refused_run_uses_no_round_only_without_tokens_or_cost(
    tmp_path: Path,
    tokens: dict[str, dict[str, int]],
    cost: float | None,
    sdk_cost: float | None,
    counted: bool,
) -> None:
    record = RunRecord(
        outcome=Outcome.CANNOT_RUN,
        reason="api_error",
        head=SHA,
        model_called=False,
        tokens=tokens,
        cost_usd=cost,
        cost_sdk_usd=sdk_cost,
    )
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    ran = "model" if counted else "nomodel"
    assert poster.posts[0][1]["external_id"] == f"crew-v2:cannot_run:{ran}:42:1"


@pytest.mark.parametrize(
    ("reason", "served", "counted"),
    [
        ("api_error", ["<synthetic>"], False),  # the trial's refused run
        ("credit_low", [], False),
        ("api_error", ["claude-sonnet-5-5"], True),  # a model answered
        ("round_cap", [], True),  # not a refusal the model job records
    ],
)
def test_a_free_refusal_needs_a_refusal_reason_and_no_real_model(
    tmp_path: Path, reason: str, served: list[str], counted: bool
) -> None:
    record = RunRecord(
        outcome=Outcome.CANNOT_RUN,
        reason=reason,
        head=SHA,
        model_called=False,
        served_models=served,
        cost_usd=0.0,
        cost_sdk_usd=0.0,
    )
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    ran = "model" if counted else "nomodel"
    assert poster.posts[0][1]["external_id"] == f"crew-v2:cannot_run:{ran}:42:1"


class FakeArtifacts:
    def __init__(self, token: str) -> None:
        self.deleted: list[str] = []
        FakeArtifacts.last = self

    def paged(self, path: str, params: dict[str, str], key: str | None = None) -> list[Any]:
        assert path == f"/repos/{REPO}/actions/runs/42/artifacts" and key == "artifacts"
        return [
            {"id": 7, "name": "review-record-1"},
            {"id": 9, "name": "review-record-2"},
            {"id": 8, "name": "other"},
            {"id": 10, "name": "review-issue-1"},
        ]

    def delete(self, path: str) -> None:
        self.deleted.append(path)

    last: FakeArtifacts


def test_drop_record_deletes_only_the_record_and_the_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "GitHub", FakeArtifacts)
    assert cli.main(["drop-record", "--repo", REPO, "--run-id", "42"]) == 0
    assert FakeArtifacts.last.deleted == [
        f"/repos/{REPO}/actions/artifacts/7",
        f"/repos/{REPO}/actions/artifacts/9",
        f"/repos/{REPO}/actions/artifacts/10",
    ]


class FakeChecks:
    def __init__(self, token: str) -> None:
        pass

    def paged(self, path: str, params: dict[str, str], key: str | None = None) -> list[Any]:
        assert path == f"/repos/{REPO}/commits/{SHA}/check-runs"
        app = {"slug": "crew-v2-reviewer"}
        return [{"name": "crew-v2 review", "app": app, "external_id": "crew-v2:pass:model:1:1"}]


@pytest.mark.parametrize(("decision", "posted"), [("review", False), ("capped", False)])
def test_a_rerun_does_not_hide_a_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision: str, posted: bool
) -> None:
    monkeypatch.undo()  # the real lookup, against a fake API
    monkeypatch.setenv("GH_TOKEN", "ghs_not-a-real-token-value")
    monkeypatch.setattr(cli, "GitHub", FakeChecks)
    extra = ["--decision", decision, "--reason", "daily_cap", "--app-slug", "crew-v2-reviewer"]
    code, poster = post(tmp_path, *extra, "--model-job", "skipped")
    assert code == 0 and bool(poster.posts) is posted


def test_a_verdict_is_posted_over_an_earlier_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.undo()
    monkeypatch.setenv("GH_TOKEN", "ghs_not-a-real-token-value")
    monkeypatch.setattr(cli, "GitHub", FakeChecks)
    record = RunRecord(outcome=Outcome.PROTECTED, reason="owner push required", head=SHA)
    record.protected = [".github/x"]
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review", "--app-slug", "crew-v2-reviewer")
    assert poster.posts  # a verdict is never held back


GATE_ARGV = [
    "gate",
    "--repo",
    REPO,
    "--pr",
    "5",
    "--sha",
    SHA,
    "--app-slug",
    "crew-v2-reviewer",
    "--run-id",
    "9",
    "--run-attempt",
    "1",
]


@pytest.mark.parametrize(
    ("facts", "caps", "decision"),
    [
        (Facts([], 3, 0, False), [], "decision=capped\nreason=round_cap"),
        (Facts([], 3, 0, False), ["--max-rounds", "4"], "decision=review\nreason="),
        (Facts([], 0, 10, False), [], "decision=capped\nreason=daily_cap"),
        (Facts([], 0, 10, False), ["--max-daily", "30"], "decision=review\nreason="),
        (Facts([], 0, 30, False), ["--max-daily", "30"], "decision=capped\nreason=daily_cap"),
    ],
)
def test_the_gate_decides_with_the_caps_it_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, facts: Facts, caps: list[str], decision: str
) -> None:
    seen: dict[str, Any] = {}

    def fake_gather(*args: Any, **kwargs: Any) -> Facts:
        seen.update(kwargs)
        return facts

    monkeypatch.setattr(cli, "gather", fake_gather)
    output = tmp_path / "out"
    extra = ["--workflow-file", "crew.yaml"]
    assert cli.main([*GATE_ARGV, *caps, *extra, "--output", str(output)]) == 0
    assert output.read_text().startswith(decision + "\n")
    rounds = int(caps[1]) if caps[:1] == ["--max-rounds"] else 3
    assert seen == {"max_rounds": rounds, "workflow_file": "crew.yaml"}


@pytest.mark.parametrize(
    "extra",
    [
        ["--workflow-file", "../review.yml"],
        ["--workflow-file", "review"],
        ["--workflow-file", "a/review.yml"],
        ["--max-daily", "0"],
        ["--max-rounds", "-1"],
    ],
)
def test_gate_caps_and_file_are_checked(tmp_path: Path, extra: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main([*GATE_ARGV, *extra, "--output", str(tmp_path / "out")])


@pytest.mark.parametrize(
    ("reason", "caps", "text"),
    [
        ("daily_cap", [], "the daily cap of 10 review runs"),
        ("daily_cap", ["--max-daily", "30"], "the daily cap of 30 review runs"),
        ("round_cap", ["--max-rounds", "5"], "5 rounds of review already ran"),
    ],
)
def test_a_capped_check_shows_the_real_caps(
    tmp_path: Path, reason: str, caps: list[str], text: str
) -> None:
    _, poster = post(tmp_path, "--decision", "capped", "--reason", reason, *caps)
    assert text in poster.posts[0][1]["output"]["summary"]


def test_head_in_base_is_explained_and_uses_no_round(tmp_path: Path) -> None:
    record = RunRecord(outcome=Outcome.CANNOT_RUN, reason="head_in_base", head=SHA)
    (tmp_path / "record.json").write_text(record.to_json())
    _, poster = post(tmp_path, "--decision", "review")
    body = poster.posts[0][1]
    assert body["external_id"] == "crew-v2:cannot_run:nomodel:42:1"
    assert "already in the base branch" in body["output"]["summary"]


PARITY_RECORDS = [
    RunRecord(outcome=Outcome.PASS, reason="no reviewable changes", head=SHA),
    RunRecord(outcome=Outcome.CANNOT_RUN, reason="head_in_base", head=SHA),
    RunRecord(outcome=Outcome.CANNOT_RUN, reason="no_api_key", head=SHA),
    RunRecord(outcome=Outcome.INCOMPLETE, reason="max_turns", head=SHA),  # claims no model
    RunRecord(outcome=Outcome.INCOMPLETE, reason="max_turns", head=SHA, model_called=True),
    RunRecord(outcome=Outcome.CRASHED, reason="ConfigError", head=SHA),
    RunRecord(
        outcome=Outcome.CANNOT_RUN,
        reason="api_error",
        head=SHA,
        served_models=["<synthetic>"],
        cost_usd=0.0,
        cost_sdk_usd=0.0,
    ),
    RunRecord(outcome=Outcome.CANNOT_RUN, reason="api_error", head=SHA),  # cost unknown
    RunRecord(outcome=Outcome.PASS, head="e" * 40),  # another commit: invalid
]


@pytest.mark.parametrize("step", ["success", "failure", "cancelled", ""])
@pytest.mark.parametrize(
    "text",
    [*(r.to_json() for r in PARITY_RECORDS), "", "not json", None],
    ids=lambda t: "missing" if t is None else (t[:0] or "record"),
)
def test_record_called_agrees_with_the_round_post_check_counts(
    tmp_path: Path, text: str | None, step: str
) -> None:
    # The daily cap reads the model job's "called" mark, the round cap the check's
    # external id: both must count the same runs.
    record = tmp_path / "record.json"
    if text is not None:
        record.write_text(text)
    output = tmp_path / "out"
    argv = ["record-called", "--record", str(record), "--sha", SHA, "--review-step", step]
    assert cli.main([*argv, "--output", str(output)]) == 0
    called = output.read_text().removeprefix("called=").strip()
    _, poster = post(tmp_path, "--decision", "review", "--review-step", step)
    ran = poster.posts[0][1]["external_id"].split(":")[2]
    assert called == ("true" if ran == "model" else "false")


def test_record_called_after_a_skipped_review_step_is_false(tmp_path: Path) -> None:
    (tmp_path / "record.json").write_text(
        RunRecord(outcome=Outcome.FAIL, head=SHA, model_called=True).to_json()
    )
    output = tmp_path / "out"
    argv = ["record-called", "--record", str(tmp_path / "record.json"), "--sha", SHA]
    assert cli.main([*argv, "--review-step", "skipped", "--output", str(output)]) == 0
    assert output.read_text() == "called=false\n"


PRIVATE_MAIL = "write to someone" + "@" + "mail-provider.de"


def event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, private: bool, name: str = REPO) -> None:
    path = tmp_path / "event.json"
    path.write_text(json.dumps({"repository": {"full_name": name, "private": private}}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))


def crashed_with(tmp_path: Path, error: str) -> None:
    record = RunRecord(outcome=Outcome.CRASHED, reason="OSError", head=SHA, error=error)
    (tmp_path / "record.json").write_text(record.to_json())


@pytest.mark.parametrize(
    ("private", "name", "screen", "withheld"),
    [
        (True, REPO, "private", False),
        (True, REPO.upper(), "private", False),
        (True, REPO, "strict", True),
        (False, REPO, "private", True),  # a public repository is screened strictly
        (True, "owner/other", "private", True),  # the event is for another repository
    ],
)
def test_the_private_screen_needs_a_private_repository(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    private: bool,
    name: str,
    screen: str,
    withheld: bool,
) -> None:
    event(tmp_path, monkeypatch, private, name)
    crashed_with(tmp_path, PRIVATE_MAIL)
    _, poster = post(tmp_path, "--decision", "review", "--screen", screen)
    assert ("output withheld" in poster.posts[0][1]["output"]["title"]) is withheld


def test_the_private_screen_without_an_event_is_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    crashed_with(tmp_path, PRIVATE_MAIL)
    _, poster = post(tmp_path, "--decision", "review", "--screen", "private")
    assert "output withheld" in poster.posts[0][1]["output"]["title"]


@pytest.mark.parametrize(
    "error",
    ["ghs_not-a-real-token-value", "a key sk-" + "ant-" + "a" * 30, "see /home/runner/work"],
)
def test_the_private_screen_still_withholds_secrets_and_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    event(tmp_path, monkeypatch, True)
    crashed_with(tmp_path, error)
    _, poster = post(tmp_path, "--decision", "review", "--screen", "private")
    assert "output withheld" in poster.posts[0][1]["output"]["title"]
