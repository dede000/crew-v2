"""The API client turns every transport failure into GitHubError, without the token."""

import http.client
import io
import urllib.error
import urllib.request
from email.message import Message
from typing import Any

import pytest

from crew_v2.github.api import GitHub, GitHubError

TOKEN = "not-a-real-token-value"


class Reply:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.headers = {"Link": ""}

    def __enter__(self) -> Reply:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


@pytest.mark.parametrize(
    "failure",
    [TimeoutError("timed out"), http.client.RemoteDisconnected("closed"), ConnectionResetError()],
)
def test_transport_errors_become_github_errors(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Reply:
        raise failure

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(GitHubError) as caught:
        GitHub(TOKEN).post("/repos/o/r/check-runs", {})
    assert TOKEN not in str(caught.value)


def test_an_unreadable_error_body_is_still_a_github_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Broken(io.BytesIO):
        def read(self, *args: Any) -> bytes:
            raise http.client.IncompleteRead(b"")

    def fail(*args: Any, **kwargs: Any) -> Reply:
        raise urllib.error.HTTPError("https://api.github.com/x", 502, "bad", Message(), Broken())

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(GitHubError, match="HTTP 502"):
        GitHub(TOKEN).get("/repos/o/r")


def test_more_pages_than_the_cap_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class Paged(Reply):
        def __init__(self) -> None:
            super().__init__(b"[1]")
            self.headers = {"Link": '<https://api.github.com/x?page=2>; rel="next"'}

    def reply(*args: Any, **kwargs: Any) -> Reply:
        return Paged()

    monkeypatch.setattr(urllib.request, "urlopen", reply)
    with pytest.raises(GitHubError, match="more than"):
        GitHub(TOKEN).paged("/x", {})


def test_a_reply_that_is_not_json_is_a_github_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def reply(*args: Any, **kwargs: Any) -> Reply:
        return Reply(b"<html>oops</html>")

    monkeypatch.setattr(urllib.request, "urlopen", reply)
    with pytest.raises(GitHubError, match="not JSON"):
        GitHub(TOKEN).get("/repos/o/r")
