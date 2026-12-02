# 0017 A public set of real regressions

- Status: decided
- Date: 2026-12-02

## Context
Neither synthetic set separates models (0015, 0016). On 2 December 2026, Haiku 5.5, Sonnet 5.5 and Opus 5.5 caught every seeded bug of the first set and 14 or 15 of the 16 on the hard set. In the paired comparisons, Haiku and Opus agreed on every seeded case. The synthetic bugs were written by a Claude model, and even the cases meant to hide their evidence mostly left it in view.

Real bugs are the next attempt, and they may fail too:
- **Real pull requests have not separated models elsewhere.** On a public benchmark of real review comments (SWE-PRBench), Haiku 4.5 and Sonnet 4.6 scored 0.153 and 0.152, and every model found about 30% of the issues.
- **A model may recall a bug instead of finding it.** Public fixes end up in training data, and the ready-made sets are years old. A larger model would then win on memory, not on review.
- **Ready-made sets measure something else.** SWRBench (MIT) labels what human reviewers flagged before merge. Only 278 of its 1,000 pull requests carry a functional issue. Its clean pull requests are only unflagged, and none has a test that proves its bug.

## Decision
**A third public set, `evals/real/`, of regressions that got past review in public Python projects, made and fixed after the models' training cutoff.** The first two sets stay as floors.

**The cutoff line is 1 August 2026.** Haiku 5.5, Sonnet 5.5 and Opus 5.5 each state a training data cutoff of June 2026, and the line leaves a month's margin. Both pull requests of a seeded case are merged on or after it.

**A seeded case is a pair of merged pull requests in one project:**
- **the change**, which introduced the bug;
- **the fix**, merged later, which names the change as the cause (for example "regression from #N", or a bisect) and adds a test.

The reviewer sees the change, at its own merge commit against its own base, with the change's own description as the issue. It never sees the fix.

**The fix's test is the witness.** It must fail on the change's merge commit and pass once the fix's code is applied there. The change must also be shown to have introduced the bug, in one of two ways:
- at least one witness test passes on the change's base;
- when the fix's tests cannot run on the base (most often because the change edited the same test files), git blame on the change's head shows that the change itself wrote lines the fix rewrites.

A witness test that fails on the base for any other reason means the bug is older than the change. Before any sweep, a case is dropped if:
- the fix does not apply to the change's merge commit;
- the witness does not behave as above, or the change is not shown to have introduced the bug;
- the change is outside 20 to 600 diff lines after the reviewer's exclusions.

Those drops depend only on the case, never on a model's result.

**Clean cases have no known defect.** They are merged pull requests from the same projects, of the same size, merged in August and September 2026. Nothing later may fix or revert them, as far as each project's history shows by the time the set is built. They are reported as "no known defect", not proven clean, and every alarm on them is read by hand before it is called false.

**Projects: a broad mix.** Each must be pure Python with light dependencies, well tested, active, and under a permissive licence:
- pytest, tox, pip, black and mypy (MIT);
- xarray (Apache-2.0);
- packaging (Apache-2.0 or BSD-2);
- click (BSD-3), sympy (BSD-3) and sphinx (BSD-2).

At most five seeded cases come from one project, and at most two in the probe. Each case names its project, licence and both pull requests.

**Memory is measured, not assumed away.** The full set adds five seeded cases whose change and fix were both merged before 2026. They are reported apart and not counted in the catch rate. A model that does much better on them than on the post-cutoff cases is recalling, not reviewing.

**The issue text** is the change's title and description, with handles, names, e-mail addresses and links removed. Nothing in it may come from the fix. The bug description the judge grades against is written by hand from the fix.

**Records are published in full,** including the code they quote, with each project's name, licence and links. The trees are fetched from the projects at run time and pinned by commit, and none of their code is copied into this repository. The materialised repository is committed under the eval identity, so no upstream commit author or e-mail address reaches a record.

Upstream code can still carry what the privacy check refuses (0013): an author's e-mail address in a header, a private address in a test. Records pass `privacy_check.py` before they are committed, like every file. A record that fails has the matched text replaced by `[removed]`, and the results note lists which records were changed and by which rule. A sample of six candidate diffs (49 KB) passed the check unchanged.

**Selection is frozen before the probe.** The candidate list is committed first. It holds every merged pull request in the projects above, merged since the cutoff line, that a search for regression wording finds ("regression", "introduced in", "caused by", "broke", "bisect"), and every pull request it names. A pair is accepted when all of these hold, and each rejected row in the list carries the rule it failed:
1. the fix's own title or description names the change as the cause of the bug it fixes;
2. the change was merged before the fix, and both on or after the cutoff line;
3. the two share at least one changed source file;
4. the fix adds or changes a test;
5. the fix is not a backport, a dependency update, a performance fix, a test-only change or a fix for one platform or Python version only.

Accepted pairs are taken oldest fix first, subject to the per-project limits and the drops above. No case is chosen, kept or dropped because of a sweep.

**A smoke review comes first:** one seeded case on Haiku 5.5, a few cents, to measure cost, turns and reads on a real change before the probe's estimate is trusted. The reviewer's caps for the set (turns, reads, diff lines) are set from it and frozen before the probe.

**Then the probe:** 10 seeded cases and 5 with no known defect. Haiku 5.5 runs twice and Opus 5.5 once, each review capped at $1, the probe at $13 in all. Unfinished runs count as misses (0016). The full set is built only if all three hold:
1. Opus 5.5 catches at least 3 seeded cases that Haiku 5.5's first run misses, and Haiku catches none that Opus misses, a catch counting at should-fix or must-fix;
2. Haiku's two runs differ on fewer seeded cases than Haiku's first run and Opus do;
3. no more than 2 of the seeded cases behind the difference in 1 are unfinished runs of Haiku. A gap made of caps is a gap in budget, not in review.

