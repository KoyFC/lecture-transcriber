import json
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from fake_keyring import FakeKeyring
from fake_openai import FakeOpenAI, serve_openai
from lecture_transcriber_core.paths import DATA_DIR_ENV
from lecture_transcriber_core.secrets_store import SecretStore
from lecture_transcriber_core.summary import chatgpt
from lecture_transcriber_core.summary.chatgpt import REFRESH_SECRET, ChatGpt
from lecture_transcriber_core.summary.prompt import SYSTEM_PROMPT
from lecture_transcriber_core.summary.providers import SummaryError


class Setup:
    def __init__(self, fake: FakeOpenAI, keyring: FakeKeyring, data: Path) -> None:
        self.fake, self.keyring, self.data = fake, keyring, data
        self.chatgpt = ChatGpt(SecretStore(keyring))

    def sign_in(self) -> str:
        """Sign in, with the "browser" being a thread that follows the redirects."""

        def open_browser(url: str) -> None:
            threading.Thread(
                target=lambda: httpx.get(url, follow_redirects=True, timeout=10), daemon=True
            ).start()

        return self.chatgpt.sign_in(open_browser)

    def account(self) -> dict[str, str]:
        return json.loads((self.data / "chatgpt.json").read_text())

    def secrets(self) -> dict[str, str]:
        return {name: value for (_, name), value in self.keyring.secrets.items()}


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Setup]:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    with serve_openai() as fake:
        monkeypatch.setattr(chatgpt, "ISSUER", fake.base)
        monkeypatch.setattr(chatgpt, "RESOURCE", f"{fake.base}/v1")
        yield Setup(fake, FakeKeyring(), tmp_path)


def test_signing_in_registers_the_app_and_keeps_only_the_refresh_token(setup: Setup) -> None:
    assert setup.sign_in() == "student@example.com"
    assert setup.chatgpt.email() == "student@example.com"
    asked = setup.fake.authorizations[0]
    assert asked["client_id"] == "dynamic_agent_client"
    assert asked["agent_name_hint"] == "Lecture Transcriber"
    assert asked["ext_agent_host_id"].startswith("urn:uuid:")  # the form OpenAI's docs show
    assert str(uuid.UUID(asked["ext_agent_host_id"].removeprefix("urn:uuid:"))) == (
        asked["ext_agent_host_id"].removeprefix("urn:uuid:")
    )
    assert asked["response_type"] == "code"
    assert asked["code_challenge_method"] == "S256"
    assert asked["resource"] == f"{setup.fake.base}/v1"
    assert "chatgpt.tokens.use.direct" in asked["scope"].split()
    assert asked["redirect_uri"].startswith("http://127.0.0.1:")
    assert asked["redirect_uri"].endswith("/auth/callback")
    exchange = setup.fake.token_requests[0]
    assert exchange["client_id"] == "oaiapp_test"  # the issued id, not the registration one
    assert setup.secrets() == {REFRESH_SECRET: "refresh-1"}  # no access or ID token kept
    account = setup.account()
    assert account["client_id"] == "oaiapp_test"
    assert account["account_id"] == "user-1"
    assert account["host_id"]


def test_signing_in_again_reuses_the_registration_and_the_host(setup: Setup) -> None:
    setup.sign_in()
    host = setup.account()["host_id"]
    setup.sign_in()
    again = setup.fake.authorizations[1]
    assert again["client_id"] == "oaiapp_test"
    assert "agent_name_hint" not in again
    assert again["ext_agent_host_id"] == host


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"callback_error": "access_denied"}, "cancelled"),
        ({"callback_state": "forged"}, "did not match"),
        ({"issued_client_id": "dynamic_agent_client"}, "did not register"),
        ({"nonce_in_token": "other"}, "could not be verified"),
        ({"audience": "someone-else"}, "could not be verified"),
        ({"granted_scope": "openid email offline_access"}, "plan was not allowed"),
    ],
)
def test_a_sign_in_that_does_not_check_out_is_refused(
    setup: Setup, change: dict[str, str], message: str
) -> None:
    for name, value in change.items():
        setattr(setup.fake, name, value)
    with pytest.raises(SummaryError, match=message):
        setup.sign_in()
    assert setup.secrets() == {}
    assert setup.chatgpt.email() is None


def test_the_models_are_the_listed_ones_in_order(setup: Setup) -> None:
    setup.sign_in()
    assert setup.chatgpt.models() == [
        {"name": "gpt-a", "label": "GPT A"},
        {"name": "gpt-b", "label": "GPT B"},
    ]


def test_a_summary_is_the_streamed_text_asked_for_the_way_openai_requires(setup: Setup) -> None:
    setup.sign_in()
    assert setup.chatgpt.summarize("", "[00:00] Hi") == "# Summary"
    request = setup.fake.inference[0]
    assert request["headers"]["Authorization"] == "Bearer access-1"
    assert request["body"] == {
        "model": "gpt-a",  # the first the account can use
        "instructions": SYSTEM_PROMPT,
        "input": [{"role": "user", "content": "[00:00] Hi"}],
        "store": False,
        "stream": True,
    }
    setup.chatgpt.summarize("gpt-b", "x")
    assert setup.fake.inference[1]["body"]["model"] == "gpt-b"


