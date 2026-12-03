# 0006 The reviewer has its own identity

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit
- Partly superseded: 2026-12-03, the open trigger question and the consequence for merges that bring workflow changes, by 0018

## Context
The tests in 0005 showed that a check pinned to "GitHub Actions" can be produced by a workflow file on the branch under review. An agent could therefore pass its own review by editing a workflow. In V1 the coding agents also act with the owner's full token, which can delete any rule.

A design audit found that an environment's branch rule is matched against the run's `GITHUB_REF`, that one app key can mint tokens for every repository the app is on, and that coding agents on the developer's machine can reach the owner's credentials whatever token they hold.

## Decision
- **Its own app.** The reviewer reports through its own GitHub App, and the ruleset accepts the review check only from that app.
- **One app per trust domain.** The public repository and the consumer each have their own app and key. Tokens are minted for the current repository only. Public reviews are paid by the public-review key, from the eval budget (0009). The issue tool cannot reach another repository.
- **Trigger.** `pull_request_target`, plus the re-review signal of 0008, so the workflow and its ref are the default branch's. The key's environment admits only the default branch. The head is checked out by SHA as data: no cache, minimal `GITHUB_TOKEN` permissions.
- **Guards.** No fork pull requests. On the public repository, no actor but the owner.
- **The coding agents' identity.** A GitHub App of their own, on the consumer only, with Contents and Pull requests write; no Administration, Workflows, Actions write, Commit statuses or Environments. It can write to main; the ruleset stops it. The review fails any of their pull requests that touches workflow files. The consumer's merge step learns the verdict by trying the push and reading the rejection. Part of milestone 1b (0012).
- **Threat model.** The review is independent of a careless coding agent, not a hostile one, until the design of 1b chooses between a separate operating-system user for the agents and the runner (tested: an agent's session cannot obtain the owner's token) and stating this limit as permanent.

## Alternatives rejected
- **Pin the check to GitHub Actions.** No setup, but forgeable from a branch.
- **A commit status set with the owner's token.** Forgeable by anything holding that token.
- **Keep the owner's token for coding agents.** The server-side rule would then rest on the same client-side deny rules as before.
- **`pull_request`, with its refs allowed by the environment.** Any branch-edited workflow could read the key.
- **One app for both repositories.** A key leaked from the public job could forge the consumer's check.
- **A machine user for coding agents.** A fine-grained token cannot call the Checks API, and a classic one cannot be limited to one repository.
- **The Workflows permission for coding agents.** An agent could produce the required CI check itself.

## Consequences
- Three one-time app setups; no server is needed.
- A negative test replaces "to verify": a `pull_request` workflow and a branch `on: push` workflow that declare the environment must fail to read the key. It runs in the enforcement spike that opens step 3, before the app first runs (0012).
- Still open, tested in the same spike: whether GitHub's default policy blocking `pull_request_target` on public repositories, enforced from 2 December 2026, can be changed. If not, the public repository uses an owner's comment or label event.
- A merge of main that brings workflow changes needs an owner push: 5 of 143 such merges measured on the first consumer.
- Until the agents' own identity is in place, the independence of the review is incomplete.
