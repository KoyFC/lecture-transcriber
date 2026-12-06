"""One function per AI provider, each turning a transcript into a Markdown summary."""

from typing import Any

import anthropic
import httpx

from lecture_transcriber_core.summary.prompt import SYSTEM_PROMPT

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "gemini": "gemini-flash-latest",
    "openai_compatible": "",
    "chatgpt": "",
}
OPENAI_BASE_URL = "https://api.openai.com/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT = httpx.Timeout(600.0, connect=15.0)  # a long lecture can take minutes
CUT_SHORT = "The summary was cut short because it got too long; try another model"


class SummaryError(Exception):
    """A readable reason the summary could not be made, shown to the user as it is."""


def summarize(provider: str, model: str, base_url: str, secret: str | None, transcript: str) -> str:
    """Return the summary of ``transcript`` in Markdown; raises ``SummaryError``."""
    if provider == "anthropic":
        return _anthropic(model or DEFAULT_MODELS[provider], _key(provider, secret), transcript)
    if provider == "gemini":
        return _gemini(model or DEFAULT_MODELS[provider], _key(provider, secret), transcript)
    if provider == "openai_compatible":
        return _openai_compatible(model, base_url, secret, transcript)
    raise SummaryError(f"Choose an AI provider in Settings ({provider!r} cannot summarize)")


def _key(provider: str, secret: str | None) -> str:
    if not secret:
        raise SummaryError(f"Add your {_NAMES[provider]} API key in Settings > AI summaries")
    return secret


_NAMES = {"anthropic": "Claude", "gemini": "Gemini", "openai_compatible": "OpenAI-compatible"}


def _status_error(provider: str, status: int, body: str) -> SummaryError:
    if status in (401, 403):
        return SummaryError(f"{_NAMES[provider]} rejected the API key")
    if status == 429:
        return SummaryError(f"{_NAMES[provider]}'s rate limit was reached; try again later")
    return SummaryError(f"{_NAMES[provider]} answered {status}: {body.strip()[:300]}")


def _anthropic(model: str, key: str, transcript: str) -> str:
    client = anthropic.Anthropic(api_key=key, timeout=600.0)
    try:
        with client.beta.messages.stream(
            model=model,
            max_tokens=64000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # another model answers if this one declines
            output_config={"effort": "medium"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": transcript}],
        ) as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise _status_error("anthropic", 401, "") from exc
    except anthropic.RateLimitError as exc:
        raise _status_error("anthropic", 429, "") from exc
    except anthropic.APIStatusError as exc:
        raise _status_error("anthropic", exc.status_code, exc.message) from exc
    except anthropic.APIConnectionError as exc:
        raise SummaryError("Could not reach Claude") from exc
    if message.stop_reason == "max_tokens":
        raise SummaryError(CUT_SHORT)
    if message.stop_reason == "refusal":
        raise SummaryError("Claude declined to summarize this transcript")
    return "".join(block.text for block in message.content if block.type == "text")


def _post(provider: str, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
    try:
        response = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise SummaryError(f"Could not reach {_NAMES[provider]}") from exc
    if response.status_code != 200:
        raise _status_error(provider, response.status_code, response.text)
    return response.json()


def _gemini(model: str, key: str, transcript: str) -> str:
    data = _post(
        "gemini",
        f"{GEMINI_BASE_URL}/models/{model}:generateContent",
        {"x-goog-api-key": key},
        {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": transcript}]}],
            "generationConfig": {"maxOutputTokens": 32768},
        },
    )
    candidates = data.get("candidates")
    if not candidates:
        reason = data.get("promptFeedback", {}).get("blockReason", "no reason given")
        raise SummaryError(f"Gemini returned no summary (blocked: {reason})")
    if candidates[0].get("finishReason") == "MAX_TOKENS":
        raise SummaryError(CUT_SHORT)
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts)


def _openai_compatible(model: str, base_url: str, secret: str | None, transcript: str) -> str:
    if not model:
        raise SummaryError("Choose a model in Settings > AI summaries")
    headers = {"Authorization": f"Bearer {secret}"} if secret else {}
    data = _post(
        "openai_compatible",
        f"{(base_url or OPENAI_BASE_URL).rstrip('/')}/chat/completions",
        headers,
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": transcript},
            ],
        },
    )
    choice = data["choices"][0]
    if choice.get("finish_reason") == "length":
        raise SummaryError(CUT_SHORT)
    return choice["message"]["content"] or ""
