"""Build the frozen candidate list for the real-regression set (0017).

Searches each project's merged pull requests since the cutoff line for regression
wording, follows every pull request a hit names, and applies 0017's five rules.
Every pair is written out, accepted or with the rule it failed.

    python3 evals/real/find_candidates.py > evals/real/candidates.json

Needs the GitHub CLI, signed in. Reads public data only.
"""

import json
import re
import subprocess
import sys
import time

PROJECTS = {
    "pytest-dev/pytest": "MIT",
    "tox-dev/tox": "MIT",
    "pypa/pip": "MIT",
    "psf/black": "MIT",
    "python/mypy": "MIT",
    "pydata/xarray": "Apache-2.0",
    "pypa/packaging": "Apache-2.0 OR BSD-2-Clause",
    "pallets/click": "BSD-3-Clause",
    "sympy/sympy": "BSD-3-Clause",
    "sphinx-doc/sphinx": "BSD-2-Clause",
}
CUTOFF = "2026-08-01"
SEARCH_TERMS = ("regression", '"introduced in"', '"caused by"', "broke", "bisect")
CAUSE = re.compile(r"regress|introduc|caused|broke|bisect", re.I)
EXCLUDED = re.compile(
    r"backport|\bbump|dependabot|\bdeps?\b|perf|performance|speed|slow|"
    r"windows|macos|darwin|linux-only|pypy|free-threaded|python 3\.\d+|"
    r"^\W*(test|tests|docs?|chore|ci|build)\b",
    re.I,
)


def gh(*args):
    for _ in range(3):
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout) if r.stdout.strip() else None
        if "rate limit" in r.stderr.lower():
            time.sleep(30)
            continue
        return None
    return None


def files(repo, number):
    got = gh("api", f"repos/{repo}/pulls/{number}/files", "--paginate", "--jq", ".[].filename")
    return got


def file_list(repo, number):
    r = subprocess.run(
        ["gh", "api", f"repos/{repo}/pulls/{number}/files", "--paginate", "--jq", ".[].filename"],
        capture_output=True, text=True,
    )
    return [line for line in r.stdout.splitlines() if line]


def is_test(path):
    return bool(re.search(r"(^|/)(tests?|testing)(/|$)|(^|/)test_[^/]*$|_test\.py$|conftest\.py$", path))


def named_causes(text, own):
    causes = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if not CAUSE.search(sentence):
            continue
        for n in re.findall(r"(?:#|/pull/)(\d{2,6})\b", sentence):
            if int(n) != own:
                causes.add(int(n))
    return causes


def main():
    rows = []
    for repo, licence in PROJECTS.items():
        hits = {}
        for term in SEARCH_TERMS:
            q = f"repo:{repo} is:pr is:merged merged:>={CUTOFF} {term}"
            res = gh("api", "-X", "GET", "search/issues", "-f", f"q={q}", "-f", "per_page=100")
            time.sleep(2.5)
            for item in (res or {}).get("items", []):
                hits[item["number"]] = item
        for number in sorted(hits):
            item = hits[number]
            text = f"{item['title']}\n{item.get('body') or ''}"
            fix = gh("api", f"repos/{repo}/pulls/{number}")
            if not fix or not fix.get("merged_at"):
                continue
            named = set(int(n) for n in re.findall(r"(?:#|/pull/)(\d{2,6})\b", text)) - {number}
            causes = named_causes(text, number)
            fix_files = None
            for ref in sorted(named):
                change = gh("api", f"repos/{repo}/pulls/{ref}")
                if not change or not change.get("merged_at"):
                    continue  # an issue, or a pull request that was not merged
                row = {
                    "project": repo,
                    "licence": licence,
                    "change": ref,
                    "change_title": change["title"],
                    "change_merged": change["merged_at"][:10],
                    "change_merge_commit": change["merge_commit_sha"],
                    "change_lines": change["additions"] + change["deletions"],
                    "change_commits": change["commits"],
                    "fix": number,
                    "fix_title": fix["title"],
                    "fix_merged": fix["merged_at"][:10],
                    "fix_merge_commit": fix["merge_commit_sha"],
                }
                if fix_files is None:
                    fix_files = file_list(repo, number)
                change_files = file_list(repo, ref)
                shared = sorted(set(f for f in change_files if not is_test(f)) & set(f for f in fix_files if not is_test(f)))
                failed = None
                if ref not in causes:
                    failed = "1: the fix does not name it as the cause"
                elif not (CUTOFF <= row["change_merged"] < row["fix_merged"] or (row["change_merged"] == row["fix_merged"] and change["merged_at"] < fix["merged_at"] and row["change_merged"] >= CUTOFF)):
                    failed = "2: not merged before the fix, on or after the cutoff line"
                elif not shared:
                    failed = "3: no changed source file in common"
                elif not any(is_test(f) for f in fix_files):
                    failed = "4: the fix changes no test"
                elif EXCLUDED.search(fix["title"]):
                    failed = "5: backport, dependency, performance, test-only or one-platform fix"
                row["shared_files"] = shared
                row["accepted"] = failed is None
                row["failed_rule"] = failed
                rows.append(row)
        print(repo, len(hits), file=sys.stderr, flush=True)
    rows.sort(key=lambda r: (not r["accepted"], r["fix_merged"], r["project"], r["fix"]))
    json.dump({"cutoff": CUTOFF, "built": time.strftime("%Y-%m-%d"), "rows": rows}, sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
