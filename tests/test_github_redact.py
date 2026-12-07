import json
from typing import Any

import pytest

from crew_v2.github.check import check_run
from crew_v2.github.redact import (
    PRIVATE_DROPS,
    SCANNER_MISSING,
    SECRET_RULE,
    RecordError,
    load_record,
    load_scanner,
    screen,
    withhold,
)
from crew_v2.reviewer.record import Outcome, RunRecord

SHA = "b" * 40
# Built from parts, as in test_privacy_check.py, so the source itself stays clean.
AT = "@"
LEAKED_MAIL = "mail someone" + AT + "mail-provider.de"
LEAKED_IP = "connect 10.1" + ".2.3 failed"
LEAKED_KEY = "a key sk-" + "ant-" + "a" * 30
MUST_FIX = {
    "path": "src/a.py",
    "line": 2,
    "severity": "must_fix",
    "title": "off by one",
    "body": "the last item is dropped",
    "rule": None,
}


def record_data(**fields: Any) -> dict[str, Any]:
    base = RunRecord(
        outcome=Outcome.FAIL,
        reason="must-fix findings",
        head=SHA,
        summary="one bug",
        done_when="no",
        done_when_reason="drops an item",
        findings=[MUST_FIX],
        model_called=True,
        tool_calls=[
            {"tool": "Read", "target": "src/a.py", "allowed": True, "reason": "", "duration_ms": 3}
        ],
        tokens={"claude-sonnet-5-5": {"input": 10}},
        cost_usd=0.02,
    )
    data = json.loads(base.to_json())
    data.update(fields)
    return data


def test_a_good_record_loads() -> None:
    record = load_record(json.dumps(record_data()), SHA)
    assert record.outcome is Outcome.FAIL
    assert record.findings == [MUST_FIX]
    assert record.model_called


def test_a_pass_without_a_model_loads() -> None:
    data = json.loads(
        RunRecord(outcome=Outcome.PASS, reason="no reviewable changes", head=SHA).to_json()
    )
    assert load_record(json.dumps(data), SHA).outcome is Outcome.PASS


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        json.dumps({**record_data(), "extra": 1}),
        json.dumps({k: v for k, v in record_data().items() if k != "error"}),
        json.dumps(record_data(num_turns="3")),
        json.dumps(record_data(model_called="yes")),
        json.dumps(record_data(outcome="great")),
        json.dumps(record_data(head="c" * 40)),
        json.dumps(record_data(record_version=1)),  # the eval records' version
        json.dumps(record_data(findings=[{**MUST_FIX, "severity": "blocker"}])),
        json.dumps(record_data(findings=[])),  # a fail without a must-fix finding
        json.dumps(record_data(outcome="pass")),  # a pass with a must-fix finding
        json.dumps(record_data(tool_calls=[{"tool": "Read"}])),
        json.dumps(record_data(cost_usd=-1)),
        json.dumps(record_data(tokens={"m": {"input": "many"}})),
        json.dumps(record_data(served_models=["x"] * 501)),
        # a verdict without a review: empty pass, pass or fail without a model run
        json.dumps(
            record_data(
                outcome="pass",
                reason="",
                summary="",
                done_when="",
                done_when_reason="",
                findings=[],
            )
        ),
        json.dumps(
            record_data(
                outcome="pass",
                reason="",
                summary="",
                done_when="",
                done_when_reason="",
                findings=[],
                model_called=False,
            )
        ),
        json.dumps(record_data(model_called=False)),
        json.dumps(
            record_data(
                outcome="crashed",
                reason="x",
                summary="",
                done_when="",
                done_when_reason="",
                findings=None,
            )
        ),
        json.dumps(
            record_data(
                outcome="protected",
                reason="owner push required",
                summary="",
                done_when="",
                done_when_reason="",
                findings=[],
                model_called=False,
            )
        ),
        json.dumps(
            record_data(
                outcome="protected",
                protected=[".github/x.yml"],
                summary="",
                done_when="",
                done_when_reason="",
                findings=[],
            )
        ),
    ],
)
def test_bad_records_are_refused(text: str) -> None:
    with pytest.raises(RecordError):
        load_record(text, SHA)


@pytest.mark.parametrize(
    "fields",
    [
        {"cost_usd": 10**400},
        {"duration_ms": 10**400},
        {"num_turns": 2**53 + 1},
        {"tokens": {"m": {"input": 10**400}}},
    ],
)
def test_numbers_too_large_for_a_float_are_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(RecordError):
        load_record(json.dumps(record_data(**fields)), SHA)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_a_cost_that_is_not_finite_is_refused(value: str) -> None:
    text = json.dumps(record_data()).replace('"cost_usd": 0.02', f'"cost_usd": {value}')
    assert value in text
    with pytest.raises(RecordError, match="finite"):
        load_record(text, SHA)


def test_a_protected_record_loads() -> None:
    data = RunRecord(
        outcome=Outcome.PROTECTED, reason="owner push required", head=SHA, protected=[".github/x"]
    )
    assert load_record(data.to_json(), SHA).protected == [".github/x"]


def test_long_text_is_capped() -> None:
    record = load_record(json.dumps(record_data(error="e" * 10_000)), SHA)
    assert len(record.error) == 5000


def payload_with(**fields: Any) -> dict[str, Any]:
    return check_run(RunRecord(outcome=Outcome.FAIL, head=SHA, **fields), SHA, 1)