This is a go/no-go gate for spending on the full set, not evidence that one model reviews better: three discordant cases give p = 0.25. If the probe misses it, the probe is published with what it shows and the set stops there.

**The full set** is 30 seeded cases and 20 with no known defect, plus the five memory cases. 0016's rule for "separates models" applies to it unchanged.

## Harness changes
- **`case.toml` gains `[source]`:** the project's URL and licence, the base and head commits of the change, and the fix commit. A set without `project/` is valid when every case has `[source]`.
- **Materialise from a cached clone** with `git archive` of base and head into a fresh repository.
- **Reviewer config** comes from the set (`evals/real/reviewer.toml`), since the projects have none. Their own `AGENTS.md` or `CLAUDE.md`, where one exists, is read as for any consumer.
- **Witnesses are checked at authoring time**, in one virtual environment per project. They are too heavy for CI, which checks only the case files.

## As built (2 December 2026)
**Candidates.** `evals/real/candidates.json` holds 193 pairs from the ten projects. 15 pass the five rules; 156 fail rule 1 (the fix does not name the change as the cause), 14 fail rule 2, 1 fails rule 3, 5 fail rule 4 and 2 fail rule 5.

**Authoring.** `evals/real/author.py` proved 7 of the 15, at most two per project. Eight were dropped before any sweep, each with the step it failed:
- `sympy-30132` is 2,552 lines, outside the size range;
- the fixes of `xarray-11556` and `black-5237` conflict with the change;
- in `black-5558`, `black-5633` and `xarray-11868`, a witness test fails on the change's base for a real reason, so the bug is older than the change;
- no fix test of `sympy-30983` fails on the change;
- `packaging-1439` cannot be shown to have introduced its bug: its fix's tests do not apply to the base, and the lines the fix rewrites were not written by the change.

Three of the seven are proven by a witness test that passes on the base (`black-5610`, `black-5627`, `tox-4281`). The other four are proven by blame (`mypy-22203`, `sympy-30882`, `tox-4532`, `xarray-11696`). Each `witness.json` records every witness test's outcome on the base.

Choices made while building, none of which looks at a model's result:
- **The fix applies by a three-way merge**, using the fix's own blobs, and a conflict drops the case. Most fixes do not apply as a plain patch a few weeks later.
- **The fix's documentation and changelog are left out.** The witness is the fix's tests, and the fix is its source code.
- **Dependencies are installed as they were on the change's merge date** (`uv --exclude-newer`), so the tests meet the tools they were written for. Projects that read their version from `git describe` get a placeholder tag.
- **The bug's place is the first lines the fix changes, numbered on the change's head,** unless `descriptions.toml` places it by hand. Two cases are placed by hand, where those first lines are an import. The place is only the judge's hint.
- **One witness is wider than its bug.** `sympy-30882`'s fix also moves a function, and a test of the moved function is among its witness tests. The judge grades the description, so the case stands.
- **The reviewer's gates pass every case.** The largest change is 514 of the 900 lines allowed, and none touches a protected path.

**No known defect.** `evals/real/clean_candidates.json` holds 641 pull requests, and 274 pass its rules. The probe takes the oldest first, one per project: 5 cases.

**Smoke review.** One seeded case (`tox-4281`, 237 lines) ran on Haiku 5.5, in 3 tool calls with no file read, for $0.0049; the judge cost $0.019. The judge counted it as caught, on a note that names the changed line and calls it "worth a check" without saying what breaks. Haiku's one must-fix finding is about something else. Caps and Opus's cost are not measured by one Haiku run that read nothing; `reviewer.toml` stays as written (900 diff lines, 60 reads, 40 turns).

**Revised cost.** At about $0.005 a review on Haiku, and Opus at forty times Haiku's price per token, the probe (13 cases, Haiku twice and Opus once, judged) is about $2 to $6. Its $13 cap stands.

## Decided before the probe (the owner, 2 December 2026)
1. **The probe runs at 7 seeded cases**, which is all the frozen list holds, with the gate as written. A full set of 30 needs a wider search, by its own amendment after the probe.
2. **The gate counts a catch only at should-fix or must-fix.** A note that only hints at the bug does not count. `crew-v2 eval compare --at should-fix` pairs on that, and the results show the any-severity comparison beside it.
3. **`mypy-22203` stays.** Its change broke the project's own tests, no rule excludes it, and a reviewer could catch it.

## Outcome of the probe (2 December 2026)
The probe ran Haiku 5.5 twice and Opus 5.5 once on the 12 cases, for $2.78 ([results](../../evals/results/2026-12-02-real-probe/README.md)).
- **At should-fix or above,** each run caught 3 of the 7 seeded cases. Opus caught one case Haiku's first run missed, and Haiku caught one Opus missed. Haiku's two runs differ on two cases.
- **The gate is not met,** so the set stops at the probe, which is published with what it shows.
- **Unlike the synthetic sets, the real cases are not saturated:** at most 3 of 7 were caught at should-fix or above, against 14 to 20 of 20 on the synthetic sets.
- **At any severity, Opus caught 5 and Haiku 3.** Seven cases cannot separate that from noise.

Whether a larger set of real regressions is worth building is a new decision for the owner, not a continuation of this one.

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
