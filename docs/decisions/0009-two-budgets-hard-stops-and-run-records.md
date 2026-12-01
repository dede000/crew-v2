# 0009 Two budgets, hard stops and run records

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The service is paid from two separate monthly API budgets of $100 each. Evals are the expensive, bursty part; live reviews must not stop because an experiment ran. Measured on the first consumer, coding agents merge about 300 branches a month, each needing 1.2 to 2.1 review rounds. Modelled on Sonnet 5.5 at $0.24 to $0.40 a first review, that is $70 to $185 in a month with about 10 active days, and up to $370 in a fully active one. Without cuts, at the expected rate, the live budget runs out after about 9 active days, and a required reviewer that cannot run stops all merges (0008).

## Decision
- **Two budgets, three keys.** The live key pays for reviews on the first consumer. The eval key pays for evals and experiments. A third key, the public-review key, sits in the eval budget's organisation in a workspace of its own with a small limit (about $15 a month), and pays for reviews on this public repository.
- **Two stops per key.** Each key draws on a $100 monthly credit with no overflow and no automatic reload; the credit running out is the first stop. A spend limit on a dedicated workspace for each key is the backstop.
- **API keys only.** The service never uses the subscription login the coding agents use, so it never competes with them for usage limits.
- **Where keys live.** The live key exists only as a GitHub environment secret on the consumer, the public-review key only as one on this repository. The eval key sits in a keychain item on the developer's machine that only the eval command reads, never in a shell profile, where it would bill the coding agents' headless runs.
- **What starts a model run.** A ready pull request or a re-review after new commits, each one round, at most three (0008). A merge that resolves a conflict is re-reviewed but is not a round. Handled by script, with no model call: a clean merge of main (the verdict carries forward), a docs-only change, and a commit that already has a verdict.
- **Cost cuts.** Generated paths are excluded, each run has a read budget, and the reviewer starts only after the coding agent's in-session pre-flight passes.
- **The model is chosen by the eval:** the cheapest one that meets the bar in 0008. Only Sonnet 5.5 and Haiku 5.5 fit the live budget; if neither meets the bar, the reviewer stays in shadow.
- **Per run:** a turn limit and a $0.75 cap. The SDK's cap is a client-side estimate that can overshoot; the credit and workspace limit are the real stops.
- **Alerts and degrade.** The owner is alerted at 50% and 80% of each key and for every missing verdict, through the consumer's "needs the owner" signal. At 80% of the live key the service keeps a reserve: only first reviews and runs the owner starts; no automatic re-reviews until the budget resets or the owner waives.
- **Run records.** Every triggered run writes a record from a `finally` step, whatever its outcome: model, prompt and SDK version, tokens, cost, duration, findings and verdict, in the check's own output on the pull request. Cost is recomputed from tokens with the service's own price table; runs not priced at list are flagged. A report command adds the records up through GitHub's API. No database until a server exists.
- **Reconciliation.** A scheduled job compares triggers with check runs, and the ledger with the provider's usage figures.

## Alternatives rejected
- **One shared budget.** An eval run could block a live review.
- **Public-repo reviews on the live key.** Public traffic could drain the budget that gates the consumer.
- **The subscription login on the runner.** Shares limits with the coding agents, and the terms for server use are unclear.
- **Overflow to paid usage.** The cost would no longer be bounded.
- **A limit on the default workspace.** It may not count or stop all usage.
- **Opus 5.5 as the live model.** At about $0.65 a review, even the earlier estimate of 250 reviews a month costs about $160.
- **The SDK's cost estimate as the ledger.** Its price table can drift, and runs that crash before posting would be missing.
- **An Admin key in CI.** Too much reach for a job that runs on pull requests.
- **A database for records.** Needs a server (0004).

## Consequences
- The errors at the stops are documented, and each is a "cannot run" case in 0008: credit exhausted ("Your credit balance is too low"), workspace limit (HTTP 400, "You have reached your specified workspace API usage limits"), tier cap (HTTP 429, `enforced_spend_limit_reached`).
- A stop lasts until the later of the credit refresh, on the plan's billing date, and the workspace reset, on the 1st.
- Month-to-date spend can be read through the Usage and Cost API with an Admin key on the developer's machine. To verify with one call: whether credit-funded spend shows there.
- Public reviews draw on the eval budget, capped by their own workspace limit, which leaves less for sweeps; 0010 sets the budget per sweep.
