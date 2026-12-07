"""Whether a model run counts: one rule for the round cap and the daily cap (0008, 0019).

The posting job counts a round from the check's external id; the model job marks a
daily run with its "model was called" step. Both read the record through
record_for, so a record cannot count for one cap and not for the other.
"""

from __future__ import annotations

from pathlib import Path

from crew_v2.github.check import REASONS
from crew_v2.github.redact import RecordError, invalid_record, load_record
from crew_v2.reviewer.record import REFUSAL_REASONS, Outcome, RunRecord

NO_MODEL_OUTCOMES = {
    (Outcome.PASS, "no reviewable changes"),
    (Outcome.INCOMPLETE, "too_large"),
    (Outcome.CANNOT_RUN, "no_api_key"),
    (Outcome.CANNOT_RUN, "conflicting_credentials"),
    (Outcome.CANNOT_RUN, "head_in_base"),
}


def no_model_outcome(record: RunRecord) -> bool:
    """An outcome that never calls the model, or a run the API refused before any token."""
    # A crash before the model (a bad config on main, a git error) says so itself:
    # review() sets model_called just before the call.
    if record.outcome in (Outcome.PROTECTED, Outcome.CRASHED):
        return True
    if (
        record.outcome is Outcome.CANNOT_RUN
        and record.reason in REFUSAL_REASONS
        and record.spent_nothing
    ):
        return True  # the API refused the run before any token: nothing was spent
    return (record.outcome, record.reason) in NO_MODEL_OUTCOMES


def read_record(path: Path, sha: str, review_step: str) -> RunRecord:
    """The record a model job that ran left, checked, with model_called as both caps read it.

    review_step is the outcome of the model job's review step: skipped when setup
    (checkout, uv sync, the fetch) failed before it.
    """
    if not path.is_file() or not path.read_bytes().strip():
        # The model job starts with an empty record, so an attempt that dies early
        # replaces an earlier attempt's record instead of reposting it.
        record = invalid_record(sha, "no_record", "the model job left no record")
    else:
        try:
            record = load_record(path.read_text(encoding="utf-8"), sha)
        except RecordError as error:
            record = invalid_record(sha, "invalid_record", str(error))
        except UnicodeDecodeError:
            record = invalid_record(sha, "invalid_record", "the record is not UTF-8")
        else:
            # The record cannot say it skipped the model unless its outcome is one
            # that never calls it, or the API refused it before any token: the model
            # job ran, so count the round.
            record.model_called = record.model_called or not no_model_outcome(record)
            return record
    # The model job may have paid for a run even though its record is unusable:
    # count it, so the caps cannot be got round by a lost record. A review step
    # that never ran called no model.
    record.model_called = review_step != "skipped"
    return record


def record_for(
    *,
    decision: str,
    reason: str,
    sha: str,
    model_job: str,
    model_attempt: int,
    record_path: Path,
    review_step: str,
) -> RunRecord:
    """The record the posting job posts, from the gate's decision and the model job's result."""
    if decision == "capped":
        return RunRecord(
            outcome=Outcome.CANNOT_RUN, reason=reason if reason in REASONS else "capped", head=sha
        )
    if model_job == "skipped":
        # The gate said review, yet the model job did not run: "Re-run failed jobs"
        # reused an earlier attempt's gate, and the model job refuses a stale gate.
        return RunRecord(outcome=Outcome.CANNOT_RUN, reason="stale_gate", head=sha)
    if model_attempt == 0:
        # The model job ran no step (cancelled while queued, no runner): any record
        # in the artifact is an earlier attempt's, so none is read, and no model ran.
        return invalid_record(sha, "no_record", "the model job ran no step")
    return read_record(record_path, sha, review_step)
