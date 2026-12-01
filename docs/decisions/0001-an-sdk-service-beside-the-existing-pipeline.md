# 0001 An SDK service beside the existing pipeline

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The owner already runs a development system, called V1 here; it is the first consumer of V2. Coding agents (interactive Claude Code sessions) implement issues in isolated worktrees, merge through a scripted gate and ship through a self-hosted deploy pipeline. An analysis of V1 found three weaknesses:

- the coding agent records its own review, and the merge gates run on the client;
- agents run out of work because only a person or the lead agent marks issues ready. Measured on the first consumer, 110 of 158 agent stops were for lack of ready work;
- scheduled monitoring fires hours apart instead of every 15 minutes.

The first is what the reviewer addresses. The second is mostly issue supply: a script that marks an issue ready when its blocker closes covers about 16% of ready events, and the rest needs someone, or a groomer, to decide what is ready next. The third needs a reliable trigger, not a model.

The goals for V2 are hands-on experience with the Claude Agent SDK, parts that keep working while the developer's machine is off, and evidence a reader can check.

## Decision
V2 adds a service built on the Claude Agent SDK beside V1. It is not a rewrite and not the engine that writes the product's code.

It takes three jobs, in this order: **reviewer**, **groomer**, **on-call**. The reviewer addresses the first weakness, the self-attested review. The groomer is meant for issue supply. A job is finished, with eval results and a measured cost per run, before the next is built; there is no date gate.

The reviewer's milestone is split:
- **1a:** the reviewer built and required on this public repo itself, running in shadow on the first consumer (which needs the consumer to open pull requests), a public eval, and a README with measured numbers.
- **1b:** the reviewer required on the first consumer. It gets its own record and done criteria, designed after 1a.

The groomer's design may start once 1a is done; it does not wait for 1b.

The other two weaknesses get non-AI fixes on a parallel track, with their own step in the build order:
- a script that marks an issue ready when its blocker closes;
- a 15-minute cadence for scheduled monitoring, through self-dispatch on the runner it already uses. Only the check that must work with the production machine off needs a trigger hosted elsewhere; that is a scheduler decision, not the on-call job.

The owner lands these by direct push, before the first consumer's rulesets turn on.

## Alternatives rejected
- **Rewrite V1 on the SDK.** A coding session at API rates costs an estimated $1.50 to $5, so the budget covers a fraction of the work V1 does, and V1 works.
- **Move the coding agents to another host first.** A project of its own: V1's scripts are tied to the developer's operating system.
- **Run agents on the production machine.** Build and agent workloads do not share a host with production.
- **Groomer first.** It would serve the machine-off goal and the main cause of starvation, but its authority over readiness is undecided and its output is hard to grade.
- **On-call first.** The most value with the machine off, but the hardest job to evaluate, and it needs logs and a scheduler before it has any depth.
- **Only the non-AI fixes.** Cheap and immediate, and they run in parallel anyway, but they give no SDK experience and no evidence a reader can check.

## Consequences
- Milestone 1 does nothing for the goal of parts that keep working while the developer's machine is off. Once CI is required on the first consumer in 1b, every change to main there depends on that machine.
- The coding agents still depend on the developer's machine.
- The groomer and the on-call job are named but not designed.
- Open question: what authority the groomer has over readiness (suggest only, or mark issues ready itself). Settled in the groomer's design.
- The remaining weaknesses found in V1 are out of scope for now and follow step by step.
