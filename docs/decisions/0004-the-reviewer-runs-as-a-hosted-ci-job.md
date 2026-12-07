# 0004 The reviewer runs as a hosted CI job

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit
- Amended: 2026-12-07, with the step-4 spike's results on secrets and minutes (0020)

## Context
The reviewer and the groomer react to events. Neither needs a process that stays up. The reviewer must run somewhere the agent under review cannot reach.

Hosted minutes are billed to the caller, so the consumer pays for the reviewer's runs. The consumer's account is on GitHub Pro: $18 of included minutes a month, about 3,000 Linux minutes. The consumer's alarm jobs already use about 430 of them a month, and the pool has run out once, which stopped merges and silenced those alarms. Measured on the first consumer, about 290 to 300 merges a month need review, at 1.2 to 2.1 rounds each. That projects 1,050 to 2,290 review minutes in a month with about 10 active days, and 2,090 to 4,580 in a fully active month.

## Decision
The reviewer runs on GitHub-hosted runners. Its code lives in this repository and the consumer calls it.

It runs as two jobs. The model job holds only the model API key. The posting job holds only the app key and posts the result (0007).

The consumer calls the reviewer's workflow pinned to a full commit SHA. Secrets are passed by name, never inherited. The step-4 spike found that passing by name is also the only way an environment's secret reaches a called job (0020). Every action in both jobs is pinned by full SHA.

Runs use the included pool only. No paid minutes are bought. Running out of minutes is a cannot-run case (0008), with a pause threshold that leaves enough for the alarms.

No server exists until a job needs a reliable schedule or state between runs, which is the on-call job. At that point a free-tier virtual machine is tried first, and a small paid instance replaces it if the free one proves undependable.

## Alternatives rejected
- **A self-hosted runner on the developer's machine.** No hosted minutes, but it is the machine and account the coding agents use, and it is off when that machine sleeps.
- **Paid minutes beyond the included pool.** The owner declined the cost. A pause before the alarms run dry is the limit instead.
- **One job holding both keys.** A model steered by the branch it reads would sit beside the key that posts its verdict.
- **Calling the reviewer by branch or tag.** Any push to this repository would change the code that runs with the consumer's secrets.
- **Inheriting all secrets.** It hands every consumer secret to a workflow that needs two.
- **A small rented server now.** A monthly cost and patching duty for no job that needs it yet.
- **A managed container platform.** Works, with more moving parts than a CI job.
- **A second machine at home.** Hardware to buy, and it shares the home's power and network.

## Consequences
- The reviewer shares the pool with the consumer's alarms. In a fully active month the projection plus the alarms can exceed the pool, so reviews may hit the pause threshold before the month ends.
- To verify before the reviewer runs on the consumer (0012 step 4): the consumer's current minutes use, on the account's billing page, and minutes per review run. A public repository is billed no minutes, so the shadow run on this repository (step 3) could not measure them. The step-4 spike measured them on a private repository instead: 3 billed minutes per review on a run the API refused, one per job, each rounded up to a whole minute. That is a floor: a real review's model job runs longer. The pause point is set after the trial's first real reviews (0020).
- A change to the reviewer reaches the consumer only when the pin is moved.
- "Always on" means "available whenever GitHub is".
- Nothing persists between runs, so run records live on GitHub (0009).
- GitHub's unreliable schedules stay unsolved until the on-call job brings a scheduler.
