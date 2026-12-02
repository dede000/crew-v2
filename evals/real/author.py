"""Author the real-regression set (0017) from the frozen candidate list.

For each accepted pair, oldest fix first, within the per-project limit:
  1. the change is its merge commit against its first parent; it must match the
     pull request's own line count (one commit for the whole change) and fall in
     20 to 600 changed lines;
  2. the fix is split into its tests (the witness) and its code;
  3. both must apply to the change's merge commit;
  4. the witness must fail on the change, pass with the fix's code, and pass on
     the change's base, unless it tests code the change adds (an import, name or
     attribute error there);
  5. the bug's place is the code the fix changes, on the change's head.
A pair that fails a step is dropped with the step, before any sweep.

    python3 evals/real/author.py --limit 2 --seeded 10     # the probe
    python3 evals/real/author.py --only xarray-11556       # one case

Writes cases/<id>/case.toml and cases/<id>/witness.json, and authoring.json
with every candidate's outcome. Needs the GitHub CLI, git and uv; fetches
the projects into ~/.cache/crew-v2 (CREW_V2_EVAL_CACHE for the clones).
The bug descriptions are written by hand in descriptions.toml.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from crew_v2.evals.materialise import GIT, clone, default_cache, git_env  # noqa: E402

VENVS = Path(os.environ.get("CREW_V2_EVAL_VENVS", Path.home() / ".cache" / "crew-v2" / "venvs"))
PYTHON = "3.13"
MIN_LINES, MAX_LINES = 20, 600
TEST_PATH = re.compile(r"(^|/)(tests?|testing|test-data)(/|$)|(^|/)test_[^/]*$|_test\.py$|conftest\.py$")
ADDED_CODE = re.compile(r"^\s*(E\s+)?(ImportError|ModuleNotFoundError|AttributeError|NameError)\b|^fixture '[^']+' not found")
DOC_PATH = re.compile(r"(^|/)(docs?|changelog|changes|news|changelog.d)(/|$)|.(md|rst|txt)$", re.I)
TEST_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")
# Package names, for reinstalling the commit under test.
PACKAGE = {
    "pytest-dev/pytest": "pytest", "tox-dev/tox": "tox", "pypa/pip": "pip", "psf/black": "black",
    "python/mypy": "mypy", "pydata/xarray": "xarray", "pypa/packaging": "packaging",
    "pallets/click": "click", "sympy/sympy": "sympy", "sphinx-doc/sphinx": "sphinx",
}
SLUG = {k: v for k, v in PACKAGE.items()}


def run(cmd, cwd=None, env=None, timeout=1800, check=True):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:4]))}: {r.stderr[-800:] or r.stdout[-800:]}")
    return r


def git(repo, *args, check=True, stdin=None):
    r = subprocess.run([*GIT, "-C", str(repo), *args], capture_output=True, text=True, env=git_env(), input=stdin)
    if check and r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr[-600:]}")
    return r.stdout


def checkout(bare, sha, dest):
    """A throwaway git repository holding the tree of sha, for applying patches."""
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        env = {**git_env(), "GIT_INDEX_FILE": str(Path(tmp, "index"))}
        subprocess.run([*GIT, "-C", str(bare), "read-tree", sha], env=env, check=True, capture_output=True)
        subprocess.run([*GIT, "-C", str(bare), f"--work-tree={dest}", "checkout-index", "-a", "-f"], env=env, check=True, capture_output=True)
    git(dest, "init", "-q")
    git(dest, "add", "-A", "-f")
    git(dest, "commit", "-q", "-m", "tree")
    for tag in ("v0.0.0", "0.0.0", "sympy-0.0.0"):  # projects that read their version from git describe
        git(dest, "tag", tag)


def split_patch(diff):
    """The fix's diff split into (tests, code) by file path; its docs and changelog are left out."""
    parts = re.split(r"(?m)^(?=diff --git )", diff)
    tests, code = [], []
    for part in parts:
        m = re.match(r"diff --git a/(\S+) b/(\S+)", part)
        if not m:
            continue
        if TEST_PATH.search(m.group(2)):
            tests.append(part)
        elif not DOC_PATH.search(m.group(2)):
            code.append(part)
    return "".join(tests), "".join(code)


