"""Summaries with the user's ChatGPT plan, through "Sign in with ChatGPT" as OpenAI documents it
for open-source apps: https://developers.openai.com/siwc/token-sharing-open-source/sign-in
"""

import base64
import hashlib
import json
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from secrets import token_urlsafe
from typing import Any, cast
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import jwt

from lecture_transcriber_core.files import write_json_atomically
from lecture_transcriber_core.paths import data_dir
from lecture_transcriber_core.secrets_store import SecretStore
from lecture_transcriber_core.summary.prompt import SYSTEM_PROMPT
from lecture_transcriber_core.summary.providers import CUT_SHORT, TIMEOUT, SummaryError

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
FIRST_CLIENT_ID = "dynamic_agent_client"  # only to register; the issued id is the one to keep
AGENT_NAME = "Lecture Transcriber"
REFRESH_SECRET = "chatgpt.refresh_token"
SIGN_IN_TIMEOUT_S = 180
SIGN_IN_CANCELLED = "The ChatGPT sign-in was cancelled"
RENEW_BEFORE_S = 60
SIGN_IN_AGAIN = "Your ChatGPT sign-in is no longer valid. Sign in again in Settings > AI summaries"
DEAD_REFRESH_TOKEN = {
    "invalid_grant",
    "invalid_refresh_token",
    "token_expired",
    "refresh_token_expired",
    "refresh_token_invalidated",
    "refresh_token_reused",
}
ERROR_MESSAGES = {
    "subscription_sharing_usage_limit_exceeded": (
        "Your ChatGPT plan's usage limit was reached. See ChatGPT settings > Usage, "
        "and try again later"
    ),
    "subscription_sharing_usage_unavailable": "ChatGPT could not check your usage; try again later",
    "subscription_sharing_user_not_eligible": "Your ChatGPT plan cannot be used by other apps",
    "subscription_sharing_unsupported_capability": "ChatGPT refused this request; try a model",
    "subscription_sharing_invalid_user": SIGN_IN_AGAIN,
}


class _Loopback(HTTPServer):
    """Waits for the browser to come back from OpenAI with the result in the URL."""

    params: dict[str, str] | None = None


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path != "/auth/callback" or not isinstance(self.server, _Loopback):
            self.send_error(404)
            return
        self.server.params = {key: values[0] for key, values in parse_qs(url.query).items()}
        page = b"<html><body>You can close this window and return to Lecture Transcriber.</body>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


def _account_path() -> Path:
    return data_dir() / "chatgpt.json"


def _read_account() -> dict[str, str]:
    path = _account_path()
    account: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return account


def _write_account(account: dict[str, str]) -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    write_json_atomically(_account_path(), account)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _unreachable() -> SummaryError:
    return SummaryError("Could not reach ChatGPT")


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return cast(dict[str, Any], data) if isinstance(data, dict) else {}


def _discovery() -> dict[str, Any]:
    try:
        return _json(httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=TIMEOUT))
    except httpx.HTTPError as exc:
        raise _unreachable() from exc


