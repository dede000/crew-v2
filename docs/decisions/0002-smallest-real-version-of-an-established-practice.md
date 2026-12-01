# 0002 The smallest real version of an established practice

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The owner wants the project run the way a large engineering organisation would run it, and wants a simple design. These pull apart unless there is a rule for choosing.

A design audit found that two fixes this rule calls non-AI were still waiting behind the first AI job, though they need no model and gain nothing from waiting.

## Decision
Every piece of V2 is the smallest real version of a practice large engineering organisations use, and the README names the practice: independent code review as a required check, backlog grooming, on-call triage, cost accounting, evaluation.

Where a plain script or a platform setting does the job, no model is used. Examples: marking an issue ready when its blocker closes is a script; a 15-minute schedule is a scheduler; refusing an unreviewed push is a repository rule.

## Alternatives rejected
- **The most capable agent design.** More SDK surface, but harder to explain, to cost and to evaluate.
- **An agent for every weakness.** Several of them need no judgement at all.
- **Holding the non-AI fixes until an AI job ships.** They compete with nothing, and they get dearer once the consumer's main branch is gated.

## Consequences
- Some V1 weaknesses are fixed outside this repository, with no AI involved. Two of them run as a parallel track that waits for no AI job, with its own step in the plan (see 0012):
  - a script that marks an issue ready when its blocker closes;
  - a reliable 15-minute cadence for the consumer's monitoring check, by having it dispatch itself on the self-hosted runner, as the consumer's deploy already does.
- The consumer's owner lands both with their own push, before any ruleset gates the consumer's main branch.
- They fix part of each weakness, not all of it. A blocker-closed script covers only a minority of ready events; the rest depend on issue supply and ordering. A check that must run with the production machine off still needs a trigger hosted elsewhere.
- A feature enters only when a job needs it (see 0007 for the SDK features of the first job).
