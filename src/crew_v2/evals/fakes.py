"""An offline reviewer for --fake runs and tests: no model, no key, no cost.

It "catches" a fixed three in four seeded bugs, with a must-fix finding at the
bug's lines, and raises a should-fix finding on one clean change in five.
The numbers it produces mean nothing; they exercise the pipeline.
"""

from __future__ import annotations

import hashlib

from crew_v2.evals.cases import Case
from crew_v2.reviewer.record import Outcome, RunRecord
from crew_v2.reviewer.review import ReviewRequest


def _bucket(case_id: str, n: int) -> int:
    return hashlib.sha256(case_id.encode()).digest()[0] % n


async def fake_reviewer(case: Case, request: ReviewRequest) -> RunRecord:
    record = RunRecord(model="fake", base=request.base, head=request.head, cost_usd=0.0)
    if case.bug is not None and _bucket(case.id, 4) != 0:
        record.findings = [
            {
                "path": case.bug.path,
                "line": case.bug.first,
                "severity": "must_fix",
                "title": "the seeded bug",
                "body": case.bug.description,
                "rule": None,
            }
        ]
    elif case.bug is None and _bucket(case.id, 5) == 0:
        record.findings = [
            {
                "path": "README.md",
                "line": None,
                "severity": "should_fix",
                "title": "a false alarm",
                "body": "fake",
                "rule": None,
            }
        ]
    blocks = any(f["severity"] == "must_fix" for f in record.findings)
    record.outcome = Outcome.FAIL if blocks else Outcome.PASS
    return record
