"""Errors raised while running the transcription engine."""


class EngineError(Exception):
    """Base class of all engine errors."""


class EngineNotFoundError(EngineError):
    """No whisper-server binary is available."""


class EngineStartError(EngineError):
    """whisper-server did not become ready."""


class EngineCrashedError(EngineError):
    """whisper-server died while it was in use."""


class EngineHungError(EngineError):
    """whisper-server did not answer a transcription request in time."""


class EngineUnavailableError(EngineError):
    """whisper-server keeps failing, so transcription cannot go on for now."""


class InferenceError(EngineError):
    """whisper-server answered a transcription request with an error."""
