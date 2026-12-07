"""One review run: deterministic gates, then the model, then the verdict in code.

The order is config -> gates -> checkout -> model -> output check -> verdict.
Whatever happens, review() returns a RunRecord; the caller writes it (0009).
"""

from __future__ import annotations

import os
import tempfile
import time
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKError,
    ResultMessage,
    query,
)
from claude_agent_sdk import __version__ as sdk_version
from claude_agent_sdk._cli_version import __cli_version__ as cli_version  # pyright: ignore[reportPrivateUsage]

from crew_v2.reviewer.gates import diff_lines, protected_hits, reviewable
from crew_v2.reviewer.guard import Guard
from crew_v2.reviewer.issue import IssueSource, issue_server
from crew_v2.reviewer.options import DEFAULT_BASE_URL, build_options, conflicting_env
from crew_v2.reviewer.prices import recompute
from crew_v2.reviewer.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_request
from crew_v2.reviewer.record import Outcome, RunRecord, classify_error
from crew_v2.reviewer.schema import SchemaError, parse_review
from crew_v2.reviewer.workspace import (
    base_texts,
    changed_paths,
    diff_text,
    export_tree,
    is_ancestor,
    load_config,
    resolve,
)

DEFAULT_MODEL = "claude-sonnet-5-5"  # provisional: the eval chooses the model (0009)
LIVE_BUDGET_USD = 0.75  # per run, live reviews (0009); evals pass their own cap (0010)


@dataclass(frozen=True)
class ReviewRequest:
    repo: Path
    base: str
    head: str
    api_key: str
    issue: IssueSource
    model: str = DEFAULT_MODEL
    max_budget_usd: float | None = LIVE_BUDGET_USD
    base_url: str = DEFAULT_BASE_URL
    # The pull request's own base, for a head that main already holds (0020).
    diff_base: str = ""


@dataclass
class ModelRun:
    result: ResultMessage | None = None
    error: str = ""
    served: set[str] = field(default_factory=lambda: set[str]())
    largest_prompt: dict[str, int] = field(default_factory=lambda: dict[str, int]())


PROMPT_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


async def run_model(prompt: str, options: ClaudeAgentOptions) -> ModelRun:
    """Drive one query and keep what the record needs.

    Parallel tool calls repeat a message's usage under one message id, so each
    id is counted once (Agent SDK cost-tracking docs).
    """
    run = ModelRun()
    seen: set[str] = set()
    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                run.served.add(message.model)
                usage = message.usage or {}
                if message.message_id and message.message_id not in seen:
                    seen.add(message.message_id)
                    size = sum(int(usage.get(key) or 0) for key in PROMPT_KEYS)
                    run.largest_prompt[message.model] = max(
                        size, run.largest_prompt.get(message.model, 0)
                    )
            elif isinstance(message, ResultMessage):
                run.result = message
    except ClaudeSDKError as error:
        run.error = f"{type(error).__name__}: {error}"[:500]
    return run


async def review(request: ReviewRequest, environ: Mapping[str, str] | None = None) -> RunRecord:
    record = RunRecord(
        run_id=uuid.uuid4().hex,
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        model=request.model,
        prompt_version=PROMPT_VERSION,
        sdk_version=sdk_version,
        cli_version=cli_version,
    )
    started = time.monotonic()
    try:
        await _review(request, record, os.environ if environ is None else environ)
    except Exception as error:
        record.outcome = Outcome.CRASHED
        record.reason = type(error).__name__
        record.error = str(error)[:500]
    finally:
        record.duration_ms = int((time.monotonic() - started) * 1000)
        record.redact(request.api_key)  # before anything writes or posts the record (0007)
        record.trim_lists()
    return record