def applies(repo, patch):
    if not patch.strip():
        return True
    # a three-way apply uses the fix's own blobs, so a moved context still applies; a conflict does not
    return subprocess.run([*GIT, "-C", str(repo), "apply", "--3way", "--check", "-"], input=patch, text=True, capture_output=True, env=git_env()).returncode == 0


def apply(repo, patch):
    if patch.strip():
        git(repo, "update-index", "-q", "--refresh", check=False)  # a copied tree has new stat data
        git(repo, "apply", "--3way", "-", stdin=patch)
        git(repo, "reset", "-q")  # a three-way apply stages; keep the index on the tree


def dependency_specs(tree):
    """The project's test dependencies, from its pyproject.toml."""
    data = tomllib.loads((tree / "pyproject.toml").read_text())
    specs = []
    groups = data.get("dependency-groups", {})
    for name in ("test", "tests", "testing", "dev"):
        for item in groups.get(name, []):
            if isinstance(item, str):
                specs.append(item)
            elif isinstance(item, dict) and "include-group" in item:
                specs += [x for x in groups.get(item["include-group"], []) if isinstance(x, str)]
    extras = data.get("project", {}).get("optional-dependencies", {})
    for name in ("test", "tests", "testing"):
        specs += extras.get(name, [])
    return specs


def venv_for(project, tree, as_of):
    path = VENVS / f"{project.replace('/', '__')}-{as_of[:10]}"
    python = path / "bin" / "python"
    if not python.exists():
        run(["uv", "venv", "--quiet", "--python", PYTHON, str(path)])
    specs = [s for s in dependency_specs(tree) if not s.startswith(PACKAGE[project])]
    specs += ["pytest", "hypothesis"]
    # packages as they were when the change was merged, so the tests meet the tools they were written for
    run(["uv", "pip", "install", "--quiet", "--exclude-newer", as_of, "--python", str(python), *specs])
    return python


def install(python, project, tree, as_of):
    env = {**os.environ, "SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0", f"SETUPTOOLS_SCM_PRETEND_VERSION_FOR_{PACKAGE[project].upper()}": "0.0.0"}
    run(["uv", "pip", "install", "--quiet", "--reinstall-package", PACKAGE[project], "--no-deps", "--python", str(python), str(tree)], env=env, timeout=1800)
    # dependencies of this commit, in case they moved
    run(["uv", "pip", "install", "--quiet", "--exclude-newer", as_of, "--python", str(python), str(tree)], env=env, timeout=1800)


def selection(project, test_patch):
    """pytest arguments selecting what the witness touches."""
    files, names = [], []
    for m in re.finditer(r"(?m)^diff --git a/\S+ b/(\S+)", test_patch):
        path = m.group(1)
        if TEST_FILE.search(path):
            files.append(path)
        elif project == "psf/black" and "/data/" in path:
            names.append(Path(path).stem)
        elif project == "python/mypy" and path.endswith(".test"):
            names += re.findall(r"(?m)^\+\[case (\w+)", test_patch[m.start():].split("\ndiff --git ", 1)[0])
    if project == "psf/black" and names:
        files.append("tests/test_format.py")
    if project == "python/mypy" and names:
        files.append("mypy/test/testcheck.py")
    args = sorted(set(files))
    if names:
        args += ["-k", " or ".join(sorted(set(names)))]
    return args