def _token_request(form: dict[str, str]) -> tuple[int, dict[str, Any]]:
    try:
        response = httpx.post(f"{ISSUER}/api/accounts/oauth/token", data=form, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise _unreachable() from exc
    return response.status_code, _json(response)


def _identity(id_token: str, client_id: str, nonce: str) -> dict[str, Any]:
    """Check the ID token against OpenAI's published keys and return what it says."""
    jwks_uri = _discovery().get("jwks_uri") or f"{ISSUER}/.well-known/jwks.json"
    try:
        keys = jwt.PyJWKSet.from_dict(_json(httpx.get(jwks_uri, timeout=TIMEOUT)))
        wanted = jwt.get_unverified_header(id_token).get("kid")
        key = next(k for k in keys.keys if k.key_id == wanted)
        claims: dict[str, Any] = jwt.decode(
            id_token,
            key.key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub"]},
        )
    except httpx.HTTPError as exc:
        raise _unreachable() from exc
    except (jwt.PyJWTError, StopIteration, ValueError) as exc:
        raise SummaryError("OpenAI sent a sign-in that could not be verified") from exc
    if claims.get("nonce") != nonce:
        raise SummaryError("OpenAI sent a sign-in that could not be verified")
    return claims


def _coded_error(code: str, status: int, text: str = "") -> SummaryError:
    if code in ERROR_MESSAGES:
        return SummaryError(ERROR_MESSAGES[code])
    if status == 401:
        return SummaryError(SIGN_IN_AGAIN)
    if status == 429:
        return SummaryError(ERROR_MESSAGES["subscription_sharing_usage_limit_exceeded"])
    if status >= 500:
        return SummaryError("ChatGPT is not available right now; try again later")
    return SummaryError(f"ChatGPT refused the request ({code or status}): {text.strip()[:300]}")


def _request_error(status: int, text: str) -> SummaryError:
    try:
        code = json.loads(text).get("error", {}).get("code", "")
    except (ValueError, AttributeError):
        code = ""
    return _coded_error(str(code), status, text)


def _read_events(lines: Iterable[str]) -> str:
    """Join the text of a ``/responses`` event stream; only ``response.completed`` is success."""
    text: list[str] = []
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line.removeprefix("data:").strip()
        if data == "[DONE]":
            break
        event = json.loads(data)
        match event.get("type"):
            case "response.output_text.delta":
                text.append(event.get("delta", ""))
            case "response.completed":
                return "".join(text)
            case "response.incomplete":
                raise SummaryError(CUT_SHORT)
            case "response.failed":
                raise _coded_error(event.get("response", {}).get("error", {}).get("code", ""), 0)
            case "error":
                raise _coded_error(event.get("code", ""), 0)
            case _:
                pass
    raise SummaryError("The connection to ChatGPT was interrupted")


class ChatGpt:
    """The ChatGPT sign-in of this computer. Its refresh token is in the keyring."""

    def __init__(self, store: SecretStore) -> None:
        self._store = store
        self._lock = threading.Lock()  # a rotating refresh token must not be used twice
        self._access: tuple[str, float] | None = None  # the token and when it expires
        self._cancelled = threading.Event()  # set to give up a sign-in that waits for the browser

    def email(self) -> str | None:
        """Return the account signed in, or ``None``."""
        if not self._store.get(REFRESH_SECRET):
            return None
        return _read_account().get("email") or None

    def sign_in(self, open_browser: Callable[[str], object]) -> str:
        """Sign in through the browser and return the account's email."""
        with self._lock:
            self._cancelled.clear()
            account = _read_account()
            client_id = account.get("client_id", FIRST_CLIENT_ID)
            host_id = account.get("host_id") or f"urn:uuid:{uuid.uuid4()}"
            verifier, state, nonce = token_urlsafe(64), token_urlsafe(16), token_urlsafe(16)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            server = _Loopback(("127.0.0.1", 0), _Callback)
            try:
                redirect_uri = f"http://127.0.0.1:{server.server_address[1]}/auth/callback"
                query = {
                    "client_id": client_id,
                    "response_type": "code",
                    "redirect_uri": redirect_uri,
                    "scope": SCOPES,
                    "resource": RESOURCE,
                    "state": state,
                    "nonce": nonce,
                    "code_challenge_method": "S256",
                    "code_challenge": challenge.rstrip(b"=").decode(),
                    "ext_agent_host_id": host_id,
                }
                if client_id == FIRST_CLIENT_ID:
                    query["agent_name_hint"] = AGENT_NAME
                open_browser(f"{ISSUER}/api/accounts/authorize?{urlencode(query)}")
                params = self._wait(server)
            finally:
                server.server_close()
            issued = self._issued_client_id(client_id, params, state)
            _write_account({"client_id": issued, "host_id": host_id})
            return self._finish(issued, host_id, params["code"], verifier, redirect_uri, nonce)

    def cancel_sign_in(self) -> None:
        """Stop a sign-in that is waiting for the browser (it may have been closed)."""
        self._cancelled.set()

    def _wait(self, server: _Loopback) -> dict[str, str]:
        deadline = time.monotonic() + SIGN_IN_TIMEOUT_S
        while server.params is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SummaryError("The ChatGPT sign-in was not finished in time")
            if self._cancelled.is_set():
                raise SummaryError(SIGN_IN_CANCELLED)
            server.timeout = min(remaining, 0.25)
            server.handle_request()
        return server.params

    @staticmethod
    def _issued_client_id(client_id: str, params: dict[str, str], state: str) -> str:
        if params.get("state") != state:
            raise SummaryError("The ChatGPT sign-in did not match this request; try again")
        if "error" in params:
            raise SummaryError(SIGN_IN_CANCELLED)
        if client_id != FIRST_CLIENT_ID:
            if params.get("client_id", client_id) != client_id:
                raise SummaryError("OpenAI answered for another app registration")
            return client_id
        issued = params.get("client_id", "")
        if not issued.startswith("oaiapp_") or "code" not in params:
            raise SummaryError(
                "OpenAI did not register this app, so ChatGPT sign-in may not be open to it yet"
            )
        return issued

    def _finish(
        self, client_id: str, host_id: str, code: str, verifier: str, redirect_uri: str, nonce: str
    ) -> str:
        status, tokens = _token_request(
            {
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "resource": RESOURCE,
            }
        )
        if status != 200:
            raise SummaryError(
                f"OpenAI refused the ChatGPT sign-in ({tokens.get('error', status)})"
            )
        claims = _identity(tokens.get("id_token", ""), client_id, nonce)
        if PLAN_SCOPE not in tokens.get("scope", "").split():
            raise SummaryError(
                "Using your ChatGPT plan was not allowed; sign in again and allow it"
            )
        if not tokens.get("refresh_token"):
            raise SummaryError("OpenAI did not allow staying signed in")
        email = claims.get("email") or "your ChatGPT account"
        self._store.set(REFRESH_SECRET, tokens["refresh_token"])
        _write_account(
            {
                "client_id": client_id,
                "host_id": host_id,
                "account_id": claims["sub"],
                "email": email,
            }
        )
        self._access = (
            tokens["access_token"],
            time.monotonic() + int(tokens.get("expires_in", 3600)),
        )
        return email

    def sign_out(self) -> bool:
        """Forget the sign-in; return whether OpenAI confirmed that the token was revoked."""
        with self._lock:
            account = _read_account()
            refresh = self._store.get(REFRESH_SECRET)
            revoked = False
            if refresh and account.get("client_id"):
                try:
                    endpoint = str(_discovery().get("revocation_endpoint") or "")
                    reply = httpx.post(
                        endpoint,
                        data={
                            "token": refresh,
                            "token_type_hint": "refresh_token",
                            "client_id": account["client_id"],
                        },
                        timeout=TIMEOUT,
                    )
                    revoked = reply.status_code == 200
                except (httpx.HTTPError, SummaryError):
                    pass
            self._forget()
            return revoked or not refresh

    def _forget(self) -> None:
        """Drop the tokens; the registration stays, so that signing in again reuses it."""
        self._store.delete(REFRESH_SECRET)
        self._access = None
        account = _read_account()
        _write_account({k: v for k, v in account.items() if k in ("client_id", "host_id")})

    def access_token(self) -> str:
        with self._lock:
            if self._access and time.monotonic() < self._access[1] - RENEW_BEFORE_S:
                return self._access[0]
            return self._renew()

    def _renew(self) -> str:
        refresh = self._store.get(REFRESH_SECRET)
        client_id = _read_account().get("client_id")
        if not refresh or not client_id:
            raise SummaryError("Sign in with ChatGPT in Settings > AI summaries first")
        status, tokens = _token_request(
            {
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh,
                "resource": RESOURCE,
            }
        )
        if status != 200:
            code = tokens.get("error", "")
            if code in DEAD_REFRESH_TOKEN:
                self._forget()
                raise SummaryError(SIGN_IN_AGAIN)
            if code == "invalid_client":
                raise SummaryError("OpenAI no longer accepts this app's registration")
            raise SummaryError(f"Your ChatGPT sign-in could not be renewed ({status}); try again")
        if tokens.get("refresh_token"):
            self._store.set(REFRESH_SECRET, tokens["refresh_token"])
        expires = time.monotonic() + int(tokens.get("expires_in", 3600))
        self._access = (tokens["access_token"], expires)
        return tokens["access_token"]

    def models(self) -> list[dict[str, str]]:
        """The models the account can use, in OpenAI's order."""
        try:
            response = httpx.get(
                f"{RESOURCE}/models", headers=_bearer(self.access_token()), timeout=TIMEOUT
            )
        except httpx.HTTPError as exc:
            raise _unreachable() from exc
        if response.status_code != 200:
            raise _request_error(response.status_code, response.text)
        return [
            {"name": m["slug"], "label": m.get("display_name") or m["slug"]}
            for m in _json(response).get("models", [])
            if m.get("visibility") == "list"
        ]

    def summarize(self, model: str, transcript: str) -> str:
        """Return the summary; ``model`` empty means the first one the account can use."""
        if not model:
            available = self.models()
            model = available[0]["name"] if available else ""
        if not model:
            raise SummaryError("ChatGPT offers no model for this account")
        body = {
            "model": model,
            "instructions": SYSTEM_PROMPT,
            "input": [{"role": "user", "content": transcript}],
            "store": False,  # this flow requires it, and streaming
            "stream": True,
        }
        try:
            with httpx.stream(
                "POST",
                f"{RESOURCE}/responses",
                headers=_bearer(self.access_token()),
                json=body,
                timeout=TIMEOUT,
            ) as response:
                if response.status_code != 200:
                    response.read()
                    raise _request_error(response.status_code, response.text)
                return _read_events(response.iter_lines())
        except httpx.HTTPError as exc:
            raise SummaryError("The connection to ChatGPT was interrupted") from exc