async def _review(request: ReviewRequest, record: RunRecord, environ: Mapping[str, str]) -> None:
    # The commit asked for, until it resolves: a run that stops early still names it,
    # so the posting job can match the record to the head (0019).
    record.head = request.head
    if not request.api_key:
        record.outcome, record.reason = Outcome.CANNOT_RUN, "no_api_key"
        return
    conflicts = conflicting_env(environ)
    if conflicts:
        record.outcome, record.reason = Outcome.CANNOT_RUN, "conflicting_credentials"
        record.error = ", ".join(conflicts)
        return

    repo = request.repo
    record.base = base = resolve(repo, request.base)
    record.head = head = resolve(repo, request.head)
    diff_from = trusted = base
    if is_ancestor(repo, head, base):
        # Main already holds the head (merged before the run began): base...head
        # is empty, and main's config is the change's own. Diff against the pull
        # request's base, and read the config and texts there: it was on main
        # before the change. Without such a base that still lacks the head there
        # is nothing to review, which is not a pass.
        diff_from = resolve(repo, request.diff_base) if request.diff_base else ""
        if (
            not diff_from
            or is_ancestor(repo, head, diff_from)
            or not is_ancestor(repo, diff_from, base)
        ):
            record.outcome, record.reason = Outcome.CANNOT_RUN, "head_in_base"
            return
        trusted = record.base = diff_from  # the diff's base, and where its rules came from
    config = load_config(repo, trusted)
    touched = changed_paths(repo, diff_from, head)

    record.protected = protected_hits(touched, config)
    if record.protected:
        record.outcome, record.reason = Outcome.PROTECTED, "owner push required"
        return
    paths = reviewable(touched, config)
    if not paths:
        record.outcome, record.reason = Outcome.PASS, "no reviewable changes"
        return
    diff = diff_text(repo, diff_from, head, paths)
    record.diff_lines = diff_lines(diff)
    if record.diff_lines > config.max_diff_lines:
        record.outcome, record.reason = Outcome.INCOMPLETE, "too_large"
        return

    texts = base_texts(repo, trusted, config, paths)
    # A cleanup failure must not turn a finished review into a crash with an
    # unscrubbed temp path in its text.
    with tempfile.TemporaryDirectory(prefix="crew-v2-", ignore_cleanup_errors=True) as tmp:
        checkout = Path(tmp, "checkout")
        guard: Guard | None = None
        try:
            config_dir = Path(tmp, "claude-config")
            checkout.mkdir()
            config_dir.mkdir()
            record.skipped_paths = export_tree(repo, head, checkout)
            guard = Guard(checkout, config.excluded, config.read_budget)
            options = build_options(
                cwd=checkout,
                config_dir=config_dir,
                model=request.model,
                api_key=request.api_key,
                guard=guard,
                issue=issue_server(request.issue),
                system_prompt=SYSTEM_PROMPT,
                max_turns=config.max_turns,
                max_budget_usd=request.max_budget_usd,
                base_url=request.base_url,
            )
            prompt = build_request(
                diff=diff,
                must_fix=config.must_fix,
                instructions=texts.instructions,
                rules=texts.rules,
                skipped=record.skipped_paths,
            )
            record.model_called = True
            run = await run_model(prompt, options)
            record.tool_calls = guard.log()
            settle(record, run, guard.budget_hit)
        except Exception as error:
            # Caught here, not in review(), so the temp paths in its text are scrubbed too.
            record.outcome, record.reason = Outcome.CRASHED, type(error).__name__
            record.error = str(error)[:500]
            if guard is not None:
                record.tool_calls = guard.log()
        finally:
            record.scrub(checkout_roots(Path(tmp), checkout))


def checkout_roots(tmp: Path, checkout: Path) -> list[tuple[str, str]]:
    """The prefixes to strip from a record: the checkout, then the rest of the temp dir.

    Both the path as given and its real path are listed (on macOS /var is a
    link to /private/var), longest first so the checkout wins.
    """
    pairs: set[tuple[str, str]] = set()
    for root, stand_in in ((checkout, "."), (tmp, "<tmp>")):
        for form in (str(root), os.path.realpath(root)):
            bare = form.rstrip("/")
            pairs.add((bare + "/", "" if stand_in == "." else stand_in + "/"))
            pairs.add((bare, stand_in))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


INCOMPLETE_SUBTYPES = {
    "error_max_turns": "max_turns",
    "error_max_budget_usd": "max_budget",
    "error_max_structured_output_retries": "no_structured_output",
}


def settle(record: RunRecord, run: ModelRun, budget_hit: bool) -> None:
    """Turn the model run into an outcome. Only a valid output can pass."""
    record.served_models = sorted(run.served)
    result = run.result
    if result is not None:
        record.num_turns = result.num_turns
        record.cost_sdk_usd = result.total_cost_usd
        cost = recompute(dict(result.model_usage or {}), run.largest_prompt)
        record.tokens = cost.tokens
        record.cost_usd = cost.usd
        record.priced_at_list = cost.priced_at_list
        record.cost_notes = cost.notes
    else:
        record.cost_notes = ["no result message: the cost of this run is unknown"]

    if budget_hit:
        record.outcome, record.reason = Outcome.INCOMPLETE, "read_budget"
        return
    if result is None:
        record.outcome, record.reason, record.error = Outcome.CRASHED, "no_result", run.error
        return
    if result.subtype in INCOMPLETE_SUBTYPES:
        record.outcome, record.reason = Outcome.INCOMPLETE, INCOMPLETE_SUBTYPES[result.subtype]
        return
    if result.is_error:
        text = " ".join([result.result or "", *(result.errors or [])]).strip()
        record.error = text[:500]
        if result.api_error_status is not None or result.terminal_reason == "api_error":
            record.outcome, record.reason = Outcome.CANNOT_RUN, classify_error(text)
            if record.spent_nothing:
                # Refused before any token (a bad key, a rate limit, an overload):
                # no model ran, so the run uses no round and no daily run (0019).
                record.model_called = False
        else:
            record.outcome, record.reason = Outcome.CRASHED, result.subtype
        return
    try:
        output = parse_review(result.structured_output)
    except SchemaError as error:
        record.outcome, record.reason = Outcome.INCOMPLETE, "no_structured_output"
        record.error = str(error)[:500]
        return
    record.summary = output.summary
    record.done_when = output.done_when
    record.done_when_reason = output.done_when_reason
    record.findings = [asdict(finding) for finding in output.findings]
    if output.blocks:
        record.outcome, record.reason = Outcome.FAIL, "must-fix findings"
    else:
        record.outcome, record.reason = Outcome.PASS, ""