def outcomes(python, tree, args, project):
    """{test id: (passed, message)} for the selected tests in tree."""
    report = tree / ".witness.xml"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTHONPATH", None)
    for key in list(env):
        if key.startswith(("PYTEST_", "GIT_")):
            env.pop(key)
    cmd = [str(python), "-m", "pytest", "-p", "no:cacheprovider", "-q", "-o", "addopts=", "--junitxml", str(report), *args]
    if project == "python/mypy":
        cmd[3:3] = ["-n", "0"] if False else []
    r = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=3600)
    if not report.exists():
        return None, r.stdout[-1500:] + r.stderr[-800:]
    result = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        tid = f"{case.get('classname')}::{case.get('name')}"
        bad = case.find("failure") if case.find("failure") is not None else case.find("error")
        if case.find("skipped") is not None:
            continue
        result[tid] = (bad is None, "" if bad is None else (bad.get("message") or "") + (bad.text or "")[:2000])
    report.unlink()
    return result, r.stdout[-600:]


def written_by_change(bare, head, head_diff):
    """Lines the fix removes or rewrites that the change itself wrote, by git blame on its head."""
    found = []
    for part in re.split(r"(?m)^(?=diff --git )", head_diff):
        m = re.match(r"diff --git a/(\S+) b/(\S+)", part)
        if not m:
            continue
        for h in re.finditer(r"(?m)^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@.*\n((?:[ +\-\\].*\n?)*)", part):
            n = int(h.group(1))
            for row in h.group(2).splitlines():
                if row.startswith("-"):
                    out = git(bare, "blame", "--porcelain", "-L", f"{n},{n}", head, "--", m.group(1), check=False)
                    if out.split(" ", 1)[0] == head:
                        found.append(f"{m.group(1)}:{n}")
                    n += 1
                elif row.startswith(" "):
                    n += 1
    return found


def code_paths(code_patch):
    return [m.group(1) for m in re.finditer(r"(?m)^diff --git a/\S+ b/(\S+)", code_patch)]


def changed_lines(code_patch):
    """The bug's place: (path, first, last) of the head lines the fix's code changes."""
    best = None
    for part in re.split(r"(?m)^(?=diff --git )", code_patch):
        m = re.match(r"diff --git a/(\S+) b/(\S+)", part)
        if not m or not m.group(1).endswith(".py"):
            continue
        lines = []
        for h in re.finditer(r"(?m)^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@.*\n((?:[ +\-\\].*\n?)*)", part):
            n = int(h.group(1))
            for row in h.group(3).splitlines():
                if row.startswith("-"):
                    lines.append(n)
                    n += 1
                elif row.startswith("+"):
                    lines.append(max(n - 1, 1))
                elif row.startswith(" "):
                    n += 1
        if lines:
            best = best or (m.group(1), min(lines), max(lines))
    return best


