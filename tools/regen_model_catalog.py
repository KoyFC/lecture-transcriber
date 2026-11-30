"""Regenerate catalog/models.json from the Hugging Face API (sizes and SHA-256)."""

import hashlib
import json
import urllib.request
from pathlib import Path

REPO = "ggerganov/whisper.cpp"
NAMES = ["tiny", "tiny.en", "base", "base.en", "small", "medium", "large-v3-turbo"]
VAD_REPO = "ggml-org/whisper-vad"  # voice activity detection, used by every transcription
VAD_NAME = "silero-v5.1.2"
OPENVINO_ENCODER = "openvino_encoder_model"  # the .xml and .bin of OpenVINO/whisper-<name>-fp16-ov
OUT = (
    Path(__file__).resolve().parents[1]
    / "packages/core/src/lecture_transcriber_core/catalog/models.json"
)


def fetch(url: str) -> object:
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


def fetch_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def encoder_entry(name: str) -> dict[str, dict[str, object]]:
    """The OpenVINO encoder of a model: two files of an OpenVINO repository, pinned."""
    repo = f"OpenVINO/whisper-{name}-fp16-ov"
    revision = fetch(f"https://huggingface.co/api/models/{repo}")["sha"]  # type: ignore[index]
    files = {
        f["path"]: f
        for f in fetch(f"https://huggingface.co/api/models/{repo}/tree/{revision}")  # type: ignore[union-attr]
    }
    entry = {}
    for extension in ("xml", "bin"):
        filename = f"{OPENVINO_ENCODER}.{extension}"
        url = f"https://huggingface.co/{repo}/resolve/{revision}/{filename}"
        listed = files[filename]
        # Small files are not in LFS, so the API has no SHA-256 for them: hash the download.
        sha256 = (
            listed["lfs"]["oid"]
            if "lfs" in listed
            else hashlib.sha256(fetch_bytes(url)).hexdigest()
        )
        entry[extension] = {"url": url, "size": listed["size"], "sha256": sha256}
    return entry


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
                "openvino_encoder": encoder_entry(name),
            }
        )
    vad_revision = fetch(f"https://huggingface.co/api/models/{VAD_REPO}")["sha"]  # type: ignore[index]
    vad_filename = f"ggml-{VAD_NAME}.bin"
    vad_files = {
        f["path"]: f
        for f in fetch(f"https://huggingface.co/api/models/{VAD_REPO}/tree/{vad_revision}")  # type: ignore[union-attr]
    }
    models.append(
        {
            "name": VAD_NAME,
            "filename": vad_filename,
            "url": f"https://huggingface.co/{VAD_REPO}/resolve/{vad_revision}/{vad_filename}",
            "size": vad_files[vad_filename]["size"],
            "sha256": vad_files[vad_filename]["lfs"]["oid"],
        }
    )
    OUT.write_text(
        json.dumps({"revision": revision, "models": models}, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {len(models)} models pinned to {revision}")


if __name__ == "__main__":
    main()
