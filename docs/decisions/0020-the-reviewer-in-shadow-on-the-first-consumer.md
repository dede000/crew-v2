# 0020 The reviewer in shadow on the first consumer, as built

- Status: decided; the as-built parts are added as they land (the spike, the code, `reviewer.yml` and its pin so far; the consumer's side and the trial later)
- Date: 2026-12-07
- Amended: 2026-12-07, the switch became opt-in (decision 5) before the consumer used it

## Context
0012 step 4: a way for the first consumer's coding agents to open pull requests, and the reviewer in shadow there. On this repository the shadow check mostly answers "protected" (0019), so real verdicts, and the marked must-fix findings that step 6 needs (0008), can only come from the consumer.

The first consumer is a private repository of a personal account on GitHub Pro, and it had never had a pull request. Its coding agents land work through a merge step: it merges main into the branch, pushes the branch, waits for CI on that commit, then fast-forwards main (0005). It has about 20 such merges on an active day, up to 42. Its self-hosted runners refuse every pull-request job, so the review runs on hosted runners (0004).

## Decision
1. **The merge step opens the pull request,** right after it pushes the branch and while it holds its own lock. So one review runs per merge, almost always on the commit that lands. The body names the issue without a closing keyword (`Issue #N`). A retried merge removes and re-adds `re-review` instead of opening a second pull request. A failure to open one is reported and never fails the merge.
2. **Every pull request is reviewed,** within 30 model runs a day and $0.75 a run. The model key's own workspace has a $100 limit and no auto-reload, and that limit is the hard stop (0009).
3. **The reviewer reaches the consumer as a reusable workflow,** `reviewer.yml` (`on: workflow_call`), pinned by full SHA, as 0004 decided.
4. **A spike on a new private scratch repository came first.** Nothing touches the consumer until it passes. Results below.
5. **An opt-in switch.** A repository variable on the consumer turns the caller on: the review runs only while it is `on` (GitHub compares without case, so `ON` counts too), and an unset or other value means off. The trial sets it to `on`, and setting it to anything else pauses the review.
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
| Billed minutes per review, from the billing usage | 3 on a refused run: one per job (gate, model, post), each rounded up to a whole minute. The spike's extra probe job made it 4. Refused and skipped runs billed nothing. A floor: a real review's model job runs longer |

The spike also showed that admin bypass on an environment of a private Pro repository was on by default, and the owner found no checkbox for it on the settings page. It was turned off through the API (`can_admins_bypass: false`).

**What this settles for the reusable workflow:**
- It checks out this repository's code at `job.workflow_sha`; no SHA input is needed.
- The caller passes the API key and the app's two secrets by name. 0004's "passed by name, never inherited" is also what makes environment secrets reach a called job.
- The guarded concurrency group lives in `reviewer.yml`, in tested code; the caller has none.
- The gate counts `<caller job id> / review: model` and reads runs of the caller's workflow file.
- The model job checks out the consumer into a subfolder as data and runs this repository's code from its own folder.

**The code, as built (step 4, part B1).** Nothing here changes `review.yml`'s shape; `reviewer.yml` passes the consumer's values.
- **Caps as parameters.** `crew-v2 gate` takes `--max-rounds`, `--max-daily` and `--workflow-file`, and `post-check` takes the same caps, so a capped check states the caps that applied. The defaults stay this repository's: 3 rounds, 10 runs a day, `review.yml`. The gate counts a model job named `review: model` or `<caller job id> / review: model`, and reads the runs of the named workflow file.
- **One rule for both caps.** The model job's "the model was called" mark, which the daily count reads, comes from `crew-v2 record-called`. It reads the record with the posting job's own rule, the one the round count uses: a record that fails the checks counts as a model run, unless the review step never ran. Before, the mark read the record's `model_called` field as written, so a record could count for one cap and not the other.
- **The linked issue.** `crew-v2 fetch-issue` takes the issue number from the branch name with a pattern the workflow passes; the default, `^[A-Za-z0-9_-]+/([0-9]+)-`, names no consumer. It reads the issue from the same repository, refuses a pull request and keeps at most 20,000 characters. Any failure (no number, a bad pattern, an API error, no token) writes an empty file, which the model reads as "no issue". A transferred issue, which GitHub answers with a redirect to its new repository, is not read. Every `</issue` in the text is escaped, in any case or spacing, after entities are decoded, look-alike brackets folded and invisible characters removed, so the text cannot end its own quote.
- **A head that main already holds.** `review --diff-base` names the pull request's base. Config and instructions are read from `--base` (main). When main already holds the head, main's config is the change's own, so the diff is taken against `--diff-base` and the config and instructions are read there too, with every gate applied. The diff base must be on main and must not hold the head. Otherwise the run ends `cannot_run: head_in_base` with no model call, never "no reviewable changes".
- **A screening profile for private repositories.** `post-check --screen private` drops the e-mail, IP address and hostname rules, which would withhold most verdicts on a private repository. Secret shapes, the job's own credentials and local paths still withhold. The profile applies only when the event GitHub wrote for the run says the repository is private and names the same repository; otherwise the check is screened strictly, and the log says so.
- **The issue artifact** is deleted with the raw record.

**The reusable workflow, as built (step 4, part B2).** `.github/workflows/reviewer.yml` (`on: workflow_call`) runs `review.yml`'s three jobs for a caller. `tests/test_review_workflow.py` checks both files for the same properties, and a parity test holds them in step, with a short list of the differences allowed. `docs/caller/review.yml` is the reference caller.
- **This repository's code at the pin.** Every job checks out this repository into `crew-v2/` at `job.workflow_sha` from `job.workflow_repository`. Before uv runs, a step checks that the checkout is that 40-character SHA: an empty value would check out the default branch instead. uv runs only from `crew-v2/`.
- **The gate and posting jobs never check out the caller.** So none of the caller's code runs beside the gate's token or the app's key, and the screen's rules come from this repository's `scripts/`. The model job checks the caller out into `target/`, as data, with full history and no credentials. Fetching the head by SHA with a one-off header is only the fallback, and the job fails if a credential is left in `.git/config`. The key is in the review step's environment only.
- **Inputs:** the app's slug (required), the model, the budget per run, the round and daily caps, the issue pattern and the screening profile. The defaults are this repository's own: Sonnet 5.5, $0.75, 3 rounds, 10 runs a day, the generic pattern and the strict profile. Inputs reach scripts only through env. The gate and the posting job get the same caps. The gate job refuses a screening profile other than these two before it decides, so a bad value costs no model run.
- **The workflow file the gate counts is not an input,** as planned. The gate takes it from `GITHUB_WORKFLOW_REF`, which in a called workflow names the caller's file (seen in the spike). So a caller cannot name the wrong file and make the daily count read 0.
- **One more guard.** Each job, and the concurrency group, also requires the event to be `pull_request_target`. `review.yml`'s trigger guarantees that; a called workflow's does not. A branch's `pull_request` workflow that called it would otherwise pass every other guard where the coding agents act with the owner's login, though the environments would still refuse its model and posting jobs.
- **The linked issue.** Only on a "review" decision, the gate job (with `issues: read`) runs `fetch-issue` on the head branch and hands the text to the model job as an artifact kept for a day. The posting job deletes it with the record. The issue is read whoever opened it; on a private repository only people with access can open one, and on a public one a stranger's issue text would reach the reviewer as data. Neither step can cost the review. When there is no issue (a branch name without a number, or any failure), the model reads the pull request's own text instead, as with `review.yml`. A clean record whose post failed is kept for its day so the posting job can be re-run, and its issue stays with it.
- **The concurrency group** is `review.yml`'s, named `reviewer-`; the caller has none.
- **The reference caller** runs on `pull_request_target` with `permissions: {}`. Its one job's condition is the opt-in switch (`vars.CREW_V2_REVIEW == 'on'`) plus the guards. Its permissions are the union of the called jobs' (contents, checks and pull requests read, actions write, issues read), since a called job cannot exceed them. It passes the three secrets by name, never `inherit`, and its inputs are 30 runs a day, $0.75 and the private profile. Its pin names no commit: a consumer pins a commit of main once this is merged.
- actionlint 1.x does not know the `job.workflow_*` properties and flags them.

**The pin, 7 December 2026.** The consumer pins `reviewer.yml` at `b5f324404b1bf05e3ab2e0b0d7f922537aa594d5`, the last commit of part B2 on main. The spike's scratch repository then ran the reference caller at that pin, with its own app's slug, on a new pull request whose branch named an open issue. The key was the made-up one again, so the run cost nothing. All three jobs passed. The run exercised the three things the draft had not: That run used the first switch (`!= 'off'`, with the variable unset); the opt-in switch came after it and runs first in the trial.
- **The pin:** every job checked out this repository at the pin through `job.workflow_sha`, and the pin check passed.
- **Issues through a caller:** the gate job read the issue through the caller's `issues: read` and handed it to the model job, which downloaded it.
- **Number inputs:** the caps reached the commands as 30, 3 and 0.75. The gate counted runs of the caller's file and read "0 of 3 rounds, 0 of 30 today".

The rest behaved as built:
- The review ended `cannot_run: api_error`, so "The model was called" was skipped and the run counted as no daily run.
- The private screen reached the posting job, which posted the check from the scratch app.
- The raw record and the issue were deleted.

**Still to be recorded here:** the consumer's side in general terms, and the trial.

## Alternatives rejected
- **Opening the pull request at the coding agent's first push.** The verdict comes earlier, but the merge step later merges main in, so the commit that lands usually differs from the reviewed one.
- **A daily cap of 10.** The cap this repository uses. About half the pull requests of a busy day would get `cannot_run: daily_cap` and no verdict.
- **Review only when the owner labels.** The cheapest, but the evidence for step 6 would build slowly.
- **A copied workflow in the consumer.** Fewer platform unknowns, but two copies to keep in step.
- **A switch that is on while unset** (`!= 'off'`, as first decided here). It needs no step to turn on, but a caller added before the variable, or a typo in the value, starts spending on the consumer's key at once. The code review of the reference caller found this.
- **The spike on the consumer itself.** Faster, but every failed experiment would run beside its live workflows and runners.

## Consequences
- The consumer gets its own reviewer app, its own environments and its own key, set up by the owner (0006).
- Billed minutes come out of the consumer's included pool (0004); the pause point is set after the trial's first real reviews.
- Until 1b, a verdict on the consumer is evidence only: nothing reads it, and a non-pass verdict on a commit that already landed changes nothing.
