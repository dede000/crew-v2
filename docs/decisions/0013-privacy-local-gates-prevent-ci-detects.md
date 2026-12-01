# 0013 Privacy: local gates prevent, CI detects

- Status: decided
- Date: 2026-12-01

## Context
0011 puts a privacy check before each commit and in CI. On a public repository, a pushed commit or a posted pull request text is visible the moment it arrives, so a CI check can only report a leak, not stop it. An edited pull request body can keep the old text in its edit history. Before this record, pull request text had no check before it was posted, and the git hooks ran only in a copy where they had been switched on.

## Decision
1. The local steps are the gate; CI is the alarm. The README says so.
2. Pull request text is posted only through `scripts/pr.py`, which checks the title, body, branch name and the branch's commits, and refuses an unpushed branch, so the pre-push hook has seen the commits.
3. Outside CI, the test suite fails while the hooks are off in that copy.
4. Coding sessions in this repository use `pr.py` and never `--no-verify` (`CLAUDE.md`).
5. The private terms are a secret of the `privacy-main` environment, which GitHub releases only to runs on `main`. Pull request CI uses the generic rules only, and the full-history scan with the terms runs after each push to `main`, from workflow code that has been merged. A repository-wide secret would reach any branch's workflow, which could print it into the public logs; this is the reason 0011 gives for the review key.

## Alternatives rejected
- **Relying on CI.** It reports after publication.
- **A server-side gate.** GitHub.com runs no custom pre-receive hooks, and a personal account's push protection covers known secret formats, not a private term list.
- **The terms as a repository secret in pull request CI.** A branch that edits any workflow could read and print them, publishing every term at once. Leaving them out of the privacy job alone would not help, since the branch can add them back.
- **A stated limit instead.** One careless branch would undo the whole list.
- **Installing the hooks automatically.** Git has no supported way for a clone to switch on its own hooks; a failing test is the nearest nudge.

## Consequences
- `gh pr create`, `gh pr edit` and `--no-verify` still bypass the gate. That is a stated limit.
- A leak found by CI needs the cleanup in the README, and is treated as already copied.
- A private term that gets past the local gates is reported only after the merge, by the scan on `main`.
- Tested on 1 December 2026 with a throwaway branch workflow: a job naming the environment was refused by its protection rules, and a job without it read no `PRIVACY_TERMS` secret.
- If the enforcement spike (0012 step 3) shows that `pull_request_target` runs here, pull request CI can use the terms again: the workflow and scanner then come from `main` and only read the branch's commits.
