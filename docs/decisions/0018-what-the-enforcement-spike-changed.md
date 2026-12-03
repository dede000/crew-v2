# 0018 What the enforcement spike changed: linear history and two trigger policies

- Status: decided
- Date: 2026-12-03
- Partly supersedes: 0005 item 5 on this repository; 0006's open trigger question and its consequence for merges that bring workflow changes

## Context
The enforcement spike of 0012 step 3 ran on two scratch repositories of a personal account on 3 December 2026. Its results are in 0005's table. Most confirmed the design:
- an environment that admits only main gives its secret to a `pull_request_target` job, whose ref is main, and refuses a branch's `pull_request` job (`refs/pull/N/merge`) and a branch's `on: push` job before any step runs;
- a check pinned to the reviewer's app cannot be satisfied by a same-named workflow job, and the app needs no Commit statuses permission for the pin;
- a job under `pull_request_target` checks out main without persisted credentials, fetches the pull request's head by SHA as data, and the reviewer's export of it works. It took 11 seconds and one billed minute without a model call.

Three results did not match the design:
1. **Merge commits are not checked.** A merge pushed to main needs no check of its own when its parents passed, even when it adds a change of its own, in either merge direction. Under this repository's `pull_request` rule the same merge is accepted as an open pull request's head. Only a merge with a parent that was never checked is rejected. So 0005's carry-forward happens without the reviewer, and a hand-made or altered merge lands unreviewed, which 0005 item 5 and 0008 meant to prevent.
2. **One Actions policy lifts GitHub's default block for every workflow file.** Since 2 December 2026, public repositories block `pull_request_target` unless a policy allows it. A policy that allows the event for one file and one actor let a second, unnamed `pull_request_target` file run too, also for a pull request a bot opened. The actor rule protects only the file it names. A second policy, over every other file, that allows every event except `pull_request_target`, blocked the unnamed file again and left `pull_request` and `push` workflows running. `evaluate` mode is for GitHub Enterprise only.
3. **A merge of main that brings workflow changes needs no owner push.** An app without the Workflows permission could push a merge that carries main's current workflow version. A workflow version not on main was rejected.

## Decision
- **This repository requires linear history on main.** `required_linear_history` was added to the ruleset on 3 December 2026; a merge commit cannot reach main. A branch behind main is rebased, and its rebased head is a new commit that needs its own verdict. That re-review is not one of the three rounds, as with a hand-resolved merge in 0008. Main rarely moves between a review and its merge here, so this costs few runs. Pull requests #2 to #7 were already linear.
- **The first consumer is decided in milestone 1b.** About 63% of its coding-agent merges merge main first (0005), so linear history there would re-review most merges. The choice between linear history, detection after the push and a stated limit goes into 1b's record. Until then the threat model says a merge's own content is not reviewed there.
- **The trigger is `pull_request_target` with two repository Actions policies, both enforced:**
  1. `.github/workflows/review.yml`: the event `pull_request_target`, the owner as the only actor;
  2. every other workflow file: every event except `pull_request_target`.
  The second lists the 35 events GitHub supports today. An event GitHub adds later is blocked for those files until it is listed, which fails closed. 0006's fallback, an owner's comment, is not needed.
- **Merges that bring workflow changes** need an owner push only when they carry a workflow version that is not on main. On this repository the question is moot; for the consumer it goes into 1b.

## Alternatives rejected
- **Detection after the push:** a trusted job on main compares each merge commit with a clean merge of its parents and alerts the owner. Unreviewed code would already be on main.
- **A stated limit only.** Any merge could carry unreviewed changes past a required review.
- **One policy.** It lifts the default block for every file, so any `pull_request_target` workflow that later reached main would run for anyone, fork pull requests included.
- **The app posting a failure on merge commits.** A merge with checked parents is accepted with no check at all, so a push before the post would still land.

## Consequences
- 0005 item 5, carry-forward, is not built for this repository.
- A pull request whose branch is behind main is rebased before its fast-forward push, then reviewed again.
- The reviewer's app needs only Checks write (and Metadata read) for step 6's pin.
- A fine-grained token cannot read check runs, which agrees with 0006: the consumer's merge step learns the verdict by trying the push.
- The spike's public repository, app and token were deleted afterwards; the private scratch repository is kept (0012).
