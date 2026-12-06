"""A fake OpenAI for the ChatGPT sign-in tests: issuer, keys, token endpoint and Responses API."""

import base64
import hashlib
import json
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_JWK: dict[str, Any] = {
    **RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True),
    "kid": "k1",
    "alg": "RS256",
    "use": "sig",
}


class FakeOpenAI:
    """Behaves like OpenAI unless a test changes one of its attributes."""

    def __init__(self) -> None:
        self.base = ""
        self.issued_client_id = "oaiapp_test"
        self.callback_error: str | None = None
        self.callback_state: str | None = None  # None: echo the real one
        self.nonce_in_token: str | None = None  # None: the real one
        self.audience: str | None = None
        self.granted_scope = "openid email offline_access chatgpt.tokens.use.direct"
        self.refresh_error: str | None = None
        self.revoke_status = 200
        self.models: list[dict[str, str]] = [
            {"slug": "gpt-a", "display_name": "GPT A", "visibility": "list"},
            {"slug": "hidden", "display_name": "Hidden", "visibility": "hide"},
            {"slug": "gpt-b", "display_name": "GPT B", "visibility": "list"},
        ]
        self.stream_events: list[dict[str, Any]] = [
            {"type": "response.output_text.delta", "delta": "# Sum"},
            {"type": "response.output_text.delta", "delta": "mary"},
            {"type": "response.completed", "response": {}},
        ]
        self.responses_status = 200
        self.responses_body: dict[str, Any] = {}
        self.authorizations: list[dict[str, str]] = []
        self.token_requests: list[dict[str, str]] = []
        self.revocations: list[dict[str, str]] = []
        self.inference: list[dict[str, Any]] = []
        self.refresh_token = "refresh-1"
        self._rotations = 1
        self._pending: dict[str, dict[str, str]] = {}

    def id_token(self, client_id: str, nonce: str) -> str:
        now = int(time.time())
        claims = {
            "iss": self.base,
            "aud": self.audience or client_id,
            "sub": "user-1",
            "email": "student@example.com",
            "nonce": self.nonce_in_token or nonce,
            "iat": now,
            "exp": now + 3600,
        }
        return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": "k1"})

    def rotate(self) -> str:
        self._rotations += 1
        self.refresh_token = f"refresh-{self._rotations}"
        return self.refresh_token

    def handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def _send_json(self, status: int, body: dict[str, Any]) -> None:
                payload = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self) -> None:
                url = urlparse(self.path)
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                if url.path == "/.well-known/openid-configuration":
                    self._send_json(
                        200,
                        {
                            "jwks_uri": f"{fake.base}/jwks",
                            "revocation_endpoint": f"{fake.base}/revoke",
                        },
                    )
                elif url.path == "/jwks":
                    self._send_json(200, {"keys": [PUBLIC_JWK]})
                elif url.path == "/api/accounts/authorize":
                    self._authorize(query)
                elif url.path == "/v1/models":
                    self._send_json(200, {"models": fake.models})
                else:
                    self.send_error(404)

            def _authorize(self, query: dict[str, str]) -> None:
                fake.authorizations.append(query)
                code = f"code-{len(fake.authorizations)}"
                fake._pending[code] = query
                back: dict[str, str] = {"state": fake.callback_state or query["state"]}
                if fake.callback_error:
                    back["error"] = fake.callback_error
                else:
                    back |= {"code": code, "scope": query["scope"]}
                    if query["client_id"] == "dynamic_agent_client":
                        back["client_id"] = fake.issued_client_id
                self.send_response(302)
                self.send_header("Location", f"{query['redirect_uri']}?{urlencode(back)}")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self) -> None:
                url = urlparse(self.path)
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if url.path == "/api/accounts/oauth/token":
                    self._token({k: v[0] for k, v in parse_qs(raw.decode()).items()})
                elif url.path == "/revoke":
                    fake.revocations.append({k: v[0] for k, v in parse_qs(raw.decode()).items()})
                    self.send_response(fake.revoke_status)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif url.path == "/v1/responses":
                    self._responses(json.loads(raw))
                else:
                    self.send_error(404)

            def _token(self, form: dict[str, str]) -> None:
                fake.token_requests.append(form)
                if form["grant_type"] == "refresh_token":
                    if fake.refresh_error or form["refresh_token"] != fake.refresh_token:
                        self._send_json(400, {"error": fake.refresh_error or "invalid_grant"})
                        return
                    self._send_json(
                        200,
                        {
                            "access_token": f"access-{fake._rotations + 1}",
                            "refresh_token": fake.rotate(),
                            "expires_in": 3600,
                            "scope": fake.granted_scope,
                        },
                    )
                    return
                query = fake._pending[form["code"]]
                challenge = base64.urlsafe_b64encode(
                    hashlib.sha256(form["code_verifier"].encode()).digest()
                )
                assert challenge.rstrip(b"=").decode() == query["code_challenge"]
                assert form["redirect_uri"] == query["redirect_uri"]
                self._send_json(
                    200,
                    {
                        "access_token": "access-1",
                        "refresh_token": fake.refresh_token,
                        "id_token": fake.id_token(form["client_id"], query["nonce"]),
                        "expires_in": 3600,
                        "scope": fake.granted_scope,
                    },
                )

            def _responses(self, body: dict[str, Any]) -> None:
                fake.inference.append({"headers": dict(self.headers), "body": body})
                if fake.responses_status != 200:
                    self._send_json(fake.responses_status, fake.responses_body)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                for event in fake.stream_events:
                    self.wfile.write(
                        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()
                    )
                self.wfile.flush()
                self.close_connection = True

        return Handler


@contextmanager
def serve_openai() -> Generator[FakeOpenAI]:
    fake = FakeOpenAI()
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake.handler())
    fake.base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
