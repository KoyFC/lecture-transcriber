"""Regenerate catalog/models.json from the Hugging Face API (sizes and SHA-256)."""

import json
import urllib.request
from pathlib import Path

REPO = "ggerganov/whisper.cpp"
NAMES = ["tiny", "tiny.en", "base", "base.en", "small", "medium", "large-v3-turbo"]
OUT = (
    Path(__file__).resolve().parents[1]
    / "packages/core/src/lecture_transcriber_core/catalog/models.json"
)


def fetch(url: str) -> object:
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


def main() -> None:
    info = fetch(f"https://huggingface.co/api/models/{REPO}")
    revision = info["sha"]  # type: ignore[index]
    files = {
        f["path"]: f for f in fetch(f"https://huggingface.co/api/models/{REPO}/tree/{revision}")
    }  # type: ignore[union-attr]
    models = []
    for name in NAMES:
        filename = f"ggml-{name}.bin"
        entry = files[filename]
        models.append(
            {
                "name": name,
                "filename": filename,
                "url": f"https://huggingface.co/{REPO}/resolve/{revision}/{filename}",
                "size": entry["size"],
                "sha256": entry["lfs"]["oid"],
            }
        )
    OUT.write_text(
        json.dumps({"revision": revision, "models": models}, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {len(models)} models pinned to {revision}")


if __name__ == "__main__":
    main()
