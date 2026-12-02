# 0015 The public eval set as built

- Status: decided
- Date: 2026-12-01

## Context
0010 sets out a public set of about 20 seeded-bug cases, a judge model and three metrics with intervals. Building it raised questions 0010 leaves open:
- what a case contains;
- what counts as a catch and as a false alarm;
- which interval fits which number;
- how a sweep stays inside its budget, and what happens when it stops halfway.

## Decision
**The set.** One synthetic Python project is the shared base. Twenty cases seed one bug each and five are clean. A case is a patch plus `case.toml`, which holds the issue with its "done when" and, for a seeded case, the bug's file, lines and a description. Every head passes the project's own tests. Seeded changes add tests as clean ones do, so neither a red test nor a missing one tells the reviewer which kind it is looking at. A script in the set regenerates every case from listed edits and finds bug lines from markers. A test checks four things:
- every patch applies;
- every bug line is a line the patch adds, except in the cross-file case;
- every head passes its tests;
- no issue or patch names the answer.

**A catch** is decided by a judge model; a finding near the bug's lines is only a hint. The judge is Opus 5.5 for now. When Opus 5.5 is itself a reviewer in a sweep, it grades its own findings, and the hand-checked sample matters more. The judge runs with the reviewer's isolation and no tools at all. The judge names every finding that describes the bug, not only the first, so a second finding on the same defect (often the test that stopped guarding it) is not counted as another alarm; the pilot run showed the need. A judgement records how it was decided. About one judgement in five is flagged for a check by hand, and so is every one where the judge and the line hint disagree. The must-fix catch rate, whether the bug would have blocked a merge, is reported beside the catch rate at any severity.

**False alarms** are counted on clean cases only: must-fix and should-fix findings, not notes. Findings on seeded cases that are not the seeded bug are reported separately, because nobody has checked them.

**Intervals.** Rates get a Wilson 95% interval. False alarms per review and cost per review are means, so they get a percentile bootstrap, seeded so a report repeats.

**A sweep.**
- **Results on disk.** Each case's run record and judgement go to disk as soon as they exist, a rerun does only what is missing, and the report is computed from those files alone.
- **Caps.** A review is capped at $2.00 and a judgement at $0.25.
- **What starts spending.** A live sweep needs `--live` and `--max-sweep-usd`. Without them the command prints the worst case and runs nothing.
- **Stops.** No review starts that could take the sweep past its budget. A review or a judge that cannot run ends the sweep. Spend counts the larger of the recomputed and the SDK's figure, so a run without a price still counts, and a live sweep refuses a model the price table does not have.
- **Retries.** Only a finished or a capped run stands. A run that could not start, a crash and a judge without a valid verdict are retried on the next sweep; their earlier attempts are kept and their cost counts.
- **The first live run is a pilot** of one seeded and one clean case. It measures the cost and compares the recomputed figure with the SDK's before a full sweep is estimated.
- **The key** comes from a keychain item and is passed to the SDK explicitly (0009).

**The privacy check** now requires a letter or digit in an e-mail's local part. A decorator added in a patch reads `+@pytest.mark.parametrize`.

## Alternatives rejected
- **Line overlap as the catch.** It credits a finding on the right line for the wrong reason, and the cross-file bug lies outside the diff.
- **Unchecked findings on seeded cases as false alarms.** Some may be real, and the seeded changes are not otherwise clean.
- **One results file per sweep.** A crash or a budget stop would lose the run, and changing a metric would need a new sweep.
- **Seeded cases without tests.** A reviewer following `AGENTS.md` would flag the missing test, so a seeded case would carry a second defect and a tell.
- **A Wilson interval for the means.** It fits proportions only.

## Consequences
- No live sweep has run; its cost is modelled until the first one measures it.
- The judge is a source of error that the hand-checked sample bounds. Marks on that sample are not yet recorded by the tool.
- The set and its bug descriptions are public, so a later model may have seen them.
- Five clean cases say little about false alarms; the private set and shadow runs (0008) carry that number.
