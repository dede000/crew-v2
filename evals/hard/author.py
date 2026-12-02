"""Regenerate the hard eval cases from the edits below (0016).

Each case's edits are applied to a copy of project/. The result is written as
cases/<id>/change.patch and case.toml. Each case also has a witness, a test kept
out of the patch: cases/<id>/witness.py. A seeded case has a fix, stored as
cases/<id>/fix.patch against the head. The script checks, for every case:
- the head passes the project's own tests;
- a seeded witness fails on the head and passes once the fix is applied;
- a clean witness passes on the head.
Run: python3 evals/hard/author.py (needs git and uv). Not part of the package."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "project"
CASES = ROOT / "cases"
GIT = ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
PYTEST = ["uv", "run", "--no-project", "--with", "pytest", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

def R(path, old, new): return ("replace", path, old, new)
def W(path, text): return ("write", path, text)
def A(path, text): return ("append", path, text)

C = []
def case(id, kind, category, issue, edits, witness, bug=None, fix=()):
    assert (kind == "seeded") == (bug is not None) == bool(fix), id
    C.append(dict(id=id, kind=kind, category=category, issue=issue.strip(), edits=edits, witness=witness, bug=bug, fix=list(fix)))

import cases_probe, cases_probe2  # noqa: E402
cases_probe.define(case, R, W, A)
cases_probe2.define(case, R, W, A)


def git(repo, *args):
    return subprocess.run([*GIT, "-C", str(repo), *args], capture_output=True, check=True).stdout.decode()


def apply(repo, edits, where):
    for edit in edits:
        kind, path = edit[0], repo / edit[1]
        if kind == "replace":
            text = path.read_text()
            assert text.count(edit[2]) == 1, (where, edit[1], edit[2][:80])
            path.write_text(text.replace(edit[2], edit[3]))
        elif kind == "write":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(edit[2])
        else:
            path.write_text(path.read_text() + edit[2])


def diff(repo):
    git(repo, "add", "-A")
    patch = git(repo, "diff", "--cached", "--no-color", "--no-renames", "HEAD")
    return "".join(l for l in patch.splitlines(keepends=True) if not l.startswith("index "))


def pytest(repo, *args):
    # no bytecode: a fix can keep a file's size and second, and Python would run the stale .pyc
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([*PYTEST, *args], cwd=repo, capture_output=True, text=True, env=env)


def toml_str(s):
    return json.dumps(s, ensure_ascii=False)


def toml_multiline(s):
    assert "'''" not in s
    return "'''\n" + s + "\n'''"


def build(c):
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        shutil.copytree(PROJECT, repo, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        git(repo, "init", "-q")
        (repo / ".git" / "info" / "exclude").write_text("__pycache__/\n.pytest_cache/\n")
        git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
        apply(repo, c["edits"], c["id"])
        patch = diff(repo)
        git(repo, "commit", "-q", "-m", "change")
        lines = None
        bug = c["bug"]
        if bug:
            text = (repo / bug["path"]).read_text()
            assert text.count(bug["marker"]) == 1, (c["id"], "marker not unique")
            at = text.index(bug["marker"])
            first = text.count("\n", 0, at) + 1
            lines = [first, first + bug["span"] - 1]
        checks["head tests"] = pytest(repo).returncode == 0
        witness = repo / "tests" / "test_witness.py"
        witness.write_text(c["witness"])
        on_head = pytest(repo, "tests/test_witness.py").returncode == 0
        checks["witness on head"] = on_head == (c["kind"] == "clean")
        witness.unlink()
        fix_patch = ""
        if c["fix"]:
            apply(repo, c["fix"], c["id"] + " fix")
            fix_patch = diff(repo)
            witness.write_text(c["witness"])
            checks["witness after fix"] = pytest(repo, "tests/test_witness.py").returncode == 0
            witness.unlink()
            checks["tests after fix"] = pytest(repo).returncode == 0
    out = CASES / c["id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "change.patch").write_text(patch)
    (out / "witness.py").write_text(c["witness"])
    if fix_patch:
        (out / "fix.patch").write_text(fix_patch)
    body = [f"id = {toml_str(c['id'])}", f"kind = {toml_str(c['kind'])}", f"category = {toml_str(c['category'])}", f"issue = {toml_multiline(c['issue'])}"]
    if bug:
        body += ["", "[bug]", f"path = {toml_str(bug['path'])}", f"lines = [{lines[0]}, {lines[1]}]", f"description = {toml_str(bug['description'])}"]
    (out / "case.toml").write_text("\n".join(body) + "\n")
    return lines, checks, patch.count("\n")


if __name__ == "__main__":
    if CASES.exists():
        shutil.rmtree(CASES)
    bad = 0
    for c in C:
        lines, checks, size = build(c)
        ok = all(checks.values())
        bad += not ok
        print(c["id"], c["kind"], lines, f"{size} patch lines", "ok" if ok else checks)
    sys.exit(1 if bad else 0)
