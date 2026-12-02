# The public set on three models, 2 December 2026

Three live sweeps of [`evals/public/`](../../public/README.md). Each case was reviewed once by each model, and each seeded case was judged by Opus 5.5. Each model's report sits in its own folder, beside the run records and judgements it is computed from. [`comparisons.md`](comparisons.md) pairs the models case by case.

| | |
|---|---|
| Code | commit `b095a60`: the reviewer, the harness and the set as they are there |
| Reviewers | `claude-haiku-5-5`, `claude-sonnet-5-5` and `claude-opus-5-5`; prompt `78cd64a45854`, Agent SDK 0.2.189, CLI 2.1.332 |
| Judge | `claude-opus-5-5` |
| Per-review cap | $2.00 for Sonnet; $0.25 for Haiku and Opus. No run came near either. |
| Spend | Sonnet $0.38, Haiku $0.03 and Opus $1.02 for the reviews, plus $0.23 to $0.24 per model for the judge |

## Results

| Metric | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| Seeded bugs caught at must-fix (95% CI 84% to 100%) | 20/20 | 20/20 | 20/20 |
| Clean changes failed (95% CI 0% to 43%) | 0/5 | 0/5 | 0/5 |
| False alarms per clean review (n = 5) | 0.00 | 0.00 | 0.00 |
| Other alarms per seeded review (n = 20) | 0.20 | 0.20 | 0.05 |
| Cost per review, recomputed from tokens (n = 25) | $0.0013 | $0.0152 | $0.0407 |

No run was capped or retried, and the guard denied no tool call. In the paired comparison, every pair of models agrees on all 20 seeded cases.

## What it shows, and what it does not

- **The set is a floor, not a ranking.** Every model caught every bug as must-fix. The changes are 3 to 33 lines with one bug each, and Sonnet opened a file in only 9 of its 25 runs. A perfect score says a reviewer finds small, local bugs. It cannot tell two models or two prompts apart. [0016](../../../docs/decisions/0016-a-harder-public-set-that-separates-models.md) tried a harder set; see [the hard set's results](../2026-12-02-hard/README.md).
- **Reviewers report one bug more than once.** For Sonnet, 12 of 20 seeded reviews described the bug in two or three findings, usually the code plus the test that stopped guarding it. The judge counts all of them as the catch (0015).
- **Other alarms on seeded cases** are mostly should-fix requests for a missing test. Nobody has checked whether they are fair, so they do not count as false alarms.
- **The hand-check samples.** The AI session that ran the sweeps read Sonnet's nine flagged judgements, and each one matches the seeded bug. Nobody has read the judgements flagged for Haiku and Opus, and the owner has checked none. For Opus, the judge graded its own model's findings.
- **Five clean cases** say little about false alarms, as the interval shows.

## Changes to the files

The records are as the sweeps wrote them, with one exception: the temporary directory's absolute prefix is removed from tool-call targets. The paths are then relative to the export (`ledger/cart.py`). Each `report.md` is regenerated from these files with `crew-v2 eval report --out evals/results/2026-12-02-public`. Its numbers match the sweep's own report. Since the Sonnet report was first published, it has gained one row, the catch rate with unfinished runs counted as misses.
