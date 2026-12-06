"""The few settings the user can change, kept in one JSON file."""

import json
from dataclasses import asdict, dataclass, field, fields
from typing import Any, cast

from lecture_transcriber_core.engine.launch import DEVICES
from lecture_transcriber_core.files import write_json_atomically
from lecture_transcriber_core.paths import data_dir

APPEARANCES = ("system", "light", "dark")
QUEUE_ORDERS = ("oldest_first", "newest_first")
SCROLL_SPEEDS = ("slow", "normal", "fast", "very_fast")
SUMMARY_PROVIDERS = ("none", "chatgpt", "anthropic", "gemini", "openai_compatible")
MAX_VOCABULARY_CHARS = 300  # it shares Whisper's prompt with the text so far


def merge_vocabulary(*lists: str) -> str:
    """Join comma-separated term lists, without repeats, keeping what fits the prompt."""
    merged: list[str] = []
    for term in (t.strip() for text in lists for t in text.split(",")):
        if not term or term.casefold() in {m.casefold() for m in merged}:
            continue
        if len(", ".join([*merged, term])) > MAX_VOCABULARY_CHARS:
            break
        merged.append(term)
    return ", ".join(merged)


@dataclass(slots=True)
class Settings:
    microphone: str | None = None  # None: the system default
    language: str = "auto"  # a code, "auto", or codes joined with "+" such as "es+en"
    vocabulary: str = ""  # words the transcript should spell as written, such as technical terms
    model: str | None = None  # None until the first-run wizard has picked one
    live_model: str | None = None  # a faster model for the text shown while recording; None: model
    device: str = "auto"  # one of DEVICES
    subject_colors: bool = True
    appearance: str = "system"  # one of APPEARANCES
    queue_order: str = "oldest_first"  # one of QUEUE_ORDERS: which waiting transcription runs next
    scroll_speed: str = "normal"  # one of SCROLL_SPEEDS: how far a touchpad moves the lists
    summary_provider: str = "none"  # one of SUMMARY_PROVIDERS
    summary_model: str = ""  # empty: the provider's default
    summary_base_url: str = ""  # only for openai_compatible, such as http://localhost:11434/v1
    summary_consent: list[str] = field(default_factory=list[str])  # providers the user accepted

    def update(self, changes: dict[str, Any]) -> None:
        """Apply ``changes``; raises ``ValueError`` for an unknown setting or a bad value."""
        unknown = set(changes) - {f.name for f in fields(self)}
        if unknown:
            raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
        if changes.get("device", self.device) not in DEVICES:
            raise ValueError(f"device must be one of {', '.join(DEVICES)}")
        if changes.get("appearance", self.appearance) not in APPEARANCES:
            raise ValueError(f"appearance must be one of {', '.join(APPEARANCES)}")
        if changes.get("queue_order", self.queue_order) not in QUEUE_ORDERS:
            raise ValueError(f"queue_order must be one of {', '.join(QUEUE_ORDERS)}")
        if changes.get("scroll_speed", self.scroll_speed) not in SCROLL_SPEEDS:
            raise ValueError(f"scroll_speed must be one of {', '.join(SCROLL_SPEEDS)}")
        if changes.get("summary_provider", self.summary_provider) not in SUMMARY_PROVIDERS:
            raise ValueError(f"summary_provider must be one of {', '.join(SUMMARY_PROVIDERS)}")
        base_url = changes.get("summary_base_url", self.summary_base_url)
        if base_url and not base_url.startswith(("http://", "https://")):
            raise ValueError("summary_base_url must start with http:// or https://")
        consent = changes.get("summary_consent", self.summary_consent)
        if not isinstance(consent, list) or not set(cast(list[str], consent)) <= set(
            SUMMARY_PROVIDERS
        ):
            raise ValueError("summary_consent must be a list of summary providers")
        if len(changes.get("vocabulary", self.vocabulary)) > MAX_VOCABULARY_CHARS:
            raise ValueError(f"vocabulary must have at most {MAX_VOCABULARY_CHARS} characters")
        for name, value in changes.items():
            setattr(self, name, value)

    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        settings = cls()
        if path.exists():
            settings.update(json.loads(path.read_text(encoding="utf-8")))
        return settings

    def save(self) -> None:
        data_dir().mkdir(parents=True, exist_ok=True)
        write_json_atomically(data_dir() / "settings.json", asdict(self))
