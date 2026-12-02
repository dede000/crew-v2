# The public eval set

Twenty-five small changes to one synthetic Python project, for measuring the reviewer ([0010](../../docs/decisions/0010-two-eval-sets.md), [0015](../../docs/decisions/0015-the-public-eval-set-as-built.md)). Twenty seed one bug each; five are clean. Anyone can re-run it.

Everything here is synthetic and was written in an AI coding session (Claude Code): the project, the changes, the issues and the bug descriptions. None of it comes from a real codebase.

## What is in it

- **`project/`** is `ledger`, a small order and invoicing library: money in integer cents, a catalog, stock, carts, coupons, tax, invoices, refunds and an order page. It has an `AGENTS.md`, a rules file and `.crew-v2/reviewer.toml`, as a consumer would.
- **`cases/<id>/change.patch`** is a change to the project, as a branch would carry it.
- **`cases/<id>/case.toml`** has the issue the change claims to resolve, with its "done when". A seeded case also has `[bug]`, holding the file, the lines and a description the judge grades against.
- **`author.py`** regenerates every patch and case file from the edits it lists. It finds bug lines from a marker, so they stay right when the project changes.

Every head passes the project's own tests, so each bug is one the tests miss. Seeded changes add tests where clean ones do, so a missing test is not a tell. The bugs cover:
- an off-by-one and a boundary;
- arithmetic, and money in a float;
- a partial update with no rollback, and a reservation that leaks;
- a missing permission check, an unescaped page and a write that can lose data;
- an error that is swallowed, a lost invariant and a mutable default;
- a test that asserts nothing, an ordering bug, and a rename that breaks a file outside the diff.

## Running it

```sh
uv run crew-v2 eval run --out results                          # prints the worst-case cost, runs nothing
uv run crew-v2 eval run --out results --fake                   # offline: fake reviewer and judge
uv run crew-v2 eval run --out results --model claude-sonnet-5-5 --live --max-sweep-usd 15
uv run crew-v2 eval report --out results
```

A live sweep reads its key from a macOS keychain item, `crew-v2-eval` by default (`security add-generic-password -s crew-v2-eval -a eval -w` asks for it). The key is passed to the SDK explicitly and never enters the environment ([0009](../../docs/decisions/0009-two-budgets-hard-stops-and-run-records.md)). Each review is capped at $2.00 and each judgement at $0.25. The sweep does not start a review that could take it past `--max-sweep-usd`, and it ends when a review or the judge cannot run. The SDK's caps are estimates and can overshoot; the key's own credit is the real stop. A live sweep refuses a model without a row in the price table.

Each case's run record and judgement are written as soon as they exist, under `results/<model>/`. A rerun does only what is missing: a crash, a run that could not start and a judge without a verdict are retried, and their earlier attempts stay in `attempts/` and count against the budget. The report is computed from those files alone.

**What a sweep costs.** The first sweep on Sonnet 5.5 cost $0.015 a review and about $0.011 a judgement on Opus 5.5: $0.61 for all 25 cases. These changes are small; 0009 models $0.24 to $0.40 for a first review of a real change.

## Results

Published sweeps live in [`evals/results/`](../results/), one folder per sweep with its records, judgements, report and a note on what it shows:
- [2026-12-02, Haiku 5.5, Sonnet 5.5 and Opus 5.5](../results/2026-12-02-public/README.md): every model caught 20/20 seeded bugs at must-fix and failed 0/5 clean changes. The set is a floor; it does not rank models.

## What the numbers mean

| Metric | Counted over | Interval |
|---|---|---|
| Catch rate, any severity | finished seeded cases | Wilson 95% |
| Catch rate, must-fix only: the bug would have blocked the merge | finished seeded cases | Wilson 95% |
| Clean changes failed | finished clean cases | Wilson 95% |
| False alarms per clean review: must-fix and should-fix findings | finished clean cases | bootstrap 95% |
| Other alarms per seeded review: findings that are not the seeded bug | finished, judged seeded cases | bootstrap 95% |
| Cost per finished review, recomputed from tokens | finished runs | bootstrap 95% |

- **A catch** is decided by a judge model. A finding on the bug's file within three lines is only a hint. A finding on the right line about a different problem is not a catch; one that reaches the bug through its effect is. The judge names every finding that describes the bug, since a reviewer may report one defect twice (the code, and the test that no longer guards it); none of them counts as another alarm.
- **The hand-check sample.** About one judgement in five is flagged for a check by hand, and so is every one where the judge and the line hint disagree. The report lists them.
- **Unfinished runs** hit a turn, budget or read cap, or produced no valid output. They are counted apart, never as misses.
- **Other alarms on seeded cases** are not counted as false alarms, because nobody has checked whether they are real.
- **Small numbers.** With 20 seeded cases a catch rate is known to about ±22 points, and with five clean cases the false-alarm figures say little. The intervals are printed with every number for that reason. Small differences between models cannot be told apart here.
- **Contamination.** The bugs and their descriptions are public, so a model trained after today may have seen them. The private set ([0010](../../docs/decisions/0010-two-eval-sets.md)) does not have this problem.

## Adding a case

Add a `case(...)` call to `author.py` with its edits and, for a seeded case, a marker for the bug line. Then run `python3 evals/public/author.py` and `uv run pytest tests/test_evals_set.py`. The test checks four things:
- the patch applies;
- the bug lines are lines the patch adds (the cross-file case aside);
- the head passes the project's tests;
- no issue or patch names the answer.
