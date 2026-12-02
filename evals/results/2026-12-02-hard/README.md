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

- **The rule in 0016 is not met, and the cases explain why.** On 30 seeded cases, Haiku 5.5 would have to miss at least 10. On these 16 it missed one or two. On the eight second-probe cases, which were meant to leave no pointer to their evidence, it missed one.
- **These seeded bugs do not separate current models.** The cases are synthetic one-bug changes to a project of about 1,500 lines. The bugs were written by a Claude model, which may favour the kind of bug Claude models look for.
- **The second probe left more in view than it was meant to.** Read afterwards, five of its eight cases still carried their evidence near the change:
  - `s16`'s issue says the window runs from shipping;
  - `s11`'s diff removes the check it breaks;
  - both halves of `s15` are in the diff;
  - `s09` and `s13` break a promise or a convention of the file they edit.

  Only `s10`, `s12` and `s14` needed a file the diff does not touch. Every model traced `s12` and `s14` in one to three reads, and every model missed `s10`.
- **The alarms on clean cases, read after the sweep:**
  - Haiku's must-fix on `c01` is wrong. It says a test assertion fails, but the head's tests pass.
  - The should-fix alarms on `c02` (a sku with no pallet size raises `KeyError`) and `c03` (the carrier's reply is not range-checked) are fair robustness requests, not defects under 0016's bar.
  - Opus's alarm on `c04` may be a real defect. The pallet carrier prices each box on its own, so the 100 kg and 200 kg brackets on its rate card can never apply. The set is closed, so the case stays as it is; read its false-alarm count with that in mind.
  - Four clean cases say little about false alarms either way.
- **The hand-check samples** in the reports have not been read by anyone.

## Changes to the files

The records are as the sweeps wrote them, with one exception: the temporary directory's absolute prefix is removed from tool-call targets. Each `report.md` is regenerated from these files with `crew-v2 eval report`, and its numbers match the sweep's own.

An earlier probe of the first 12 cases is not published. Five of those cases were fixed after it ran, and the base project changed for the second probe. Its results are summarised in 0016.