@pytest.mark.parametrize(
    ("event", "message"),
    [
        ({"type": "response.incomplete", "response": {}}, "cut short"),
        (
            {
                "type": "response.failed",
                "response": {"error": {"code": "subscription_sharing_usage_limit_exceeded"}},
            },
            "usage limit",
        ),
        ({"type": "error", "code": "subscription_sharing_user_not_eligible"}, "cannot be used"),
    ],
)
def test_only_response_completed_is_success(
    setup: Setup, event: dict[str, object], message: str
) -> None:
    setup.sign_in()
    setup.fake.stream_events = [{"type": "response.output_text.delta", "delta": "half"}, event]
    with pytest.raises(SummaryError, match=message):
        setup.chatgpt.summarize("gpt-a", "x")


def test_a_stream_that_just_stops_is_an_error(setup: Setup) -> None:
    setup.sign_in()
    setup.fake.stream_events = [{"type": "response.output_text.delta", "delta": "half"}]
    with pytest.raises(SummaryError, match="interrupted"):
        setup.chatgpt.summarize("gpt-a", "x")


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (429, {"error": {"code": "subscription_sharing_usage_limit_exceeded"}}, "usage limit"),
        (401, {"detail": "no"}, "Sign in again"),
        (503, {"detail": "down"}, "not available"),
    ],
)
def test_errors_before_the_stream_are_readable(
    setup: Setup, status: int, body: dict[str, object], message: str
) -> None:
    setup.sign_in()
    setup.fake.responses_status, setup.fake.responses_body = status, body
    with pytest.raises(SummaryError, match=message):
        setup.chatgpt.summarize("gpt-a", "x")


def test_an_expired_access_token_is_renewed_and_the_refresh_token_rotates(setup: Setup) -> None:
    setup.sign_in()
    setup.chatgpt._access = ("old", 0.0)  # pyright: ignore[reportPrivateUsage]
    assert setup.chatgpt.access_token() == "access-2"
    renewal = setup.fake.token_requests[-1]
    assert renewal["grant_type"] == "refresh_token"
    assert renewal["client_id"] == "oaiapp_test"
    assert renewal["refresh_token"] == "refresh-1"
    assert setup.secrets() == {REFRESH_SECRET: "refresh-2"}
    assert setup.chatgpt.access_token() == "access-2"  # still fresh: no new request
    assert len(setup.fake.token_requests) == 2


def test_a_refresh_token_that_died_ends_the_sign_in_but_keeps_the_registration(
    setup: Setup,
) -> None:
    setup.sign_in()
    setup.chatgpt._access = None  # pyright: ignore[reportPrivateUsage]
    setup.fake.refresh_error = "refresh_token_expired"
    with pytest.raises(SummaryError, match="Sign in again"):
        setup.chatgpt.access_token()
    assert setup.secrets() == {}
    assert setup.chatgpt.email() is None
    assert set(setup.account()) == {"client_id", "host_id"}


def test_a_temporary_failure_keeps_the_sign_in(setup: Setup) -> None:
    setup.sign_in()
    setup.chatgpt._access = None  # pyright: ignore[reportPrivateUsage]
    setup.fake.refresh_error = "temporarily_unavailable"
    with pytest.raises(SummaryError, match="could not be renewed"):
        setup.chatgpt.access_token()
    assert setup.secrets() == {REFRESH_SECRET: "refresh-1"}


def test_signing_out_revokes_the_token_and_forgets_the_account(setup: Setup) -> None:
    setup.sign_in()
    assert setup.chatgpt.sign_out() is True
    assert setup.fake.revocations == [
        {"token": "refresh-1", "token_type_hint": "refresh_token", "client_id": "oaiapp_test"}
    ]
    assert setup.secrets() == {}
    assert setup.chatgpt.email() is None
    assert set(setup.account()) == {"client_id", "host_id"}
    with pytest.raises(SummaryError, match="Sign in"):
        setup.chatgpt.access_token()


def test_signing_out_says_when_openai_did_not_confirm(setup: Setup) -> None:
    setup.sign_in()
    setup.fake.revoke_status = 500
    assert setup.chatgpt.sign_out() is False
    assert setup.secrets() == {}  # it is signed out here all the same


def test_a_sign_in_waiting_for_a_closed_browser_can_be_cancelled(setup: Setup) -> None:
    opened = threading.Event()

    def closed_browser(url: str) -> None:  # the window never comes back
        opened.set()

    threading.Thread(
        target=lambda: (opened.wait(5), setup.chatgpt.cancel_sign_in()), daemon=True
    ).start()
    with pytest.raises(SummaryError, match="cancelled"):
        setup.chatgpt.sign_in(closed_browser)
    assert setup.secrets() == {}
    setup.sign_in()  # the next sign-in is not affected by the cancel
