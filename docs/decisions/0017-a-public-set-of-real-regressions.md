# 0017 A public set of real regressions

- Status: proposed (the owner reads it before the probe is built or swept)
- Date: 2026-12-02

## Context
Neither synthetic set separates models (0015, 0016). On 2 December 2026, Haiku 5.5, Sonnet 5.5 and Opus 5.5 caught every seeded bug of the first set and 14 or 15 of the 16 on the hard set. In the paired comparisons, Haiku and Opus agreed on every seeded case. The synthetic bugs were written by a Claude model, and even the cases meant to hide their evidence mostly left it in view.

Real bugs are the next attempt, and they may fail too:
- **Real pull requests have not separated models elsewhere.** On a public benchmark of real review comments (SWE-PRBench), Haiku 4.5 and Sonnet 4.6 scored 0.153 and 0.152, and every model found about 30% of the issues.
- **A model may recall a bug instead of finding it.** Public fixes end up in training data, and the ready-made sets are years old. A larger model would then win on memory, not on review.
- **Ready-made sets measure something else.** SWRBench (MIT) labels what human reviewers flagged before merge. Only 278 of its 1,000 pull requests carry a functional issue. Its clean pull requests are only unflagged, and none has a test that proves its bug.

## Decision
**A third public set, `evals/real/`, of regressions that got past review in public Python projects, fixed after the models' training cutoff.** The first two sets stay as floors.

**A seeded case is a pair of merged pull requests in one project:**
- **the change**, which introduced the bug;
- **the fix**, merged on or after 1 July 2026, which names the change as the cause (for example "regression from #N", or a bisect) and adds a test.

The reviewer sees the change, at its own merge commit against its own base, with the change's own description as the issue. It never sees the fix.

**The fix's test is the witness.** It must fail on the change's merge commit and pass once the fix's code is applied there. Before any sweep, a case is dropped if:
- the fix does not apply to the change's merge commit;
- the witness does not behave as above;
- the change is outside 20 to 600 diff lines after the reviewer's exclusions.

Those drops depend only on the case, never on a model's result.

**Clean cases have no known defect.** They are merged pull requests from the same projects, of the same size, merged from July to September 2026. Nothing later may fix or revert them, as far as each project's history shows by the time the set is built. They are reported as "no known defect", not proven clean, and every alarm on them is read by hand before it is called false.

**Projects: a broad mix.** Each must be pure Python with light dependencies, well tested, active, and under a permissive licence:
- pytest, tox, pip, black and mypy (MIT);
- xarray (Apache-2.0);
- packaging (Apache-2.0 or BSD-2);
- click (BSD-3), sympy (BSD-3) and sphinx (BSD-2).

At most five seeded cases come from one project, and at most two in the probe. Each case names its project, licence and both pull requests.

**Memory is measured, not assumed away.** The full set adds five seeded cases whose fix was merged before 2026. They are reported apart and not counted in the catch rate. A model that does much better on them than on the post-cutoff cases is recalling, not reviewing.

**The issue text** is the change's title and description, with handles, names, e-mail addresses and links removed. Nothing in it may come from the fix. The bug description the judge grades against is written by hand from the fix.

**Records are published in full,** including the code they quote, with each project's name, licence and links. The trees are fetched from the projects at run time and pinned by commit, and none of their code is copied into this repository. The materialised repository is committed under the eval identity, so no upstream author or e-mail address reaches a record.

**Selection is frozen before the probe.** The candidate list is committed first: every fix merged since 1 July 2026 in the projects above that a search for regression wording finds. Cases are taken from it in order of fix date, subject to the per-project limits and the drops above, and no case is chosen, kept or dropped because of a sweep.

**The probe comes first:** 10 seeded cases and 5 with no known defect. Haiku 5.5 runs twice and Opus 5.5 once, each review capped at $1, the probe at $13 in all. The full set is built only if both hold:
1. Haiku 5.5 and Opus 5.5 differ on at least 3 seeded cases, all one way;
2. Haiku's two runs differ on fewer seeded cases than Haiku and Opus do.

If the probe misses this, it is published with what it shows and the set stops at the probe.

**The full set** is 30 seeded cases and 20 with no known defect, plus the five memory cases. 0016's rule for "separates models" applies to it unchanged.

## Harness changes
- **`case.toml` gains `[source]`:** the project's URL and licence, the base and head commits of the change, and the fix commit. A set without `project/` is valid when every case has `[source]`.
- **Materialise from a cached clone** with `git archive` of base and head into a fresh repository.
- **Reviewer config** comes from the set (`evals/real/reviewer.toml`), since the projects have none. Their own `AGENTS.md` or `CLAUDE.md`, where one exists, is read as for any consumer.
- **Witnesses are checked at authoring time**, in one virtual environment per project. They are too heavy for CI, which checks only the case files.

## Alternatives
- **SWRBench's functional subset.** Ready-made and MIT-licensed, but old, caught by human reviewers, and without witnesses.
- **More synthetic cases.** 0016 shows they do not separate current models.
- **No public ranking set.** Rank only on the private set and shadow reviews (0010). That stays the fallback if the probe fails.

## Consequences
- **Cost.** A real change is far larger than a synthetic one: 0009 models $0.24 to $0.40 for a first review on Sonnet, and Opus costs about twice that. The probe is about $8 to $13. One Opus run of the full set is $25 to $40, and the four runs of 0016's rule come to roughly $40 to $70. Each sweep still needs the owner's go and a cost estimate.
- **A run needs the network**, to fetch the projects, and a project that rewrites its history or disappears breaks its cases.
- **"Clean" is weaker** than in the synthetic sets: an alarm on a case with no known defect may be a bug nobody has found yet.
- **The judge grades findings on code it has not seen before,** and the hand-checked sample matters more.
- **Cutoffs move.** A model trained after the fixes were merged may have seen them, so each published result names the models' cutoffs and the fixes' dates.
