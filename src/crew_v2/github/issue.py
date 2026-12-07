"""The issue a consumer's branch names, fetched for the model job (0007, 0020).

A consumer's coding agents name their branches after the issue they work on, so
the gate job reads the number from the branch with a pattern the workflow passes
and fetches the issue from the same repository. The text is data written by
others; the model job quotes it to the model as such. Anything that goes wrong
means "no issue", never a failed review.
"""

from __future__ import annotations

import re
from typing import Any, Protocol, cast

# A lane prefix, a slash, the issue number and a dash: "fix/12-short-name".
DEFAULT_PATTERN = r"^[A-Za-z0-9_-]+/([0-9]+)-"
MAX_ISSUE_TEXT = 20_000
CUT_NOTE = "\n\n[the issue is cut here: it is longer than the reviewer reads]"
NUMBER_RE = re.compile(r"[0-9]{1,9}")


class Getter(Protocol):
    def get(self, path: str, params: Any = None) -> Any: ...


def issue_number(branch: str, pattern: str) -> int | None:
    """The number the pattern's first group finds in the branch name, else None."""
    try:
        match = re.search(pattern, branch)
    except re.error:
        return None
    if match is None or match.re.groups < 1:
        return None
    value = match.group(1)
    if value is None or not NUMBER_RE.fullmatch(value) or int(value) < 1:
        return None
    return int(value)


def fetch_issue(api: Getter, repo: str, number: int) -> str | None:
    """The issue's title and body, at most MAX_ISSUE_TEXT characters; None for a pull request.

    GitHub serves pull requests under the issues API too: one is never a linked issue.
    A transferred issue is answered with a redirect to its new repository, which the
    client follows: an issue whose repository is not this one is not read.
    """
    data = api.get(f"/repos/{repo}/issues/{number}")
    if not isinstance(data, dict):
        return None
    issue = cast(dict[str, Any], data)
    if "pull_request" in issue:
        return None
    home = issue.get("repository_url")
    if not isinstance(home, str) or not home.casefold().endswith(f"/repos/{repo}".casefold()):
        return None
    title, body = issue.get("title"), issue.get("body")
    parts = [part for part in (title, body) if isinstance(part, str) and part.strip()]
    text = "\n\n".join(parts)
    if not text:
        return None
    if len(text) > MAX_ISSUE_TEXT:
        text = text[: MAX_ISSUE_TEXT - len(CUT_NOTE)] + CUT_NOTE
    return text
