"""A stand-in for whisper-server used by the engine tests (behaviour is set by environment)."""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ARGS = sys.argv[1:]
PORT = int(ARGS[ARGS.index("--port") + 1])
RESPONSE = {
    "task": "transcribe",
    "language": "en",
    "duration": 2.0,
    "text": " Hello world.\n",
    "segments": [{"id": 0, "text": " Hello world.", "start": 0.0, "end": 2.0}],
}

if pid_file := os.environ.get("FAKE_PID_FILE"):
    Path(pid_file).write_text(str(os.getpid()))
if message := os.environ.get("FAKE_EXIT_MESSAGE"):
    print(message, flush=True)
    sys.exit(1)
if counter := os.environ.get("FAKE_FAIL_BIND_TIMES_FILE"):
    remaining = int(Path(counter).read_text())
    if remaining > 0:
        Path(counter).write_text(str(remaining - 1))
        print("couldn't bind to server socket", flush=True)
        sys.exit(1)
time.sleep(float(os.environ.get("FAKE_LOAD_DELAY", "0")))  # the real server loads the model first


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def reply(self, status: int, body: object) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        self.reply(200, {"status": "ok"})

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        if os.environ.get("FAKE_CRASH_ON_INFERENCE"):
            os._exit(1)
        if os.environ.get("FAKE_INFERENCE_ERROR"):
            self.reply(400, {"error": "failed to read audio data"})
        else:
            self.reply(200, RESPONSE)


HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
