"""A crash inside the checkout still gives a scrubbed record (0019)."""

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest

from crew_v2.reviewer import review as review_module
from crew_v2.reviewer.issue import StaticIssueSource
from crew_v2.reviewer.record import Outcome
from crew_v2.reviewer.review import ReviewRequest, review
from gitrepo import make_repo


def test_a_crash_in_the_checkout_is_recorded_without_temp_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, base, head = make_repo(tmp_path, {"a.py": "x = 1\n"}, {"a.py": "x = 2\n"})
    key = "sk-test-0123456789abcdef"

    async def crashing(prompt: str, options: Any) -> Any:
        raise OSError(f"cannot open {options.cwd}/a.py with {key}")

    monkeypatch.setattr(review_module, "run_model", crashing)
    request = ReviewRequest(
        repo=repo, base=base, head=head, api_key=key, issue=StaticIssueSource(None)
    )
    record = asyncio.run(review(request, environ={}))
    assert (record.outcome, record.reason) == (Outcome.CRASHED, "OSError")
    assert record.error == "cannot open a.py with [redacted]"
    assert record.model_called and record.head == head
    text = record.to_json()
    assert key not in text and not re.search(r'"/(?:private|var|tmp|Users|home)/', text)
    assert json.loads(text)["outcome"] == "crashed"
