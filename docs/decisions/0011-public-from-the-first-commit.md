# 0011 Public from the first commit

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The first consumer is private, so its reviews prove nothing to an outsider. An earlier project of the owner was planned as public from day one and never reached its first commit.

A public repository leaks through more than its files. The developer's global git identity is not a noreply address, and commit messages and pull request text can carry consumer facts. Anyone can open a pull request here.

## Decision
1. Public from the first commit, in small commits, under the MIT licence.
2. Its own ruleset, CI (lint, types, tests) and pull requests from the start.
3. The reviewer reviews this repository's own pull requests. Those reviews are the public, checkable evidence.
4. The code is written in interactive AI coding sessions. The owner reads every pull request and can explain the SDK core unaided, and the README says plainly who wrote what.
5. A privacy check keeps consumer data and personal details out. It runs before each commit and in CI, and covers file content, commit metadata, messages and pull request text.
6. The core is project-agnostic; everything specific to a consumer lives in that consumer's config.
7. Before the first commit: a repo-local noreply git identity, and GitHub's e-mail privacy setting and its block on pushes that expose an e-mail address turned on. The block is account-wide, so the first consumer's own git identity moves to the noreply form first.
8. The review runs from a default-branch event (`pull_request_target`, or a comment or label event), never from `pull_request`, and only for pull requests from this repository, not forks, with the owner as the actor. The trigger and the Actions event policy are settled in the enforcement spike, before the app first runs (0012 step 3).
9. This repository has its own GitHub App and key, separate from the consumer's. Tokens are minted for this repository only. Its reviews are paid by the public-review key, from the eval budget, never the live key (0009).

## Alternatives rejected
- **Private until it works.** The pattern that stalled the earlier project.
- **Presenting AI-written code as hand-written.** Not true, and it would not survive an interview.
- **Building it for the first consumer only.** Nothing of it could then be shown.
- **The global git identity.** The first commit would publish a personal e-mail address.
- **Triggering the review on `pull_request`.** The workflow then comes from the branch, so letting it read the key gives the key to any branch-edited workflow.
- **One app and key for both repositories.** A key leaked from the public job could forge the consumer's required check, and public reviews would drain the budget that gates the consumer.

## Consequences
- Mistakes are public too.
- Every commit passes a privacy check before it leaves the machine.
- Pull requests from outsiders get no automated review.
- Open, settled in the enforcement spike (0012 step 3): from 2 December 2026 a GitHub default policy blocks `pull_request_target` on public repositories. Whether it applies here, and whether a personal account can change it, decides the trigger.
- The guards get a negative test in the same spike: a fork pull request, a non-owner actor and a branch-defined workflow must all fail to read a key.
