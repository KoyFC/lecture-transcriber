"""A stand-in for whisper-server used by the engine tests (behavior is set by environment)."""

import json
import os
import re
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

if text := os.environ.get("FAKE_TEXT"):
    RESPONSE["text"] = RESPONSE["segments"][0]["text"] = text
# FAKE_PRINT_FILE_<BUILD> (for --build-<build>) takes precedence over FAKE_PRINT_FILE
BUILD = next((a.removeprefix("--build-") for a in ARGS if a.startswith("--build-")), "")
if print_file := os.environ.get(f"FAKE_PRINT_FILE_{BUILD.upper()}") or os.environ.get(
    "FAKE_PRINT_FILE"
):
    print(Path(print_file).read_text(), flush=True)  # e.g. the Vulkan device list
if argv_file := os.environ.get("FAKE_ARGV_FILE"):
    Path(argv_file).write_text(json.dumps(ARGS))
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


def numbers(variable: str) -> set[int]:
    return {int(n) for n in os.environ.get(variable, "").split(",") if n}


def request_number() -> int:
    """Count requests across restarts of the fake server, in the file FAKE_COUNT_FILE."""
    counter = Path(os.environ["FAKE_COUNT_FILE"])
    number = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(number))
    return number


def log_form_fields(body: bytes) -> None:
    """Append the text fields of the multipart request to the file FAKE_REQUEST_LOG, as JSON."""
    fields = {
        name.decode(): value.decode()
        for name, value in re.findall(rb'name="([^"]+)"\r\n\r\n(.*?)\r\n--', body, re.DOTALL)
    }
    with Path(os.environ["FAKE_REQUEST_LOG"]).open("a") as log:
        log.write(json.dumps(fields) + "\n")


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
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if "FAKE_REQUEST_LOG" in os.environ:
            log_form_fields(body)
        if "FAKE_COUNT_FILE" in os.environ:
            number = request_number()
            if number in numbers("FAKE_CRASH_REQUESTS"):
                os._exit(1)
            if number in numbers("FAKE_HANG_REQUESTS"):
                time.sleep(60)
        if os.environ.get("FAKE_CRASH_ON_INFERENCE"):
            os._exit(1)
        if os.environ.get("FAKE_INFERENCE_ERROR"):
            self.reply(400, {"error": "failed to read audio data"})
        else:
            self.reply(200, RESPONSE)


HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
