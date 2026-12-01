"""The privacy check: each rule fires on a bad case and stays quiet on a good one.

Bad values are assembled at run time, so this file itself passes the check.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import privacy_check as pc

AT = "@"
BAD_EMAIL = "someone" + AT + "mail-provider.de"
NOREPLY = "12345+someone" + AT + "users.noreply.github.com"
NO_TERMS = pc.Terms((), None)
TERMS = pc.Terms(("secretproject",), "test")


def rules(text: str, terms: pc.Terms = NO_TERMS) -> list[str]:
    return [f.rule for f in pc.scan_text("t", text, terms)]


# --- line rules --------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "write to someone" + AT + "example.com",
        "user" + AT + "host.invalid",
        NOREPLY,
        "version 0.2.177 and 1.2.3.400",
        "listen on 127.0.0.1 or 192.0.2.10",
        "plain prose about a consumer repository",
        "state = threading.local()",
        "plant .claude/settings" + ".local.json on the branch",
        "+" + AT + "pytest.mark.parametrize",
        "-" + AT + "dataclass(frozen=True)",
    ],
)
def test_clean_text_passes(text: str) -> None:
    assert rules(text) == []


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        (f"mail me at {BAD_EMAIL}", "e-mail address outside the allowed domains"),
        (f"+{BAD_EMAIL}", "e-mail address outside the allowed domains"),
        ("x+" + AT + "mail-provider.de", "e-mail address outside the allowed domains"),
        ("key sk-" + "ant-" + "a" * 30, "secret shape (anthropic-key)"),
        ("token gh" + "p_" + "A" * 36, "secret shape (github-token)"),
        ("-----BEGIN RSA " + "PRIVATE KEY-----", "secret shape (private-key)"),
        ("server at 10.1" + ".2.3", "IP address outside the documentation ranges"),
        ("ssh mini-box" + ".local", "local hostname"),
        ("it runs on mini-box" + ".local.", "local hostname"),
    ],
)
def test_bad_text_is_found(text: str, rule: str) -> None:
    assert rule in rules(text)


def test_private_terms_match_case_insensitively() -> None:
    assert rules("the SecretProject repo", TERMS) == ["private term #1"]


def test_findings_never_carry_the_match() -> None:
    findings = pc.scan_text("f.md", f"x {BAD_EMAIL}\nthe secretproject", TERMS)
    for finding in findings:
        assert BAD_EMAIL not in str(finding)
        assert "secretproject" not in str(finding)
    assert [f.where for f in findings] == ["f.md:1", "f.md:2"]


def test_terms_load_from_env_then_file(tmp_path: Path) -> None:
    file = tmp_path / "terms.txt"
    file.write_text("# comment\nAlpha\n\nbeta\n", encoding="utf-8")
    from_file = pc.Terms.load({"CREW_V2_PRIVATE_TERMS": str(file)})
    assert from_file.terms == ("alpha", "beta")
    from_env = pc.Terms.load({"PRIVACY_TERMS": "Gamma\n", "CREW_V2_PRIVATE_TERMS": str(file)})
    assert from_env.terms == ("gamma",)
    missing = pc.Terms.load({"CREW_V2_PRIVATE_TERMS": str(tmp_path / "none")})
    assert missing.source is None


# --- messages and trailers --------------------------------------------------------


def test_trailer_with_a_real_address_is_found() -> None:
    message = f"feat: a thing\n\nCo-Authored-By: Someone <{BAD_EMAIL}>\n"
    found = [f.rule for f in pc.scan_message("m", message, NO_TERMS)]
    assert "trailer Co-Authored-By names an address that is not noreply" in found


def test_trailer_with_an_example_address_is_still_found() -> None:
    message = "fix: x\n\nSigned-off-by: A <a" + AT + "example.com>\n"
    found = [f.rule for f in pc.scan_message("m", message, NO_TERMS)]
    assert found == ["trailer Signed-off-by names an address that is not noreply"]


def test_noreply_trailer_passes() -> None:
    assert pc.scan_message("m", f"fix: x\n\nCo-Authored-By: A <{NOREPLY}>\n", NO_TERMS) == []


def test_strip_comments() -> None:
    assert pc.strip_comments("subject\n# Please enter\nbody") == "subject\nbody"


# --- pre-push ranges --------------------------------------------------------------


def test_pre_push_ranges() -> None:
    zero = pc.ZERO_SHA
    lines = [
        f"refs/heads/a {'1' * 40} refs/heads/a {'2' * 40}",
        f"refs/heads/b {'3' * 40} refs/heads/b {zero}",
        f"(delete) {zero} refs/heads/c {'4' * 40}",
    ]
    assert pc.pre_push_ranges(lines) == [
        [f"{'2' * 40}..{'1' * 40}"],
        ["3" * 40, "--not", "--remotes"],
    ]


# --- real repositories ------------------------------------------------------------


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    return tmp_path


def _commit(
    repo: Path, files: dict[str, str], message: str, email: str, committer: str | None = None
) -> None:
    for name, content in files.items():
        (repo / name).write_text(content, encoding="utf-8")
    env = {
        "GIT_AUTHOR_NAME": "A",
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": "A",
        "GIT_COMMITTER_EMAIL": committer or email,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
    }
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, env=env)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "--no-verify", "-m", message],
        check=True,
        env=env,
    )


def _history(repo: Path, monkeypatch: pytest.MonkeyPatch, terms: pc.Terms) -> list[str]:
    monkeypatch.chdir(repo)
    return [str(f) for f in pc.scan_range(["HEAD"], terms)]


def test_clean_history_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repo(tmp_path)
    _commit(repo, {"a.txt": "hello\n"}, "docs: hello", NOREPLY)
    assert _history(repo, monkeypatch, TERMS) == []


def test_history_finds_identity_message_and_old_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    _commit(repo, {"a.txt": "about secretproject\n"}, "docs: first", NOREPLY)
    _commit(repo, {"a.txt": "clean now\n"}, "docs: second", BAD_EMAIL)
    _commit(repo, {"b.txt": "x\n"}, "fix: for secretproject", NOREPLY, committer=BAD_EMAIL)
    found = _history(repo, monkeypatch, TERMS)
    joined = "\n".join(found)
    # The term was removed from the tree, but the old blob still holds it.
    assert "a.txt (blob" in joined and "private term #1" in joined
    assert any("author: identity e-mail is not a GitHub noreply address" in f for f in found)
    assert any("committer: identity e-mail is not a GitHub noreply address" in f for f in found)
    assert any("message:1: private term #1" in f for f in found)
    assert BAD_EMAIL not in joined and "secretproject" not in joined


def test_a_path_that_breaks_a_rule_is_withheld(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    _commit(repo, {"notes-secretproject.md": f"mail {BAD_EMAIL}\n"}, "docs: notes", NOREPLY)
    found = _history(repo, monkeypatch, TERMS)
    assert len(found) == 2
    assert all(f.startswith("(path withheld) (blob ") for f in found)
    assert "secretproject" not in "\n".join(found)


def test_range_only_scans_new_commits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repo(tmp_path)
    _commit(repo, {"a.txt": "old\n"}, "docs: old", BAD_EMAIL)
    base = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    _commit(repo, {"b.txt": "new\n"}, "docs: new", NOREPLY)
    monkeypatch.chdir(repo)
    assert pc.scan_range([f"{base}..HEAD"], TERMS) == []


def test_text_mode_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PR_BODY", f"ping {BAD_EMAIL}")
    monkeypatch.setenv("PRIVACY_TERMS", "secretproject")
    assert pc.main(["text", "PR_BODY"]) == 1
    monkeypatch.setenv("PR_BODY", "a clean body")
    assert pc.main(["--require-terms", "text", "PR_BODY"]) == 0


def test_require_terms_fails_without_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRIVACY_TERMS", raising=False)
    monkeypatch.setenv("CREW_V2_PRIVATE_TERMS", str(tmp_path / "none"))
    monkeypatch.setenv("PR_BODY", "clean")
    assert pc.main(["--require-terms", "text", "PR_BODY"]) == 2
