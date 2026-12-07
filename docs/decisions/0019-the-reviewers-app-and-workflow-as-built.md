# 0019 The reviewer's app and workflow as built

- Status: decided
- Date: 2026-12-03
- Amended: 2026-12-07, when step 4 decided the consumer's caps and started its shadow run (0020)

## Context
0012 step 3 puts the reviewer in shadow on this repository's own pull requests: its real verdict, posted by its own app under the final check name, with nothing requiring it yet (0008). The enforcement spike settled the trigger and the policies (0005's table, 0018). This record says what was built and what the public check output holds.

## Decision
**The app.** `crew-v2-reviewer`, installed on this repository only, with Checks write and Metadata read, and no webhook. Its private key and Client ID are secrets of the `review-post` environment.

**The trigger.** `.github/workflows/review.yml` runs on `pull_request_target` (`opened`, `ready_for_review`, `labeled`), so GitHub runs the base branch's copy of the file, and every job requires the base to be main. Two enforced repository Actions policies (0018) allow `pull_request_target` for that file and the owner only, and every other event for every other file. A re-review is asked for by adding the `re-review` label; to ask again, the owner removes it and adds it again. New commits alone start nothing.

**The environments.** `review-model` holds the API key and `review-post` holds the app's Client ID and key. Each admits only main, with admin bypass off. A branch's `pull_request` or `push` job that names them is refused before any step runs (0005's table).

**Three jobs,** with `permissions: {}` at the top and only the permissions each job needs:
1. **`review: gate`:** no environment and no secret. Its token reads checks, Actions runs and the pull request. It decides `review`, `skip` or `capped`.
2. **`review: model`:** `review-model` and `contents: read`.
   - It checks out main with full history and no persisted credentials, and fetches the pull request's head by SHA, as data.
   - It runs `crew-v2 review` on `$GITHUB_SHA...head` with Sonnet 5.5 and the $0.75 run cap. The base is main now, so the config and instructions are main's.
   - The job starts with an empty record. Exit code 1 with a written record is a verdict, not a failure, so the job stays green; exit 1 without one (a crash) fails the job. The record is uploaded as an artifact named for the model job's attempt (`review-record-<attempt>`), and the posting job downloads the one its model job wrote, so an earlier attempt's record is never posted for a later one; an attempt that dies early leaves an empty record (posted as `crashed: no_record`). Artifacts on a public repository can be downloaded by any signed-in user, so the posting job deletes every raw record of the run once the check is posted, and whenever the screen did not pass the record clean, even if the post failed or never ran (it holds `actions: write` for that alone). A record nobody screened is not left downloadable: when the download fails or no app token can be made, the record is deleted and the verdict is lost, so the label must be added again, which uses a round (the owner's choice: privacy before the round). Only a record the screen passed clean is kept after a failed post, for its day, so re-running the posting job posts it without a new model run; an artifact is kept one day at most if the posting job never runs. After a successful post a re-run of the posting job finds no record, and posts nothing over the verdict already on the head.
3. **`review: post`:** `review-post` and `contents: read`.
   - It downloads the record and mints an installation token for this repository with Checks write only.
   - It checks the record, then posts the check.

**Guards on every job.** The base is main (a pull request into another branch would run that branch's copy), the head repository is this one (no forks), the actor and the triggering actor are the owner, the pull request is open and not a draft, and a `labeled` event counts only for `re-review`. Event text reaches scripts only through `env`, never as an expression inside `run:`. No cache is used anywhere. Every action is pinned by full SHA, and the repository requires SHA pinning.

**The caps,** decided by `crew-v2 gate` from the API, in this order:
1. **Skip:** the head already has a verdict from the app (pass, fail, protected or incomplete). Nothing is posted. A `cannot_run` or `crashed` check is not a verdict, so the label can retry it.
2. **Round cap:** three model runs on the pull request's current commits (read newest first, stopping at the cap, to spend few API calls), counted by workflow run and model attempt, so a check posted again by a re-run of the posting job is not a second round, and a re-run that calls the model again is. A model job whose record is missing or unusable still counts as a model run, unless its review step never ran (checkout, `uv sync` or the fetch failed first). A model run whose check never posts is not counted here; the daily cap, which counts model jobs, still bounds it.
3. **Daily cap:** ten model jobs of this workflow started today (UTC) or running now, counted over every attempt of the runs created since yesterday. A queued job is not counted, since its gate may yet skip it; that is the same small race as two labels at once. A finished model job counts only if its step "The model was called" ran, and one with no steps never got a runner: a run whose setup failed before the review step, that the API refused before any token, or that ended as protected, too large or with nothing to review, costs nothing and uses no daily run. A run whose every job was skipped (another label, a draft) on its first attempt is not read at all; a skipped re-run is read job by job, since an earlier attempt may have called the model.

A capped run posts `cannot_run`: `round_cap` says the pull request goes to the owner; `daily_cap` says the label can try again the next day (UTC). One run per pull request is in flight at a time (a `concurrency` group that never cancels a paid run). GitHub replaces a pending run in a group when a newer one joins, so an event the guards will skip (a fork, another actor, a closed pull request, a draft, another label) gets a group of its own and cannot drop a pending review.

**Re-runs.** Every model run passes a gate of its own attempt, so GitHub's re-run buttons cannot get round the caps:

- *Re-run all jobs* runs the gate again; it counts as a new round when the model runs.
- *Re-run failed jobs* keeps the earlier attempt's gate, so the model job does not run and the check says `cannot_run: stale_gate` (re-run all jobs, or add the label again).
- Re-running only the posting job after a failed post posts the kept record and uses no round.
- A model job that ran no step (cancelled while queued, no runner) reads no record, since the artifact can only hold an earlier attempt's, and posts `crashed: no_record` without a model run.
- Every job also requires `github.triggering_actor` to be the owner: a re-run keeps the first run's `github.actor`, so without it a collaborator could re-run the owner's run.
- A re-run of a run created before today is refused as `cannot_run: old_run`, because a re-run keeps its run's creation date and would escape the daily count; the label starts a fresh run.
- When the gate cannot read GitHub, or a list runs past ten pages, the check says `cannot_run: gate_error`.
- The gate walks at most 100 of a pull request's commits, one API call each, newest first (GitHub lists at most 250, the oldest): a pull request with 100 commits or more posts `cannot_run: too_many_commits` and goes to the owner.
- A re-run that cannot review (`stale_gate`, `no_record`, any `cannot_run` or `crashed`) posts nothing when the head already has a verdict, so it cannot put a newer failing check over a verdict that the gate would then never replace. These three reasons do not hand the pull request to the owner: the label tries again.

**A record is a verdict only with a review behind it.** A pass or fail needs a model run and output that passes the schema; the one pass without a model run is "no reviewable changes" with nothing else in it. A protected outcome names its paths and has no model run. A non-finite cost is refused, so is a whole number above 2^53 (it would overflow a float), and `findings` must be a list on every outcome. A record from a model job that ran counts as a model run unless its outcome is one that never calls the model (protected, no reviewable changes, too large, no API key, conflicting credentials), a `cannot_run` the API refused before any token (one of its refusal reasons, no tokens, both the recomputed cost and the SDK's own figure known and $0, and no served model but the CLI's stand-in reply: a bad key, a rate limit, an overload), or a crash, which records itself whether it came before the model call; the daily count reads the same flag. The model job trims every list to the 500 items the posting job accepts, with a note of how many it left out. Records are version 2 (the 2026-12-02 eval records are version 1), and the posting job accepts only version 2.

**The check.** It is named `crew-v2 review` and sits on the head SHA. Only `pass` is a success; `fail`, `protected`, `incomplete`, `cannot_run` and `crashed` are failures, never neutral (0008). Its `external_id`, `crew-v2:<outcome>:<model|nomodel>:<workflow run id>:<model attempt>`, marks the outcome, whether the model ran and which model run it was; the gate reads it.

**What the public check holds:**
- the verdict and reason;
- the model's summary and its view of "done when";
- a table of findings, with annotations on their lines (at most 50);
- the cost, and the model, prompt, SDK and CLI versions;
- the run record as JSON, within GitHub's 65,535 characters.

Records carry paths relative to the checkout: the reviewer rewrites the runner's temporary paths at the source, also after a crash, and a path that resolves outside the checkout is recorded only as `<outside the checkout>`. The model job strips its own API key from the record, including a start of it of at least 20 characters cut off by a length cap (shorter ones are mostly the prefix every key shares). An absolute, `~` or `..` Glob pattern is recorded as `<outside the checkout>`, and a path the CLI would expand to a home directory (`~`, `~/…`, `~user/…`) is refused and recorded the same way; a file name such as `~notes.md` is read as usual. A Grep regex is search text, not a target, so it is not published; the call is recorded by its path or glob, or as `.`. A cut-off key marked with "…" is redacted too. The check's JSON escapes every backtick, so nothing in a record can close its code fence. A run that stops before the head resolves still names the head it was asked for, so its real reason is posted.

**Before posting,** the posting job treats the record as untrusted (0007):
- **It checks the record.** Every field is checked for type and length. The record must be for the head commit. The findings must pass the schema again, and the verdict must match them. Any problem posts `crashed`.
- **It screens the output.** The privacy script's generic rules run over everything the check would publish, and over the record's own text before any escaping or cutting (the summary writes `@` as an entity GitHub renders back): e-mail addresses, secret shapes, IP addresses and local hostnames. So do a rule for local file paths and exact matches of the job's own token and Client ID.
- **On a hit,** the verdict and conclusion are posted with the text withheld, and the text is not kept: the raw record is deleted with the artifact. Table cells escape Markdown punctuation (links, images, emphasis), break bare `scheme://` and `www.` links and `@` mentions with a zero-width space (GitHub decodes `&#64;` before it looks for mentions), then escape `&`, and the screen also reads each text as a reader sees it (entities decoded, format characters such as zero-width spaces, word joiners and soft hyphens removed), so neither `&#64;` nor the mention break can hide an address. Unix home and temp roots are matched as cased, so a route such as `/users/:id` is not taken for a path.

The app's private key is passed only to the token action, never to a step that reads the record.

**The issue.** On this repository the pull request's title and body stand in for the linked issue; the GitHub issue fetcher waits for step 4.

## Alternatives rejected
- **A job named `crew-v2 review`.** It would collide with the check that step 6 pins to the app.
- **The private key in the posting step's environment,** for an exact-match check. A step that reads untrusted data would then hold a long-lived key rather than a short-lived token. The model job never holds the key, so a record cannot carry it.
- **Rounds counted over every run for the pull request number.** A rebase would use up a round, against 0018.
- **`github.event.pull_request.base.sha` as the base.** It can be older than main, so the config would come from an old commit.
- **A review on every push.** 0008 runs on ready and on the re-review signal only.

## Consequences
- The pull request that adds `review.yml` is not reviewed by it: `pull_request_target` runs main's copy.
- A rebase replaces the pull request's commits, so the round count starts again. Only the owner can start a run here, and the daily cap bounds the cost. The consumer's caps were decided in step 4, not in milestone 1b as first written: 30 model runs a day and $0.75 a run (0020).
- Pull requests labelled at the same moment can each pass the daily cap, so a busy minute can cost a few extra runs. Only the owner starts runs here, and a repository-wide lock would make every review wait for the others.
- A finding that names a local path or an address withholds that check's text, by design.
- `uv.lock` is protected, not excluded: it decides what every workflow installs, the review jobs included, so a lockfile change needs the owner's push.
- The reviewer's own code (`src/crew_v2/**`), `pyproject.toml`, `.python-version`, `.python-versions`, `uv.toml` and all of `scripts/` are protected: the review jobs run them from main, `cli.py` imports the evals package at start-up, `.python-version` picks every job's interpreter, `uv.toml` sets uv's package index, Python mirror and version, and the posting job puts `scripts/` on the import path ahead of the standard library, so a change to any of it changes what the trusted jobs do. The reviewer therefore never reviews itself; the owner reviews those changes.
- Most of this repository is protected, so most of its own pull requests come back "protected" without a model call; the model reviews mainly docs, tests and eval data here. The shadow run on crew-v2 therefore tests the plumbing (gate, caps, posting, screening, deletion) more than the quality of verdicts, which has to come from the evals and from the consumer's shadow run. That run starts in step 4, not in milestone 1b as first written (0020).
- Nothing requires the check until step 6 (0012).

## Trial
On 2026-12-03, a one-line docs pull request (#10):
- **Opened:** `cannot_run: api_error`. The stored API key was the Console's shortened display (72 characters ending in an ellipsis), so the API refused it before any model turn; cost $0. The rest held: one `crew-v2 review` check from `crew-v2-reviewer`, no path or secret in it, and the raw record deleted after posting.
- **The `re-review` label,** after the owner stored the full key: `pass`, $0.028, 6 turns, about 10 s in the model. The run took about 1 min 50 s (gate 14 s, model 27 s, post 53 s); a public repository is billed no minutes. The pass replaced the `cannot_run` as the check GitHub shows.
- **Nothing ran when it should not:** another label skipped every job; `re-review` again on the passed head made the gate skip, with no new check; on a draft every job was skipped; marking it ready again made the gate skip.
- **Changed after the trial:** a run the API refuses before any token now uses no round and no daily run, so the label can retry a bad key, a rate limit or an overload for nothing.
