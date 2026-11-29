"""Which model the first-run wizard suggests."""

QUALITIES = ("fast", "balanced", "accurate")

# "accurate" is for computers with a dedicated GPU: on the CPU the larger models cannot keep up
# with a live recording (small already runs at about 0.13 times real time on a 16-core CPU).
_MODELS = {"fast": "tiny", "balanced": "small", "accurate": "large-v3-turbo"}


def recommend_model(language: str, quality: str) -> str:
    """Return the name of the model that suits ``language`` and ``quality``."""
    if quality not in _MODELS:
        raise ValueError(f"quality must be one of {', '.join(QUALITIES)}")
    model = _MODELS[quality]
    return "tiny.en" if model == "tiny" and language == "en" else model
