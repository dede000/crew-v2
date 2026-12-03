"""A small GitHub REST client on urllib: no new dependency (0019).

The token comes from the caller, goes only into the Authorization header and
is never printed. An error names the status and GitHub's message only.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any, cast

API = "https://api.github.com"
API_VERSION = "2022-11-28"
MAX_PAGES = 10
REPO_RE = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class GitHubError(RuntimeError):
    """A request failed; the text never holds the token."""


class GitHub:
    def __init__(self, token: str, base: str = API, timeout: float = 30) -> None:
        if not token:
            raise GitHubError("no token")
        self._token = token
        self.base = base.rstrip("/")
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"GitHub(base={self.base!r})"

    def _request(self, method: str, path: str, body: object | None = None) -> Any:
        url = path if path.startswith(self.base + "/") else self.base + path
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("X-GitHub-Api-Version", API_VERSION)
        request.add_header("User-Agent", "crew-v2")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                link = response.headers.get("Link", "")
        except urllib.error.HTTPError as error:
            raise GitHubError(
                f"{method} {_path_only(url)}: HTTP {error.code} {_message(error)}"
            ) from None
        except urllib.error.URLError as error:
            raise GitHubError(f"{method} {_path_only(url)}: {error.reason}") from None
        except (OSError, http.client.HTTPException) as error:  # timeouts, dropped connections
            raise GitHubError(f"{method} {_path_only(url)}: {type(error).__name__}") from None
        try:
            return (json.loads(raw) if raw else None), link
        except ValueError:
            raise GitHubError(f"{method} {_path_only(url)}: the reply is not JSON") from None

    def get(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        return self._request("GET", path + query)[0]

    def paged(self, path: str, params: Mapping[str, str], key: str | None = None) -> list[Any]:
        """Every item across pages, at most MAX_PAGES pages of 100."""
        items: list[Any] = []
        url: str | None = path + "?" + urllib.parse.urlencode({**params, "per_page": "100"})
        for _ in range(MAX_PAGES):
            if url is None:
                break
            data, link = self._request("GET", url)
            page = cast(dict[str, Any], data)[key] if key else data
            items.extend(cast(list[Any], page))
            url = _next(link, self.base)
        if url is not None:  # a cut list would make the gate undercount: fail instead
            raise GitHubError(f"GET {_path_only(path)}: more than {MAX_PAGES} pages")
        return items

    def post(self, path: str, body: object) -> Any:
        return self._request("POST", path, body)[0]

    def delete(self, path: str) -> None:
        self._request("DELETE", path)


def _path_only(url: str) -> str:
    return urllib.parse.urlsplit(url).path


def _message(error: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(error.read() or b"{}")
    except ValueError, OSError, http.client.HTTPException:  # an unreadable error body
        return ""
    if not isinstance(data, dict):
        return ""
    return str(cast(dict[str, Any], data).get("message", ""))[:300]


def _next(link: str, base: str) -> str | None:
    for part in link.split(","):
        if 'rel="next"' in part:
            match = re.search(r"<([^>]+)>", part)
            if match and match.group(1).startswith(base + "/"):
                return match.group(1)
    return None
