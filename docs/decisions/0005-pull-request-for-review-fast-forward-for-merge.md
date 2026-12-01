# 0005 Pull request for review, fast-forward for merge

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
V1 merges by pushing a branch, running CI on that exact commit, and fast-forward pushing the same commit to main. No rule on the server enforces this. GitHub's own merge methods (merge commit, squash, rebase) each produce a new commit, so none keeps "the commit that was tested is the commit that lands".

That holds for CI only. When main has moved, the merge step merges main into the branch, so V1's review covers an ancestor of what lands: 63% of coding-agent merges, measured on the first consumer. GitHub requires checks to pass "on the latest commit SHA", so those pushes would be refused.

About 4 in 10 pushes to main do not come from a coding agent's merge, measured on the first consumer.

Tested on a scratch private repository of a personal account on 1 December 2026, pushing as the owner:

| Test | Result |
|---|---|
| Ruleset requiring a status check on main | Works, and binds the owner |
| Fast-forward push of a commit without the check | Rejected |
| The same push once the check passed on that commit | Accepted |
| Pull request whose head commit is fast-forward pushed to main | Marked merged, same commit SHA |
| Check pinned to one app, status then set with the owner's token | Rejected |
| Check produced by a workflow job on that commit | Accepted |

All six pushed as the owner, on one commit, with no merge of main. Still to test in the enforcement spike (0012), results added here: reading checks with the coding agents' token, a merge of main before the push, admin bypass through a fine-grained token, duplicate check names, a workflow-file push without the Workflows permission, closing keywords on a fast-forward-merged pull request.

## Decision
1. The coding agent opens a pull request for its branch. The pull request is the review surface.
2. The reviewer runs on the head commit and reports a check.
3. The existing merge step fast-forward pushes that exact commit.
4. Rulesets on main require the review check and CI on that commit, whoever pushes.
5. **Carry-forward.** When main is merged into a reviewed branch cleanly (a merge-tree test, as in V1), the trusted workflow posts the review pass on the new commit: no model call, no round. A merge whose conflicts were resolved by hand gets a real re-review, which is not one of the three rounds (0008).
6. **Pushes not from coding agents.** Docs-only diffs get a deterministic pass from the app, with no model. The agent that writes docs and plans gets a small branch-then-fast-forward step. The owner's pushes to protected paths go through a pull request. All count in the review volume (0009).
7. **One required CI context.** The consumer's CI is required through one uniquely named summary job that always reports. The deploy-trigger and runner-hook changes are planned with it.
8. **Separate rulesets.** One requires CI, another the review check, so the reviewer can be switched off alone. On the first consumer the CI-only ruleset turns on at the start of milestone 1b; the review ruleset follows within 1b (0012).

## Alternatives rejected
- **GitHub's merge button.** Loses the exact-commit property.
- **A merge queue.** GitHub: "Pull request merge queues are available in any public repository owned by an organization, or in private repositories owned by organizations using GitHub Enterprise Cloud." The first consumer is a private repository of a personal account.
- **Client-side gates only.** Whoever holds the token can skip them.
- **A model re-review of every merge of main.** A run and a round for no new code.
- **The emergency waiver as the only path for other pushes.** About 4 in 10 pushes would need it.
- **The existing path-filtered workflows as required checks.** A skipped workflow leaves a required check pending, and job names repeat.
- **One ruleset for review and CI.** The reviewer could not be switched off without dropping CI.
- **The CI-only ruleset during milestone 1a.** It needs the CI restructure, which is consumer-side owner work planned in 1b.

## Consequences
- Coding agents need a way to open pull requests. On the first consumer that and the reviewer in shadow are milestone 1a; items 5 to 8 are milestone 1b (0012).
- The rulesets bind the owner too, so a recorded waiver exists for emergencies (0008). It carries across a clean merge of main.
- The pull request closes itself as merged; no merge button is used.
- The consumer's merge step waits for the review check on the final commit and reports a ruleset refusal as such, not as a moved main.
- The deploy trigger and the runner hook on the production machine are owner-only, so the owner makes those changes.
- Once CI is required, docs-only pushes need the self-hosted runner on the developer's machine awake too.
