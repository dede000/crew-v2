from __future__ import annotations

from pathlib import Path

import pytest

from crew_v2.cli import main
from crew_v2.evals import command
from test_evals_set import PUBLIC


def test_without_a_mode_it_only_prints_the_worst_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path / "out")])
    text = capsys.readouterr().out
    assert code == 0
    assert "25 cases (20 seeded)" in text and "nothing run" in text
    assert "at most $55.00" in text  # 25 x $2.00 + 20 judgements x $0.25
    assert not (tmp_path / "out").exists()


def test_a_live_sweep_needs_a_sweep_budget(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--live"])
    assert code == 2
    assert "needs --max-sweep-usd" in capsys.readouterr().out


def test_a_live_sweep_refuses_a_model_without_a_price(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--live"]
    assert main([*args, "--max-sweep-usd", "5", "--model", "claude-new-9"]) == 2
    assert "no price for claude-new-9" in capsys.readouterr().out
    assert not any(tmp_path.iterdir())


def test_a_missing_keychain_item_stops_a_live_sweep(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(service: str) -> str:
        raise command.KeychainError(f"no keychain item named {service!r}")

    monkeypatch.setattr(command, "keychain_key", missing)
    args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--live"]
    assert main([*args, "--max-sweep-usd", "5"]) == 2
    assert "no keychain item" in capsys.readouterr().out
    assert not any(tmp_path.iterdir())


def test_a_fake_sweep_writes_a_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cases = "s01-page-count,s02-coupon-last-day,c01-catalog-remove"
    args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--fake"]
    assert main([*args, "--cases", cases]) == 0
    report = (tmp_path / "fake" / "report.md").read_text()
    assert "Catch rate, any severity" in report and "95% CI" in report
    capsys.readouterr()
    assert main(["eval", "report", "--out", str(tmp_path)]) == 0
    assert "# Eval report: fake" in capsys.readouterr().out


def test_unknown_cases_are_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--cases", "nope"]
    assert main(args) == 2
    assert "unknown case" in capsys.readouterr().out


def test_a_sweep_too_small_for_one_review_still_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def key(service: str) -> str:
        return "sk-test-unused"

    monkeypatch.setattr(command, "keychain_key", key)
    args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path), "--live"]
    assert main([*args, "--max-sweep-usd", "1"]) == 1  # one review may cost $2.00: none starts
    assert "stopped: sweep budget" in capsys.readouterr().out
    assert (tmp_path / "claude-sonnet-5-5" / "report.md").is_file()


def test_compare_pairs_two_fake_sweeps(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cases = "s01-page-count,s02-coupon-last-day,c01-catalog-remove"
    for run in ("one", "two"):
        args = ["eval", "run", "--set", str(PUBLIC), "--out", str(tmp_path / run), "--fake"]
        assert main([*args, "--cases", cases]) == 0
    capsys.readouterr()
    one, two = str(tmp_path / "one" / "fake"), str(tmp_path / "two" / "fake")
    assert main(["eval", "compare", one, two]) == 0
    text = capsys.readouterr().out
    assert "Seeded cases judged in both: 2." in text and "p = 1.000" in text
    assert main(["eval", "compare", one, str(tmp_path / "nope")]) == 2
