# The real-regression probe, 2 December 2026

The probe of [`evals/real/`](../../real/README.md) under [0017](../../../docs/decisions/0017-a-public-set-of-real-regressions.md). It covers 7 seeded cases, which are regressions in public Python projects fixed after the models' training cutoff, and 5 cases with no known defect.
- **`run-a/`** has one run each of Haiku 5.5 and Opus 5.5;
- **`run-b/`** has a second Haiku 5.5 run, which measures noise.

Opus 5.5 judged every seeded case. [`comparisons.md`](comparisons.md) pairs the runs case by case, counting catches first at should-fix or above (0017's gate) and then at any severity.

| | |
|---|---|
| Code | branch `evals/real-set` at `4a1dfb3`: the reviewer, the harness and the set as they are there |
| Reviewers | prompt `78cd64a45854`, Agent SDK 0.2.189, CLI 2.1.332; capped at $1 a review, which no run reached |
| Spend | $2.78 in all: Haiku $0.18 and $0.14, Opus $2.45, the judge included |

## Results

What each run caught on the seeded cases. Each cell gives the severity of the finding the judge matched to the bug; "-" means no finding matched it.

| Case | Haiku (a) | Haiku (b) | Opus |
|---|---|---|---|
| `black-5610` | - | - | note |
| `black-5627` | - | - | must-fix |
| `mypy-22203` | must-fix | - | must-fix |
| `sympy-30882` | - | must-fix | note |
| `tox-4281` | should-fix | should-fix | must-fix |
| `tox-4532` | - | - | - |
| `xarray-11696` | should-fix | should-fix | - |
| **Caught at should-fix or above** | **3/7** | **3/7** | **3/7** |
| Caught at any severity | 3/7 | 3/7 | 5/7 |

| | Haiku (a) | Haiku (b) | Opus |
|---|---|---|---|
| Changes with no known defect failed (must-fix) | 0/5 | 0/5 | 0/5 |
| Should-fix alarms on them | 3 | 2 | 1 |
| Cost per review, recomputed from tokens | $0.0068 | $0.0056 | $0.198 |

## What it shows

- **The gate is not met.** At should-fix or above, Opus caught one case Haiku's first run missed (`black-5627`). Haiku caught one that Opus missed (`xarray-11696`). 0017 needed at least three, all one way. Haiku's two runs differ on two cases (`mypy-22203`, `sympy-30882`), as many as Haiku and Opus do. Under 0017 the set stops at this probe.
- **Real regressions are not saturated.** No model caught more than 3 of the 7 at should-fix or above, against 14 to 20 of 20 on the synthetic sets. Every run missed `tox-4532`, and Opus reported nothing at all on `xarray-11696`.
- **At any severity Opus caught 5 and Haiku 3,** the two extra cases being notes that name the bug but do not rate it a defect. Seven cases cannot tell this from noise (p = 0.63).
- **The alarms on changes with no known defect** were not read by hand yet. None was must-fix.
- **Opus cost about thirty times as much as Haiku per review.** It read more files on most seeded cases.
- **The judge's calls** on the cases that decide the gate (`black-5627`, `xarray-11696`) and on `sympy-30882` were read after the sweep, by the AI session that ran it. Each matches the bug's description. The owner has not checked them.

## Changes to the files

The records are as the sweeps wrote them, with one exception: the temporary directory's absolute prefix is removed from tool-call targets. Each `report.md` is regenerated from these files with `crew-v2 eval report`, and its numbers match the sweep's own. The records quote upstream code from the projects named in [`evals/real/README.md`](../../real/README.md), under their licences.
