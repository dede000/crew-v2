"""A scripted stand-in for the Messages API, served on 127.0.0.1.

The bundled CLI talks to it through ANTHROPIC_BASE_URL, so tests drive a real
SDK run with no network and no key. Each main-loop request gets the next step
of the script, chosen by how many tool results the request already carries.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

Step = dict[str, Any]  # {"tool": name, "input": {...}} or {"text": "..."}
Body = dict[str, Any]


def _tool_names(body: Body) -> list[str]:
    tools = cast(list[dict[str, Any]], body.get("tools") or [])
    return [str(t.get("name")) for t in tools]


def is_main_loop(body: Body, marker: str = "Read") -> bool:
    return marker in _tool_names(body)


def tool_results(body: Body) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for message in cast(list[dict[str, Any]], body.get("messages") or []):
        content = message.get("content")
        if message.get("role") == "user" and isinstance(content, list):
            blocks = cast(list[dict[str, Any]], content)
            results += [b for b in blocks if b.get("type") == "tool_result"]
    return results


def _sse(model: str, message_id: str, step: Step, usage: dict[str, int]) -> bytes:
    start: dict[str, Any] = {
        "type": "message_start",
        "message": {
            "id": message_id,
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {
                "input_tokens": usage["input"],
                "output_tokens": 1,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            },
        },
    }
    if "tool" in step:
        block: dict[str, Any] = {
            "type": "tool_use",
            "id": f"toolu_{message_id}",
            "name": step["tool"],
            "input": {},
        }
        delta = {"type": "input_json_delta", "partial_json": json.dumps(step["input"])}
        stop = "tool_use"
    else:
        block = {"type": "text", "text": ""}
        delta = {"type": "text_delta", "text": step.get("text", "ok")}
        stop = "end_turn"
    events: list[tuple[str, dict[str, Any]]] = [
        ("message_start", start),
        (
            "content_block_start",
            {"type": "content_block_start", "index": 0, "content_block": block},
        ),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": delta}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        (
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop, "stop_sequence": None},
                "usage": {"output_tokens": usage["output"]},
            },
        ),
        ("message_stop", {"type": "message_stop"}),
    ]
    return b"".join(f"event: {n}\ndata: {json.dumps(d)}\n\n".encode() for n, d in events)


class FakeAPI:
    def __init__(
        self,
        script: list[Step] | None = None,
        *,
        status: int = 200,
        error: str = "stub",
        usage: dict[str, int] | None = None,
        main_tool: str = "Read",
    ) -> None:
        self.main_tool = main_tool  # a tool only the main loop is offered
        self.script = script or []
        self.status = status
        self.error = error
        self.usage = usage or {"input": 100, "output": 10}
        self.requests: list[Body] = []
        self.headers: list[dict[str, str]] = []
        self._lock = threading.Lock()
        self._count = 0
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def main_requests(self) -> list[Body]:
        return [r for r in self.requests if is_main_loop(r, self.main_tool)]

    def last_tool_results(self) -> list[dict[str, Any]]:
        mains = self.main_requests()
        return tool_results(mains[-1]) if mains else []

    def _respond(self, body: Body) -> tuple[int, str, bytes]:
        if self.status != 200:
            error = {
                "type": "error",
                "error": {"type": "invalid_request_error", "message": self.error},
            }
            return self.status, "application/json", json.dumps(error).encode()
        if is_main_loop(body, self.main_tool):
            done = len(tool_results(body))
            step = self.script[done] if done < len(self.script) else {"text": "done"}
        else:
            step = {"text": "side request"}
        with self._lock:
            self._count += 1
            message_id = f"msg_{self._count}"
        model = str(body.get("model", "unknown"))
        return 200, "text/event-stream", _sse(model, message_id, step, self.usage)

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                try:
                    body = cast(Body, json.loads(self.rfile.read(length)))
                except ValueError:
                    body = {}
                api.requests.append(body)
                api.headers.append({k.lower(): v for k, v in self.headers.items()})
                status, kind, data = api._respond(body)  # pyright: ignore[reportPrivateUsage]
                self.send_response(status)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                self.send_response(404)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        return Handler
