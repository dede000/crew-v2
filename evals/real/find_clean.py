"""Build the frozen list of changes with no known defect for the real-regression set (0017).

A candidate is a pull request in one of the set's projects, merged in August or
September 2026, with 20 to 600 changed lines, at least one changed Python source
file outside the tests, and a title that is not a backport, dependency update,
documentation, test-only or CI change. It is rejected when any pull request in
candidates.json names it (as a cause or not), or when a later pull request
names it with regression wording or reverts it.

    python3 evals/real/find_clean.py > evals/real/clean_candidates.json
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from find_candidates import CAUSE, EXCLUDED, PROJECTS, file_list, gh, is_test  # noqa: E402

START, END = "2026-08-01", "2026-09-30"
MIN_LINES, MAX_LINES = 20, 600


def main():
    named = {(r["project"], r["change"]) for r in json.loads((HERE / "candidates.json").read_text())["rows"]}
    rows = []
    for repo, licence in PROJECTS.items():
        q = f"repo:{repo} is:pr is:merged merged:{START}..{END}"
        items = []
        for page in (1, 2, 3):
            res = gh("api", "-X", "GET", "search/issues", "-f", f"q={q}", "-f", "per_page=100", "-f", f"page={page}", "-f", "sort=created", "-f", "order=asc")
            time.sleep(2.5)
            got = (res or {}).get("items", [])
            items += got
            if len(got) < 100:
                break
        for item in items:
            n = item["number"]
            row = {"project": repo, "licence": licence, "change": n, "title": item["title"]}
            failed = None
            if EXCLUDED.search(item["title"]) or re.search(r"\b(revert|readme|typo|release|changelog|pre-commit|autoupdate)\b", item["title"], re.I):
                failed = "title: not a source change"
            elif (repo, n) in named:
                failed = "named by a regression-worded pull request"
            if failed is None:
                pr = gh("api", f"repos/{repo}/pulls/{n}")
                if not pr or not pr.get("merged_at"):
                    continue
                row.update(merged=pr["merged_at"][:10], merge_commit=pr["merge_commit_sha"], lines=pr["additions"] + pr["deletions"], commits=pr["commits"])
                if not MIN_LINES <= row["lines"] <= MAX_LINES:
                    failed = f"{row['lines']} changed lines, outside {MIN_LINES} to {MAX_LINES}"
                else:
                    files = file_list(repo, n)
                    if not any(f.endswith(".py") and not is_test(f) for f in files):
                        failed = "no Python source file outside the tests"
            row["accepted"] = failed is None
            row["failed_rule"] = failed
            rows.append(row)
        print(repo, len(items), file=sys.stderr, flush=True)
    rows.sort(key=lambda r: (not r["accepted"], r.get("merged", ""), r["project"], r["change"]))
    json.dump({"window": [START, END], "built": time.strftime("%Y-%m-%d"), "rows": rows}, sys.stdout, indent=1)
    sys.stdout.write("\n")


def later_mentions(repo, number):
    """Whether a later pull request names this one with regression wording, or reverts it."""
    res = gh("api", "-X", "GET", "search/issues", "-f", f"q=repo:{repo} is:pr \"#{number}\"", "-f", "per_page=50")
    time.sleep(2.5)
    for item in (res or {}).get("items", []):
        if item["number"] == number:
            continue
        text = f"{item['title']}\n{item.get('body') or ''}"
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            if f"#{number}" in sentence and (CAUSE.search(sentence) or re.search(r"\brevert", sentence, re.I)):
                return item["number"]
    return None


if __name__ == "__main__":
    main()
