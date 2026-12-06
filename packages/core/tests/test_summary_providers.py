from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest

from http_fixture import serve_json
from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.summary import providers
from lecture_transcriber_core.summary.prompt import SYSTEM_PROMPT, transcript_text


def test_the_transcript_goes_to_the_model_one_timed_line_per_segment() -> None:
    segments = [Segment(0, 2, " Hello "), Segment(61, 63, "World"), Segment(3725, 3730, "Late")]
    assert transcript_text(segments) == "[00:00] Hello\n[01:01] World\n[1:02:05] Late"


def test_openai_compatible_sends_the_prompt_and_the_key() -> None:
    reply: dict[str, object] = {
        "choices": [{"message": {"content": "# Done"}, "finish_reason": "stop"}]
    }
    with serve_json(reply=reply) as (url, requests):
        text = providers.summarize("openai_compatible", "gpt-x", url + "/v1/", "sk-1", "[00:00] Hi")
    assert text == "# Done"
    assert requests[0]["path"] == "/v1/chat/completions"
    assert requests[0]["headers"]["Authorization"] == "Bearer sk-1"  # pyright: ignore[reportIndexIssue]
    assert requests[0]["body"] == {
        "model": "gpt-x",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "[00:00] Hi"},
        ],
    }


def test_openai_compatible_works_without_a_key_but_needs_a_model() -> None:
    reply: dict[str, object] = {
        "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]
    }
    with serve_json(reply=reply) as (url, requests):
        providers.summarize("openai_compatible", "llama3", url, None, "x")
        assert "Authorization" not in requests[0]["headers"]  # pyright: ignore[reportOperatorIssue]
        with pytest.raises(providers.SummaryError, match="model"):
            providers.summarize("openai_compatible", "", url, None, "x")


def test_a_reply_cut_by_length_is_an_error() -> None:
    reply: dict[str, object] = {
        "choices": [{"message": {"content": "half"}, "finish_reason": "length"}]
    }
    with (
        serve_json(reply=reply) as (url, _),
        pytest.raises(providers.SummaryError, match="cut short"),
    ):
        providers.summarize("openai_compatible", "m", url, None, "x")


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "rejected"), (403, "rejected"), (429, "rate limit"), (500, "answered 500")],
)
def test_http_errors_become_readable_messages(status: int, message: str) -> None:
    with (
        serve_json(status=status, reply={"error": "boom"}) as (url, _),
        pytest.raises(providers.SummaryError, match=message),
    ):
        providers.summarize("openai_compatible", "m", url, "k", "x")


def test_an_unreachable_server_is_reported() -> None:
    with pytest.raises(providers.SummaryError, match="Could not reach"):
        providers.summarize("openai_compatible", "m", "http://127.0.0.1:9", None, "x")


def test_gemini_sends_the_key_in_a_header_and_joins_the_parts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply: dict[str, object] = {
        "candidates": [
            {"content": {"parts": [{"text": "A"}, {"text": "B"}]}, "finishReason": "STOP"}
        ]
    }
    with serve_json(reply=reply) as (url, requests):
        monkeypatch.setattr(providers, "GEMINI_BASE_URL", url + "/v1beta")
        text = providers.summarize("gemini", "", "", "g-key", "[00:00] Hi")
    assert text == "AB"
    assert (
        requests[0]["path"]
        == f"/v1beta/models/{providers.DEFAULT_MODELS['gemini']}:generateContent"
    )
    assert requests[0]["headers"]["x-goog-api-key"] == "g-key"  # pyright: ignore[reportIndexIssue]
    body: Any = requests[0]["body"]
    assert body["systemInstruction"]["parts"][0]["text"] == SYSTEM_PROMPT
    assert body["contents"][0]["parts"][0]["text"] == "[00:00] Hi"


def test_gemini_blocked_or_cut_replies_are_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    blocked: dict[str, object] = {"promptFeedback": {"blockReason": "SAFETY"}}
    cut: dict[str, object] = {
        "candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]
    }
    for reply, message in ((blocked, "SAFETY"), (cut, "cut short")):
        with serve_json(reply=reply) as (url, _):
            monkeypatch.setattr(providers, "GEMINI_BASE_URL", url)
            with pytest.raises(providers.SummaryError, match=message):
                providers.summarize("gemini", "m", "", "k", "x")


def test_a_missing_key_says_where_to_add_it() -> None:
    for provider in ("anthropic", "gemini"):
        with pytest.raises(providers.SummaryError, match="Settings > AI summaries"):
            providers.summarize(provider, "", "", None, "x")


def test_an_unknown_provider_is_an_error() -> None:
    with pytest.raises(providers.SummaryError):
        providers.summarize("none", "", "", None, "x")


class FakeStream:
    def __init__(self, message: Any) -> None:
        self._message = message

    def __enter__(self) -> "FakeStream":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def get_final_message(self) -> Any:
        return self._message


def _fake_anthropic(monkeypatch: pytest.MonkeyPatch, message: Any) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def stream(**kwargs: Any) -> FakeStream:
        seen.update(kwargs)
        return FakeStream(message)

    def client(api_key: str, timeout: float) -> Any:
        seen["api_key"] = api_key
        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))

    monkeypatch.setattr(anthropic, "Anthropic", client)
    return seen


def _message(stop_reason: str, *texts: str) -> Any:
    blocks = [SimpleNamespace(type="text", text=t) for t in texts]
    return SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="thinking"), *blocks]
    )


def test_claude_is_asked_with_the_api_key_and_a_refusal_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _fake_anthropic(monkeypatch, _message("end_turn", "# A", "B"))
    assert providers.summarize("anthropic", "", "", "sk-ant", "[00:00] Hi") == "# AB"
    assert seen["api_key"] == "sk-ant"
    assert seen["model"] == "claude-opus-5-5"
    assert seen["betas"] == ["server-side-fallback-2026-07-01"]
    assert seen["fallbacks"] == "default"
    assert seen["system"] == SYSTEM_PROMPT
    assert seen["messages"] == [{"role": "user", "content": "[00:00] Hi"}]


def test_claude_uses_the_model_from_the_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _fake_anthropic(monkeypatch, _message("end_turn", "x"))
    providers.summarize("anthropic", "claude-sonnet-5-5", "", "k", "x")
    assert seen["model"] == "claude-sonnet-5-5"


@pytest.mark.parametrize(
    ("reason", "message"), [("max_tokens", "cut short"), ("refusal", "declined")]
)
def test_claude_cut_or_declined_replies_are_errors(
    monkeypatch: pytest.MonkeyPatch, reason: str, message: str
) -> None:
    _fake_anthropic(monkeypatch, _message(reason, "x"))
    with pytest.raises(providers.SummaryError, match=message):
        providers.summarize("anthropic", "", "", "k", "x")


def test_claude_authentication_errors_are_readable(monkeypatch: pytest.MonkeyPatch) -> None:
    def client(api_key: str, timeout: float) -> Any:
        def stream(**_: Any) -> Any:
            request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
            raise anthropic.AuthenticationError(
                "bad",
                response=httpx.Response(401, request=request),  # pyright: ignore[reportArgumentType]
                body=None,
            )

        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))

    monkeypatch.setattr(anthropic, "Anthropic", client)
    with pytest.raises(providers.SummaryError, match="rejected"):
        providers.summarize("anthropic", "", "", "k", "x")
