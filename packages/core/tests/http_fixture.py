"""A tiny local HTTP file server with Range support, for download tests."""

import json
import threading
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@contextmanager
def serve_bytes(
    payload: bytes,
    *,
    support_range: bool = True,
    truncate_at: int | None = None,
    request_headers: list[dict[str, str]] | None = None,
) -> Generator[str]:
    """Serve ``payload`` at ``/file`` and yield its URL.

    ``truncate_at`` makes the first full response end early (simulates a dropped connection).
    ``request_headers`` collects the headers of every request.
    """
    state = {"truncated": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            if request_headers is not None:
                request_headers.append(dict(self.headers))
            start = 0
            header = self.headers.get("Range")
            if header and support_range:
                start = int(header.split("=")[1].split("-")[0])
                self.send_response(206)
                self.send_header(
                    "Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}"
                )
            else:
                self.send_response(200)
            body = payload[start:]
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if truncate_at is not None and not state["truncated"] and start == 0:
                state["truncated"] = True
                self.wfile.write(body[:truncate_at])
                self.wfile.flush()
                self.close_connection = True
                self.connection.close()
                return
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/file"
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def serve_json(
    status: int = 200, reply: dict[str, object] | None = None
) -> Generator[tuple[str, list[dict[str, object]]]]:
    """Answer every POST with ``status`` and ``reply``; yield the base URL and the requests.

    Each request is recorded as ``{"path", "headers", "body"}``.
    """
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
            payload = json.dumps(reply or {}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", requests
    finally:
        server.shutdown()
        server.server_close()
