# 0012 Milestone 1: the reviewer

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit
- Amended: 2026-12-07, with step 4's status

## Context
One job at a time (0001) needs a definition of "finished". A design audit found that the last planned step, making the reviewer required on the first consumer, is a project of its own: owner-only changes to the consumer's merge step, CI, deploy trigger and credentials. It also found that the first commit would publish a personal e-mail address, and many untested platform behaviours.

## Decision
**Milestone 1a is done when all five hold:**
1. The reviewer is required on this repository's main branch, through its app and ruleset.
2. The reviewer runs in shadow on the first consumer's pull requests.
3. An eval report is published with catch rate, false alarms and cost per model.
4. The README covers the architecture, the threat model and the measured numbers.
5. The owner can walk through the core unaided.

**Milestone 1b, the reviewer required on the first consumer,** gets its own record, design and done criteria, written after 1a.

**Build order for 1a.** Each step leaves something working.
1. This repository: a repo-local noreply identity before the first commit; the first consumer's identity moves to noreply, then GitHub's e-mail push block goes on for the account. Skeleton, CI, ruleset, and a privacy check that also reads commit metadata, messages and pull request text.
2. The reviewer core and the public eval set.
3. An enforcement spike on the kept scratch repository, testing 0005's open list plus environments, triggers, symlink reads and the SDK ignoring the branch's hooks and settings; results go into 0005's table. Then the GitHub App, with the reviewer in shadow on this repository's own pull requests.
4. The first consumer: a way for coding agents to open pull requests, and the reviewer in shadow there. Status on 7 December 2026: the spike has passed, and the reusable workflow is built and pinned. The consumer's side and the trial remain (0020).
5. The private eval set, the model comparison, the model choice.
6. The reviewer becomes required here once it meets 0008's bar on the chosen model, including at least 30 explicitly marked must-fix findings, through an ordered switch runbook with its reverse.
7. README, threat model, published numbers.

**In parallel, a step of its own:** the non-AI fixes on the consumer (0001, 0002), pushed by its owner before any ruleset there.

**1b in outline.** It starts with a CI-only ruleset on the consumer: one named required CI context, planned with the deploy-trigger and runner-hook changes it forces. Review and CI live in separate rulesets, so the reviewer can be switched off alone. Then the rest of the consumer's side, an ordered switch runbook and its reverse, and the credential boundary: a separate operating-system user for the coding agents and the runner, tested so that an agent cannot obtain the owner's token, or a limit stated in the threat model.

The coding agents' identity, its permissions and how the consumer's merge step reads the verdict are named now (0006). Until 1b decides, the threat model says the review is independent of a careless coding agent, not a hostile one.

**Effort.** To be estimated: 1a once the spike has settled the platform unknowns, 1b in its own record.

## Alternatives rejected
- **A fixed deadline.** The owner wants to continue straight into the next job when this one is done, so the criteria decide, not a date.
- **Starting on the consumer.** The reviewer reaches it only at step 4, in shadow, after the reviewer has run on real pull requests in public.
- **One milestone ending with the reviewer required on the consumer.** It hid a consumer-side project with no estimate and held the groomer back.
- **The CI-only ruleset during 1a.** It would surface breakage early, but it needs the consumer's CI rework, which is 1b work.
- **Deciding the credential boundary now.** A separate user is close to moving the coding agents, which 0001 rejected as a project of its own.

## Consequences
- Changes to the consumer's protected pipeline files are made by its owner's own push, never by a coding agent.
- Until 1b, the coding agent's self-recorded review stays the only blocking review on the consumer.
- The groomer's design may start when 1a is done.
- The scratch repository is kept.