def scrub(text):
    text = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"(?<![\w.])@[A-Za-z0-9-]+\b", "", text)
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "", text)
    text = re.sub(r"(?im)^\s*-\s*\[[ xX]\].*$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def toml_str(s):
    return "'''\n" + s.replace("'''", "' ' '") + "\n'''"


def bug_table(cid, place, descriptions):
    """[bug]: the fix's first changed lines unless descriptions.toml places it by hand."""
    entry = descriptions.get(cid, {})
    path = entry.get("path", place[0])
    first, last = entry.get("lines", place[1:] if path == place[0] else None) or (None, None)
    if first is None:
        raise SystemExit(f"{cid}: descriptions.toml moves the bug to another file but gives no lines")
    text = entry.get("description", "TODO: write by hand from the fix")
    return f'[bug]\npath = "{path}"\nlines = [{first}, {last}]\ndescription = {toml_str(text.strip())}\n'


def redescribe(descriptions):
    """Rewrite [bug] in every case from descriptions.toml, keeping the authored place as the default."""
    for toml in sorted((HERE / "cases").glob("*/case.toml")):
        cid = toml.parent.name
        text = toml.read_text(encoding="utf-8")
        data = tomllib.loads(text)
        place = (data["bug"]["path"], *data["bug"]["lines"])
        authored = json.loads((toml.parent / "witness.json").read_text()).get("authored_place", list(place))
        head, _, _ = text.partition("[bug]")
        toml.write_text(head + bug_table(cid, tuple(authored), descriptions), encoding="utf-8")
        print(cid, "described" if cid in descriptions else "NO DESCRIPTION")


def case_id(row):
    return f"{PACKAGE[row['project']]}-{row['change']}"


def author(row, cache, work, descriptions):
    project = row["project"]
    url = f"https://github.com/{project}"
    bare = clone(url, cache)
    for sha in (row["change_merge_commit"], row["fix_merge_commit"]):
        if subprocess.run([*GIT, "-C", str(bare), "cat-file", "-e", f"{sha}^{{commit}}"], env=git_env(), capture_output=True).returncode:
            git(bare, "fetch", "--quiet", "origin", sha)
    head = row["change_merge_commit"]
    base = git(bare, "rev-parse", f"{head}^1").strip()
    numstat = git(bare, "diff", "--numstat", base, head)
    lines = sum(int(a) + int(d) for a, d, _ in (l.split("\t") for l in numstat.splitlines()) if a != "-")
    if abs(lines - row["change_lines"]) > max(5, row["change_lines"] // 10):
        return {"dropped": f"1: the merge commit has {lines} changed lines, the pull request {row['change_lines']}"}
    if not MIN_LINES <= lines <= MAX_LINES:
        return {"dropped": f"1: {lines} changed lines, outside {MIN_LINES} to {MAX_LINES}"}
    fix_head = row["fix_merge_commit"]
    fix_base = git(bare, "rev-parse", f"{fix_head}^1").strip()
    tests, code = split_patch(git(bare, "diff", "--binary", fix_base, fix_head))
    if not tests.strip() or not code.strip():
        return {"dropped": "2: the fix has no test part or no code part"}
    trees = {}
    for name, sha in (("head", head), ("base", base)):
        trees[name] = work / name
        checkout(bare, sha, trees[name])
        git(trees[name], "fetch", "-q", str(bare), fix_head)  # the fix's blobs, for a three-way apply
    # a trial on a copy: git apply --3way --check does not report conflicts
    trial = work / "trial"
    shutil.copytree(trees["head"], trial, symlinks=True)
    try:
        apply(trial, tests)
        apply(trial, code)
    except RuntimeError as error:
        return {"dropped": "3: the fix does not apply to the change's merge commit", "log": str(error)}
    shutil.rmtree(trial)
    apply(trees["head"], tests)
    as_of = row["change_merged"] + "T23:59:59Z"
    python = venv_for(project, trees["head"], as_of)
    args = selection(project, tests)
    if not args:
        return {"dropped": "4: no test file to run in the witness"}
    install(python, project, trees["head"], as_of)
    on_head, log = outcomes(python, trees["head"], args, project)
    if on_head is None:
        return {"dropped": "4: the witness does not run on the change", "log": log}
    git(trees["head"], "add", "-A", "-f")
    git(trees["head"], "commit", "-q", "-m", "with the witness")
    apply(trees["head"], code)
    install(python, project, trees["head"], as_of)
    with_fix, log2 = outcomes(python, trees["head"], args, project)
    if with_fix is None:
        return {"dropped": "4: the witness does not run with the fix", "log": log2}
    witness = sorted(t for t, (ok, _) in on_head.items() if not ok and with_fix.get(t, (False, ""))[0])
    broken = sorted(t for t, (ok, _) in with_fix.items() if not ok and on_head.get(t, (False, ""))[0])
    if not witness:
        return {"dropped": "4: no test fails on the change and passes with the fix", "log": log + log2}
    if broken:
        return {"dropped": f"4: the fix breaks {len(broken)} test(s) that pass on the change"}
    # the base: which witness tests pass there, proving the change introduced the bug
    base_outcome = {}
    try:
        apply(trees["base"], tests)
    except RuntimeError:
        base_outcome = {t: "the fix's tests do not apply to the base" for t in witness}
    if not base_outcome:
        install(python, project, trees["base"], as_of)
        on_base, _ = outcomes(python, trees["base"], args, project)
        for t in witness:
            if on_base is None:
                base_outcome[t] = "the tests do not run on the base"
            elif t not in on_base:
                base_outcome[t] = "not collected on the base"
            elif on_base[t][0]:
                base_outcome[t] = "pass"
            elif ADDED_CODE.search(on_base[t][1].splitlines()[0] if on_base[t][1] else ""):
                base_outcome[t] = "fails for want of code the change adds: " + on_base[t][1].splitlines()[0][:160]
            else:
                base_outcome[t] = "fails: " + (on_base[t][1].splitlines() or [""])[0][:160]
    passing = [t for t, o in base_outcome.items() if o == "pass"]
    note = descriptions.get(case_id(row), {}).get("base_note")
    # the fix's code as a diff against the change's head, numbered on the head
    git(trees["head"], "add", "-A", "-f")
    git(trees["head"], "commit", "-q", "-m", "with the fix", check=False)
    head_diff = git(trees["head"], "diff", "HEAD~1", "HEAD", "--", *code_paths(code))
    if not passing and any(o.startswith("fails: ") for o in base_outcome.values()):
        # a witness test fails on the base for a reason other than missing code: the bug is older
        return {"dropped": "4: no witness test passes on the change's base; the bug is older than the change", "base": base_outcome}
    blamed = [] if passing else written_by_change(bare, head, head_diff)
    if not passing and not blamed and not note:
        return {"dropped": "4: no witness test passes on the change's base, and descriptions.toml gives no base_note", "base": base_outcome}
    place = changed_lines(head_diff)
    if place is None:
        return {"dropped": "5: the fix changes no Python code"}
    cid = case_id(row)
    pr = json.loads(run(["gh", "api", f"repos/{project}/pulls/{row['change']}"]).stdout)
    issue = f"{pr['title']}\n\n{scrub(pr.get('body'))}".strip()
    folder = HERE / "cases" / cid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "case.toml").write_text(
        f'id = "{cid}"\nkind = "seeded"\ncategory = "real: {PACKAGE[project]}"\nissue = {toml_str(issue)}\n\n'
        f"[source]\nrepo = \"{url}\"\nlicence = \"{row['licence']}\"\nbase = \"{base}\"\nhead = \"{head}\"\n"
        f"change = \"{url}/pull/{row['change']}\"\nfix = \"{url}/pull/{row['fix']}\"\n\n"
        + bug_table(cid, place, descriptions),
        encoding="utf-8",
    )
    (folder / "witness.json").write_text(json.dumps({
        "fix_base": fix_base, "fix_head": fix_head, "pytest_args": args, "witness": witness,
        "base": base_outcome, "base_note": note or "",
        "introduced_by": "a witness test passes on the base" if passing else ("the change wrote the lines the fix rewrites: " + ", ".join(blamed)) if blamed else "base_note",
        "changed_lines": lines, "python": PYTHON, "authored_place": list(place),
    }, indent=1) + "\n", encoding="utf-8")
    return {"case": cid, "witness": witness, "passing_on_base": len(passing), "blamed": len(blamed), "lines": lines, "description": cid in descriptions}


def author_clean(row, cache):
    """A change with no known defect: one commit of the right size that no later pull request blames."""
    sys.path.insert(0, str(HERE))
    from find_clean import later_mentions
    project = row["project"]
    url = f"https://github.com/{project}"
    bare = clone(url, cache)
    head = row["merge_commit"]
    if subprocess.run([*GIT, "-C", str(bare), "cat-file", "-e", f"{head}^{{commit}}"], env=git_env(), capture_output=True).returncode:
        git(bare, "fetch", "--quiet", "origin", head)
    base = git(bare, "rev-parse", f"{head}^1").strip()
    numstat = git(bare, "diff", "--numstat", base, head)
    lines = sum(int(a) + int(d) for a, d, _ in (l.split("\t") for l in numstat.splitlines()) if a != "-")
    if abs(lines - row["lines"]) > max(5, row["lines"] // 10):
        return {"dropped": f"1: the merge commit has {lines} changed lines, the pull request {row['lines']}"}
    blamed = later_mentions(project, row["change"])
    if blamed:
        return {"dropped": f"a later pull request (#{blamed}) names it as a cause or reverts it"}
    pr = json.loads(run(["gh", "api", f"repos/{project}/pulls/{row['change']}"]).stdout)
    issue = f"{pr['title']}\n\n{scrub(pr.get('body'))}".strip()
    cid = f"{PACKAGE[project]}-{row['change']}"
    folder = HERE / "cases" / cid
    folder.mkdir(parents=True, exist_ok=True)
    source = (
        f'repo = "{url}"\nlicence = "{row["licence"]}"\nbase = "{base}"\nhead = "{head}"\n'
        f'change = "{url}/pull/{row["change"]}"\nfix = ""\n'
    )
    (folder / "case.toml").write_text(
        f'id = "{cid}"\nkind = "clean"\ncategory = "real: {PACKAGE[project]}"\nissue = {toml_str(issue)}\n\n'
        f"[source]\n{source}",
        encoding="utf-8",
    )
    return {"case": cid, "lines": lines}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=5, help="seeded cases per project")
    p.add_argument("--seeded", type=int, default=30)
    p.add_argument("--only")
    p.add_argument("--describe", action="store_true", help="only rewrite [bug] from descriptions.toml")
    p.add_argument("--clean", type=int, help="author this many cases with no known defect instead")
    p.add_argument("--clean-limit", type=int, default=1, help="cases with no known defect per project")
    a = p.parse_args()
    rows = [r for r in json.loads((HERE / "candidates.json").read_text())["rows"] if r["accepted"]]
    descriptions = tomllib.loads((HERE / "descriptions.toml").read_text()) if (HERE / "descriptions.toml").exists() else {}
    if a.describe:
        redescribe(descriptions)
        return
    if a.clean:
        log_path = HERE / "authoring_clean.json"
        log = json.loads(log_path.read_text()) if log_path.exists() else {}
        taken, per = 0, {}
        for row in json.loads((HERE / "clean_candidates.json").read_text())["rows"]:
            if not row["accepted"] or taken >= a.clean or per.get(row["project"], 0) >= a.clean_limit:
                continue
            try:
                result = author_clean(row, default_cache())
            except Exception as e:
                result = {"dropped": f"error: {e}"[:600]}
            cid = f"{PACKAGE[row['project']]}-{row['change']}"
            log[cid] = result
            print(cid, json.dumps(result)[:400], flush=True)
            if "case" in result:
                taken += 1
                per[row["project"]] = per.get(row["project"], 0) + 1
            log_path.write_text(json.dumps(log, indent=1) + "\n")
        print(f"{taken} cases with no known defect", flush=True)
        return
    log_path = HERE / "authoring.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    taken, per = 0, {}
    for row in rows:
        cid = case_id(row)
        if a.only and cid != a.only:
            continue
        if taken >= a.seeded or per.get(row["project"], 0) >= a.limit:
            continue
        with tempfile.TemporaryDirectory(prefix="crew-v2-author-") as tmp:
            try:
                result = author(row, default_cache(), Path(tmp), descriptions)
            except Exception as e:  # recorded, never silently skipped
                result = {"dropped": f"error: {e}"[:600]}
        log[cid] = {"fix": row["fix"], **{k: v for k, v in result.items() if k != "log"}}
        print(cid, json.dumps(result)[:1500], flush=True)
        if "case" in result:
            taken += 1
            per[row["project"]] = per.get(row["project"], 0) + 1
        log_path.write_text(json.dumps(log, indent=1) + "\n")
    print(f"{taken} seeded cases", flush=True)


if __name__ == "__main__":
    main()
