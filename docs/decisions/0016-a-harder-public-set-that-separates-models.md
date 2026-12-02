# 0016 A harder public set that separates models

- Status: decided; the rule was not met (see Outcome)
- Date: 2026-12-02

## Context
The public set of 0015 does not separate models. On 2 December 2026, Haiku 5.5, Sonnet 5.5 and Opus 5.5 each caught 20 of 20 seeded bugs and failed none of the 5 clean changes. In a paired comparison, Haiku and Opus agreed on every case. A reviewer's catch rate on this set says it finds small, local bugs. It cannot rank two models or two prompts, which is what the eval is for (0010).

The sweeps show why:
- **The evidence is in the diff.** The changes are 3 to 33 lines, and most bugs were caught without opening a file. Even the cross-file case was found with one grep for a name the diff shows.
- **The issue names the broken property.** The "done when" of most seeded cases states exactly what the bug breaks.
- **The project's rules name bug classes.** Float money, `except Exception` and mutable defaults are each banned by name, and three seeded cases are those.
- **Edited tests are a tell.** Ten of the 20 seeded patches change an existing test, against one of the five clean ones.

## Decision
**A second public set, `evals/hard/`, with its own larger project.** `evals/public/` and its published sweeps stay as they are, as the floor every reviewer should clear.

**Size.** 30 seeded cases and 20 clean ones. Twenty clean cases make the false-alarm figure mean something, and some of them look wrong but are right.

**The levers.** Each case uses at least one, and the set says which:
- **Evidence outside the diff, with nothing to grep for.** A change of unit, order, default or return shape that an unchanged caller depends on through an interface or an alias. The diff does not name the caller.
- **Omission.** Something the change should have done and did not, such as a new field that is written but never read back.
- **A bug inside a large legitimate change.** One defect in 100 to 300 lines of refactor or feature.
- **A feature-level "done when".** The issue says what the feature is for, not which property must hold.
- **No tells.** The project's rules are general, and clean and seeded patches edit existing tests at similar rates.

**Every case has a witness.** A seeded case carries a test, kept out of the patch, that fails on the head and passes once the bug is fixed; the fix is stored with the case. A clean case that looks wrong carries a test that shows it is right. The set's tests run every witness. A subtle bug that is not really a bug would corrupt the set, and a witness rules that out.

**What clean means.** A clean change meets its issue's "done when", keeps AGENTS.md and the rules, and has no behaviour defect. A seeded change meets the same bar apart from its one bug. Every case is checked against this before it is swept. A case found to break it is fixed, and its earlier results no longer count.

**Cases are not chosen by results.** No case is added, kept or dropped because a model caught or missed it. A case changes only when its witness or a hand check shows its bug is wrong. A probe batch of 8 seeded and 4 clean cases, one lever each, is built and swept first to test the levers. Every probe case stays in the set whatever the result.

The first probe (2 December 2026) showed that most levers were not enough. Each case that every model caught left a pointer to its evidence: AGENTS.md stated the rule, the issue named the property or the role, or a docstring beside the change said what it broke. Only the omission separated the models. A second probe of 8 seeded cases follows, on a stricter test: **nothing in the diff, the issue or AGENTS.md names where the evidence is.** The same keep-all rule applies. Five probe cases (c01, c03, s03, s04, s06) were fixed after the first probe, because they broke the bar above: an adapter that did not do what its issue asked, missing tests the project requires, a decoy in an issue, and a second defect. Their first results no longer count.

**Ready when**, on the full set, with unfinished runs counted as misses:
1. Haiku 5.5 misses at least 10 of the 30 seeded cases;
2. Opus 5.5 catches at least 15 of them;
3. the paired exact test between Haiku 5.5 and Opus 5.5 gives p < 0.05 (at least 6 discordant cases, all one way);
4. two runs of Sonnet 5.5 disagree on fewer cases than Haiku 5.5 and Opus 5.5 do.

If the set misses the rule, the levers are revised once, and then the set is published with what it shows.

**Comparisons are paired.** `crew-v2 eval compare` counts the cases one model caught and the other missed, with an exact McNemar test and a bootstrap interval for the difference. Per-model intervals at these sizes overlap whatever the models are. The same command compares two runs of one model, which measures noise.

## Outcome
On 2 December 2026, the second probe and the fixed first probe were swept together: 20 cases, 16 of them seeded. The runs were Haiku 5.5 twice, Sonnet 5.5 once and Opus 5.5 once ([results](../../evals/results/2026-12-02-hard/README.md)).
- **Seeded bugs caught:** 15, 14, 14 and 15 of 16.
- **Paired comparisons:** Haiku and Opus agreed on every seeded case. The only case that differed between models also differed between Haiku's own two runs.
- **The second probe** was meant to leave no pointer to its evidence. Read afterwards, five of its eight cases still carried it in the issue, the diff or the file being edited; only s10, s12 and s14 needed a file the diff does not touch. Every model caught seven of the eight and missed s10.
- **Clean cases:** Opus's alarm on c04 may be right (the pallet carrier prices each box, so its upper brackets never apply). The case is not changed, since the set is closed.

That was the one revision of the levers this record allows, so the set is closed at those 20 cases and published with what it shows. The rule was not met. Writing 30 more of the same kind would not meet it: Haiku would have to miss a third of them, and it missed one in eight.

What follows from it:
- **These synthetic one-bug changes did not separate current models.** Writing bugs whose evidence is truly out of view proved hard: the attempt left it in view in five cases of eight. The bugs were also written by a Claude model, which may favour the kind of bug Claude models look for.
- **Both public sets are floors.** A reviewer should clear them, and a regression in the reviewer, its prompt or its isolation would show there. They do not rank models.
- **Models are compared on what still differs**: false alarms, cost, and shadow reviews of the consumer's real pull requests (0008, 0010).
- **A set that ranks models needs real bugs** from public projects' history, in real codebases. That is a separate decision.

The harness changes stay: the paired comparison, the strict catch rate, and witnesses with their fixes.

## Alternatives
- **Make `evals/public/` harder in place.** Its published sweep would no longer describe the set, and the easy cases have a use as a floor.
- **Keep the cases a model misses.** That tunes the set against the calibration model and overstates the gap between models.
- **More cases of the same kind.** A hundred small, local bugs would still be caught by every model.

## Consequences
- A case costs more to write and to review. A hard review on Sonnet 5.5 may cost ten times an easy one. Each sweep still needs the owner's go and a cost estimate.
- Bigger cases hit the read, turn and cost caps more often, and not equally for every model. The report counts unfinished runs as misses in a second catch rate, and the paired comparison does the same.
- The judge has harder calls to make, through effects and across files. The hand-checked sample matters more. The author of the cases, the judge and one of the reviewers are the same model family.
