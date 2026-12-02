# First sweep of the public set: Sonnet 5.5, 2 December 2026

The first live sweep of [`evals/public/`](../../public/README.md): every case reviewed once by Sonnet 5.5, each seeded case judged by Opus 5.5. The report is [`claude-sonnet-5-5/report.md`](claude-sonnet-5-5/report.md); the run records and judgements it is computed from sit beside it.

| | |
|---|---|
| Code | commit `b095a60` (the reviewer, the harness and the set as they are there) |
| Reviewer | `claude-sonnet-5-5`, prompt `78cd64a45854`, Agent SDK 0.2.189, CLI 2.1.332 |
| Judge | `claude-opus-5-5` |
| Command | `crew-v2 eval run --live --max-sweep-usd 5 --out <dir>` |
| Spend | $0.38 for reviews, $0.23 for the judge |

## Results

| Metric | Value |
|---|---|
| Catch rate, any severity | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, must-fix only | 20/20 = 100% (95% CI 84% to 100%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review | 0.00 (n = 5) |
| Other alarms per seeded review | 0.20 (95% CI 0.05 to 0.40, n = 20) |
| Cost per review, recomputed from tokens | $0.0152 (95% CI $0.0134 to $0.0170, n = 25) |

No run was capped or retried, and the guard denied no tool call.

## What it shows, and what it does not

- **The set is too easy to rank models.** Every bug was caught as must-fix. The changes are 3 to 33 lines with one bug each, and the reviewer opened a file in only 9 of 25 runs. A perfect score here says the reviewer finds small, local bugs; it cannot tell two models or two prompts apart. Harder cases (larger changes, bugs that only show beyond the diff) are needed for that.
- **Reviewers report one bug more than once.** 12 of 20 seeded reviews described the bug in two or three findings, usually the code and the test that stopped guarding it. The judge counts all of them as the catch (0015).
- **The four other alarms** on seeded cases are should-fix requests for a missing test. Nobody has checked whether they are fair, so they are not counted as false alarms.
- **The hand-check sample** (nine judgements, listed in the report) was read after the sweep by the AI session that ran it, and each one matches the seeded bug. The owner has not checked them yet.
- **Five clean cases** say little about false alarms; the interval shows it.

## Changes to the files

The records are as the sweep wrote them, except that the absolute temporary-directory prefix of the head export is removed from tool-call targets, which leaves paths relative to the export (`ledger/cart.py`). `report.md` is regenerated from these files with `crew-v2 eval report --out evals/results/2026-12-02-public` and matches the sweep's own report.
