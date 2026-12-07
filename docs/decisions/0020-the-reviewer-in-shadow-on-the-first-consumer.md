# 0020 The reviewer in shadow on the first consumer, as built

- Status: decided; the as-built parts are added as they land (the spike now; the code, the consumer's side and the trial later)
- Date: 2026-12-07

## Context
0012 step 4: a way for the first consumer's coding agents to open pull requests, and the reviewer in shadow there. On this repository the shadow check mostly answers "protected" (0019), so real verdicts, and the marked must-fix findings that step 6 needs (0008), can only come from the consumer.

The first consumer is a private repository of a personal account on GitHub Pro, and it had never had a pull request. Its coding agents land work through a merge step: it merges main into the branch, pushes the branch, waits for CI on that commit, then fast-forwards main (0005). It has about 20 such merges on an active day, up to 42. Its self-hosted runners refuse every pull-request job, so the review runs on hosted runners (0004).

## Decision
1. **The merge step opens the pull request,** right after it pushes the branch and while it holds its own lock. So one review runs per merge, almost always on the commit that lands. The body names the issue without a closing keyword (`Issue #N`). A retried merge removes and re-adds `re-review` instead of opening a second pull request. A failure to open one is reported and never fails the merge.
2. **Every pull request is reviewed,** within 30 model runs a day and $0.75 a run. The model key's own workspace has a $100 limit and no auto-reload, and that limit is the hard stop (0009).
3. **The reviewer reaches the consumer as a reusable workflow,** `reviewer.yml` (`on: workflow_call`), pinned by full SHA, as 0004 decided.
4. **A spike on a new private scratch repository came first.** Nothing touches the consumer until it passes. Results below.
5. **A kill switch.** A repository variable on the consumer turns the caller off. It is created `off`, because an unset variable means on, and the trial turns it on.
6. **A stated limit.** On the first consumer the coding agents act with the owner's GitHub login, and the merge step moves main with it. So anything an agent can land on main can reach the key in `review-model`; the consumer's protected paths are enforced by its own scripts, not by GitHub. The key's $100 limit bounds the damage. A separate identity for the agents is milestone 1b (0012).

**The spike, 7 December 2026.** Venue: a new private scratch repository of a personal account on GitHub Pro, with `review-model` and `review-post` admitting only main, admin bypass off, and a throwaway app with Checks write. Its `pull_request_target` workflow called a draft `reviewer.yml` on a throwaway branch of this repository, pinned by SHA, as the owner. The API key was made up: the API refused every run before any token, so each run cost nothing and used no round.

| Test | Result |
|---|---|
| A private repository's `pull_request_target` workflow calls this public repository's workflow pinned by SHA | Runs |
| Job names | `<caller job id> / <callee job name>`, such as `review / review: model`. The run is listed under the caller's workflow file, and its `referenced_workflows` lists the callee's path and SHA |
| A called job that names an environment reads its secret | Only when the caller passes the secret by name. Passing nothing leaves it empty, whether or not the callee declares it |
| A branch's `pull_request` and `on: push` jobs that name either environment | Refused before any step, with no runner (also in 0005's table) |
| The called workflow's own SHA | `job.workflow_sha` (with `job.workflow_repository`, `job.workflow_ref` and `job.workflow_file_path`); `github.workflow_sha` is the caller's |
| The pull request's head in a full-history checkout without credentials | Already there for a branch of the same repository. A fetch by SHA without credentials fails on a private repository; one with a one-off header works and leaves no credential in `.git/config` |
| uv with a hostile `.python-version` and `pyproject.toml` in the consumer's checkout | Ignored in every form tried; this repository's environment and Python ran. A hostile `uv.toml` was not exercised |
| Main fast-forwarded to the head 5 s after the pull request opened | The job saw the event's base as `GITHUB_SHA` and the payload's "open", reviewed base...head and posted its check on the head (also in 0005's table) |
| The fast-forward push | Marks the pull request merged; `Issue #N` stays open; the branch is kept (0005's table) |
| The guarded concurrency group of 0019, in the caller and then in the callee | Both hold: a `re-review` sent during a review waits for it, and another label, which the guards skip, gets a group of its own and does not cancel the waiting review |
| `re-review` on an open pull request, then on a merged one | A full run; every job skipped |
| The app's token posts the check; the raw record is deleted on a private repository | Both |
| A repository Actions policy (`pull_request_target`, owner only, for the caller's file) | Accepted on a private repository under Pro, and the owner's run still passes. Whether it refuses another event or actor there was not tested |

The spike also showed that admin bypass on an environment of a private Pro repository was on by default, and the owner found no checkbox for it on the settings page. It was turned off through the API (`can_admins_bypass: false`).

**What this settles for the reusable workflow:**
- It checks out this repository's code at `job.workflow_sha`; no SHA input is needed.
- The caller passes the API key and the app's two secrets by name. 0004's "passed by name, never inherited" is also what makes environment secrets reach a called job.
- The guarded concurrency group lives in `reviewer.yml`, in tested code; the caller has none.
- The gate counts `<caller job id> / review: model` and reads runs of the caller's workflow file.
- The model job checks out the consumer into a subfolder as data and runs this repository's code from its own folder.

**Still to be recorded here:** the code (caps as parameters, the issue fetcher, the screening profile for private repositories, the empty-diff guard), `reviewer.yml` as built and its pin, the consumer's side in general terms, billed minutes per review, and the trial.

## Alternatives rejected
- **Opening the pull request at the coding agent's first push.** The verdict comes earlier, but the merge step later merges main in, so the commit that lands usually differs from the reviewed one.
- **A daily cap of 10.** The cap this repository uses. About half the pull requests of a busy day would get `cannot_run: daily_cap` and no verdict.
- **Review only when the owner labels.** The cheapest, but the evidence for step 6 would build slowly.
- **A copied workflow in the consumer.** Fewer platform unknowns, but two copies to keep in step.
- **The spike on the consumer itself.** Faster, but every failed experiment would run beside its live workflows and runners.

## Consequences
- The consumer gets its own reviewer app, its own environments and its own key, set up by the owner (0006).
- Billed minutes come out of the consumer's included pool (0004); the pause point is set after the trial's first real reviews.
- Until 1b, a verdict on the consumer is evidence only: nothing reads it, and a non-pass verdict on a commit that already landed changes nothing.
