import json
import re
from typing import Any

import pytest

from crew_v2.github.check import (
    CHECK_NAME,
    MAX_ANNOTATIONS,
    MAX_TEXT,
    ZERO_WIDTH,
    check_run,
    external_id,
    line_annotations,
    parse_external_id,
    summary,
)
from crew_v2.reviewer.record import Outcome, RunRecord

SHA = "a" * 40


def finding(
    severity: str = "must_fix", path: str = "src/a.py", line: int | None = 3
) -> dict[str, Any]:
    return {
        "path": path,
        "line": line,
        "severity": severity,
        "title": "t",
        "body": "b",
        "rule": None,
    }


@pytest.mark.parametrize("outcome", list(Outcome))
def test_only_pass_succeeds_and_nothing_is_neutral(outcome: Outcome) -> None:
    payload = check_run(RunRecord(outcome=outcome), SHA, 7)
    assert payload["name"] == CHECK_NAME
    assert payload["head_sha"] == SHA
    assert payload["status"] == "completed"
    assert payload["conclusion"] == ("success" if outcome is Outcome.PASS else "failure")


@pytest.mark.parametrize("outcome", list(Outcome))
@pytest.mark.parametrize("ran", [True, False])
def test_external_id_round_trip(outcome: Outcome, ran: bool) -> None:
    record = RunRecord(outcome=outcome, model_called=ran)
    assert parse_external_id(external_id(record, 123, 2)) == (outcome, ran, 123, 2)


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "crew-v2:pass:model",
        "crew-v2:pass:model:1",
        "x:pass:model:1:1",
        "crew-v2:nope:model:1:1",
        "crew-v2:pass:model:x:1",
        "crew-v2:pass:model:1:-1",
    ],
)
def test_foreign_external_ids_are_ignored(value: str | None) -> None:
    assert parse_external_id(value) is None


def test_text_fits_the_limit_tool_calls_first() -> None:
    calls = [
        {"tool": "Read", "target": "x" * 200, "allowed": True, "reason": "", "duration_ms": 1}
    ] * 400
    record = RunRecord(outcome=Outcome.PASS, tool_calls=calls)
    text = check_run(record, SHA, 7)["output"]["text"]
    assert len(text) <= MAX_TEXT
    assert "400 tool calls left out to fit" in text
    body = text.removeprefix("```json\n").removesuffix("\n```")
    assert json.loads(body)["outcome"] == "pass"


def test_text_is_cut_when_still_too_long() -> None:
    record = RunRecord(outcome=Outcome.FAIL, cost_notes=["n" * 500] * 200)
    text = check_run(record, SHA, 7)["output"]["text"]
    assert len(text) <= MAX_TEXT
    assert text.endswith("cut to fit GitHub's limit\n```")


def test_annotations_capped_and_only_plain_paths() -> None:
    record = RunRecord(
        findings=[finding(line=i + 1) for i in range(60)]
        + [finding(path="/abs/a.py"), finding(path="../a.py"), finding(line=None)]
    )
    notes = line_annotations(record)
    assert len(notes) == MAX_ANNOTATIONS
    assert {n["path"] for n in notes} == {"src/a.py"}
    assert notes[0]["annotation_level"] == "failure"
    levels = line_annotations(RunRecord(findings=[finding("should_fix"), finding("note")]))
    assert [n["annotation_level"] for n in levels] == ["warning", "notice"]


def test_summary_escapes_table_cells_and_mentions() -> None:
    record = RunRecord(
        outcome=Outcome.FAIL,
        findings=[{**finding(), "title": "a | b <img src=x> @someone\nnext &#64;x"}],
        summary="hi @team",
    )
    text = summary(record)
    assert "a \\| b &lt;img src=x&gt; @" + ZERO_WIDTH + "someone next &amp;\\#64;x" in text
    assert re.search("@(?!" + ZERO_WIDTH + ")", text) is None  # no live mention
    assert "Shadow mode" in text


@pytest.mark.parametrize(
    ("outcome", "reason", "owner"),
    [
        (Outcome.INCOMPLETE, "too_large", True),
        (Outcome.CANNOT_RUN, "daily_cap", False),  # the label works again tomorrow
        (Outcome.CANNOT_RUN, "round_cap", True),
        (Outcome.FAIL, "must-fix findings", False),
    ],
)
def test_owner_note(outcome: Outcome, reason: str, owner: bool) -> None:
    text = summary(RunRecord(outcome=outcome, reason=reason))
    assert ("goes to the owner" in text) is owner


def test_backticks_cannot_close_the_fence() -> None:
    ticks = "`" * 4
    record = RunRecord(outcome=Outcome.FAIL, summary=f"x {ticks} @someone ![](http://a/b)")
    text = check_run(record, SHA, 7)["output"]["text"]
    body = text.removeprefix("```json\n").removesuffix("\n```")
    assert "`" not in body
    assert json.loads(body)["summary"] == record.summary


def test_cells_keep_links_images_and_emphasis_as_text() -> None:
    title = "![x](https://tracker.example/p.png) [fix](https://evil.example) *a* _b_"
    record = RunRecord(outcome=Outcome.FAIL, findings=[{**finding(), "title": title}])
    text = summary(record).replace(ZERO_WIDTH, "")
    assert "\\!\\[x\\]\\(https://tracker.example/p.png\\)" in text
    assert "\\[fix\\]" in text and "\\*a\\*" in text and "\\_b\\_" in text
    assert "![" not in text and "](" not in text


@pytest.mark.parametrize(
    ("text", "broken"),
    [
        ("see https://attacker.example/login", "https:" + ZERO_WIDTH + "//"),
        ("see HTTP://a.example", "HTTP:" + ZERO_WIDTH + "//"),
        ("see www.attacker.example", "www" + ZERO_WIDTH + "."),
    ],
)
def test_bare_urls_do_not_become_links(text: str, broken: str) -> None:
    out = summary(RunRecord(outcome=Outcome.FAIL, summary=text))
    assert broken in out
    assert out.replace(ZERO_WIDTH, "").count(text.split()[-1]) == 1  # reads as typed
