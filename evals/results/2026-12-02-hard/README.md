# The hard set's probe cases on three models, 2 December 2026

Four live sweeps of the 20 probe cases in [`evals/hard/`](../../hard/README.md), 16 seeded and 4 clean ([0016](../../../docs/decisions/0016-a-harder-public-set-that-separates-models.md)):
- **`run-a/`** has one run each of Haiku 5.5, Sonnet 5.5 and Opus 5.5;
- **`run-b/`** has a second Haiku 5.5 run, which measures noise.

Opus 5.5 judged every seeded case. [`comparisons.md`](comparisons.md) pairs the runs case by case.

| | |
|---|---|
| Code | branch `evals/hard-set` at `b69aa9a`: the reviewer, the harness and the set as they are there |
| Reviewers | prompt `78cd64a45854`, Agent SDK 0.2.189, CLI 2.1.332; capped at $0.35 a review, which no run reached |
| Spend | $2.91 in all: Haiku $0.22 and $0.21, Sonnet $0.63, Opus $1.85, the judge included |

## Results

| Metric | Haiku (a) | Haiku (b) | Sonnet | Opus |
|---|---|---|---|---|
| Seeded bugs caught, unfinished counted as misses | 15/16 | 14/16 | 14/16 | 15/16 |
| Clean changes failed | 1/4 | 0/4 | 0/4 | 0/4 |
| False alarms per clean review | 1.00 | 0.50 | 0.25 | 0.75 |
| Cost per review, recomputed from tokens | $0.0023 | $0.0022 | $0.0249 | $0.0832 |

The per-model intervals are in each report.

**Paired comparisons:**
- **Haiku and Opus** agree on all 16 seeded cases.
- **Sonnet and Opus, and Haiku and Sonnet,** differ on one case, `s03-gift-message`.
- **Haiku's two runs** also differ on `s03-gift-message`, so that difference is noise.
- **Every run missed `s10-order-discount`.**

## What it shows

- **The rule in 0016 is not met, and the cases explain why.** On 30 seeded cases, Haiku 5.5 would have to miss at least 10. On these 16 it missed one or two, and on the eight second-probe cases, which were written to leave no pointer to their evidence, it missed one. Every model traced the evidence into files the diff does not touch: a promise in a module docstring, a default role in another module, a generator consumed by every carrier in turn. It took them one to three reads.
- **These seeded bugs do not separate current models.** The cases are synthetic one-bug changes to a project of about 1,500 lines. The bugs were written by a Claude model, which may favour the kind of bug Claude models look for.
- **False alarms differ a little,** but four clean cases cannot show it with any confidence.
- **The hand-check samples** in the reports have not been read by anyone.

## Changes to the files

The records are as the sweeps wrote them, with one exception: the temporary directory's absolute prefix is removed from tool-call targets. Each `report.md` is regenerated from these files with `crew-v2 eval report`, and its numbers match the sweep's own.

An earlier probe of the first 12 cases is not published. Five of those cases were fixed after it ran, and the base project changed for the second probe. Its results are summarised in 0016.