def test_a_clean_payload_passes() -> None:
    record = load_record(json.dumps(record_data()), SHA)
    assert screen(check_run(record, SHA, 1), ["a-long-token-value"], load_scanner()) == []


@pytest.mark.parametrize(
    ("fields", "rule"),
    [
        ({"summary": LEAKED_MAIL}, "e-mail address outside the allowed domains"),
        ({"error": LEAKED_IP}, "IP address outside the documentation ranges"),
        ({"error": "see /home/runner/work/x"}, "a local file path"),
        ({"error": "see /private/var/folders/x/T/crew-v2-1/checkout/a.py"}, "a local file path"),
        ({"cost_notes": ["C:\\Users\\x"]}, "a local file path"),
        (
            {"summary": LEAKED_KEY},
            "secret shape (anthropic-key)",
        ),
        ({"summary": "it is s3cr3t-value-1234 here"}, SECRET_RULE),
    ],
)
def test_screen_finds_what_must_not_be_posted(fields: dict[str, Any], rule: str) -> None:
    rules = screen(payload_with(**fields), ["s3cr3t-value-1234", ""], load_scanner())
    assert rule in rules


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("mail jane&#64;mail-provider.de", "e-mail address outside the allowed domains"),
        ("host 10&#46;1&#46;2&#46;3", "IP address outside the documentation ranges"),
    ],
)
def test_text_written_as_entities_is_screened_as_rendered(text: str, rule: str) -> None:
    record = RunRecord(outcome=Outcome.CRASHED, head=SHA, error=text)
    assert rule in screen(check_run(record, SHA, 1), [], load_scanner(), record)


@pytest.mark.parametrize("mark", [0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0xAD])
def test_invisible_characters_cannot_hide_an_address(mark: int) -> None:
    text = "mail jane" + chr(mark) + AT + "mail-provider.de, host 10.1" + chr(mark) + ".2.3"
    record = RunRecord(outcome=Outcome.CRASHED, head=SHA, error=text)
    rules = screen(check_run(record, SHA, 1), [], load_scanner(), record)
    assert "e-mail address outside the allowed domains" in rules
    assert "IP address outside the documentation ranges" in rules


def test_paths_relative_to_the_repository_pass() -> None:
    payload = payload_with(
        error="src/crew_v2/cli.py and .github/workflows/ci.yml, https://github.com/a/b"
    )
    assert screen(payload, [], load_scanner()) == []


def test_routes_are_not_local_paths() -> None:
    payload = payload_with(summary="the handler for /users/:id drops auth")
    assert "a local file path" not in screen(payload, [], load_scanner())
    assert "a local file path" in screen(payload_with(error="c:\\users\\x"), [], load_scanner())


def test_json_escapes_are_not_windows_paths() -> None:
    payload = payload_with(summary="Fix:\nthe thing", error='said "a:\\b"')
    assert screen(payload, [], load_scanner()) == []


def test_no_scanner_withholds() -> None:
    assert screen(payload_with(), [], None) == [SCANNER_MISSING]


def test_withhold_keeps_the_verdict_and_drops_the_text() -> None:
    record = RunRecord(outcome=Outcome.FAIL, head=SHA, summary=LEAKED_MAIL)
    payload = check_run(record, SHA, 1)
    held = withhold(payload, record, ["e-mail address outside the allowed domains"])
    assert held["conclusion"] == "failure"
    assert held["external_id"] == payload["external_id"]
    assert "someone" not in json.dumps(held)
    assert "text" not in held["output"] and "annotations" not in held["output"]


def test_an_address_escaped_in_the_table_and_cut_from_the_text_is_still_found() -> None:
    long = {**MUST_FIX, "line": None, "body": "b" * 1500}
    findings = [{**long, "title": f"t{i}"} for i in range(49)]
    findings.append({**long, "title": "write to someone" + AT + "mail-provider.de"})
    record = load_record(json.dumps(record_data(findings=findings)), SHA)
    payload = check_run(record, SHA, 1)
    assert "someone" + AT + "mail" not in payload["output"]["summary"]  # mention broken
    assert "mail-provider" not in payload["output"]["text"]  # cut to fit
    rule = "e-mail address outside the allowed domains"
    # Found both ways: in the payload as GitHub renders it, and in the raw record.
    assert rule in screen(payload, [], load_scanner())
    assert rule in screen(payload, [], load_scanner(), record)


LEAKED_HOST = "reach build-box." + "internal now"


def test_the_private_profile_drops_only_addresses_and_hosts() -> None:
    strict, private = load_scanner(), load_scanner("private")
    assert strict is not None and private is not None
    dropped = set(strict(LEAKED_MAIL)) | set(strict(LEAKED_IP)) | set(strict(LEAKED_HOST))
    assert dropped == PRIVATE_DROPS  # the names still match privacy_check's rules
    for text in (LEAKED_MAIL, LEAKED_IP, LEAKED_HOST):
        assert private(text) == []
    assert private(LEAKED_KEY) == strict(LEAKED_KEY) != []


def test_the_private_profile_keeps_local_paths_and_own_secrets() -> None:
    payload = payload_with(error="see /home/runner/x with s3cr3t-value-1234")
    rules = screen(payload, ["s3cr3t-value-1234"], load_scanner("private"))
    assert rules == sorted([SECRET_RULE, "a local file path"])


def test_an_unknown_profile_is_refused() -> None:
    with pytest.raises(ValueError, match="profile"):
        load_scanner("lenient")
