# 0008 Shadow first, then required

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
A new automated gate that blocks wrongly costs more than one that misses something. Its false-alarm rate is unknown until it has run on real work, and small samples say little: 4 wrong of 20 findings has a 95% interval of 8% to 42%.

## Decision
- **Shadow mode first.** From its first run the app posts its real verdict under the final check name: failure when there is a must-fix finding. Nothing requires the check yet, so the switch changes only the ruleset.
- **The bar.** Required needs at least 30 must-fix findings explicitly marked right or wrong by the owner; unmarked ones are left out. At most 1 in 5 may be wrong, and the upper end of the 95% interval on that share must stay under 1 in 3. Marked findings from this repository and from shadow on the consumer both count, if they come from the same model, prompt and SDK version. Only marks from the owner's own identity count, not the coding agents' (0006). Until the agents have their own identity (milestone 1b), they act with the owner's token, so 1a marks rest on trust: the agents have no command that adds reactions. Shadow also records the would-have-blocked rate, verdicts missing on pushed commits, cap hits, rounds and time to verdict. The share of real bugs caught comes from the eval, not a gate. The switch follows an ordered runbook with a reverse (0012).
- **One version.** The bar belongs to one model, prompt version and SDK version, named in every run record. A change to any of them meets the bar again.
- **Revert.** If more than 1 in 5 of the last 30 marked must-fix findings are wrong, the reviewer goes back to shadow.
- **What blocks.** Only "must fix" findings.
- **When it runs.** When a pull request is marked ready, and on a re-review label or command handled by a workflow on the default branch (the trusted workflow). A re-review covers the changes since the last one and the open findings.
- **Merges of main.** The consumer's merge step often merges a moved main first. A clean merge over a reviewed commit, tested by the trusted workflow, gets the app's pass: no model call, no round. Conflicts resolved by hand get a re-review of the resolution, which is not a round.
- **Rounds.** After three rounds without a pass, the pull request goes to the owner. A coding agent that disagrees with a finding asks the owner; it does not argue with the reviewer. The owner's ruling is a recorded dismissal that later runs read, not a round.
- **Too large.** A run that hits its cap posts "incomplete / too large": a failure, never a pass, sent to the owner with no further rounds.
- **Run caps,** enforced by the trusted workflow: at most three rounds and one run in flight per pull request, none on a commit that has a verdict, a daily cap, and a reserve for runs the owner starts.
- **When the required reviewer cannot run** (budget exhausted, API down, job crashed, hosted minutes exhausted): merges stop. Reviews pause earlier, at a minutes threshold that spares the consumer's alarms (0004). A budget stop is one of three documented errors: credit balance too low, workspace usage limit (HTTP 400), spend limit (HTTP 429). The budgets and their stops are in 0009.
- **Waiver.** Only the owner can waive a single pull request: the app posts a "waived" check on the head commit, linking the record, started only by an act a coding agent cannot perform (for now, a web-interface action that asks the owner to re-authenticate). It carries across a clean merge of main.
- **Break-glass.** If the app or the reviewer is broken, the owner disables the review ruleset alone (CI has its own, 0005), pushes the fix and re-enables it, on record.
- **The coding agent's own in-session review stays** as a pre-flight check, since it costs nothing from this project's budget.

## Alternatives rejected
- **Blocking from the first day.** No measured false-alarm rate to justify it.
- **A count of reviews as the bar.** Passes with no must-fix findings, and counts silence as agreement.
- **Shadow under another check name, or with a neutral result.** Neutral counts as passing once required, and an app can be pinned to a check only after posting it.
- **Passing unreviewed when the reviewer is down.** The gate would then hold only when nothing goes wrong.
- **Reviewing every push.** Multiplies the cost.
- **A waiver by comment or by ruleset bypass.** A comment cannot satisfy an app-pinned check and anyone with the owner's token can forge one. Bypass goes by role and may reach the coding agents' token.
- **GitHub review requests as the re-review signal.** They cannot name an app.
- **Letting agent and reviewer debate.** Unbounded cost, and no person decides.

## Consequences
- An exhausted budget stops merges until the owner waives or the month turns: the later of the plan's billing date, when the credit refreshes, and the 1st, when workspace limits reset.
- The owner marks must-fix findings right or wrong, in shadow and, for the revert rule, after the switch.
- A model, prompt or SDK change means another shadow period, so versions are pinned and changes batched.
