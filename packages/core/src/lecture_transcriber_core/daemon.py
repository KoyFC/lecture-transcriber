"""The core daemon: serves the window over standard input and output.

Each line is one JSON object. The window sends requests, ``{"id": 7, "cmd": "settings.get",
"args": {}}``, and gets a reply, ``{"id": 7, "ok": true, "result": ...}`` or ``{"id": 7, "ok":
false, "error": "..."}``. Events, ``{"event": "segment", ...}``, are sent at any time. When
standard input closes (the window was closed or died) a recording in progress is stopped and
saved, and the daemon exits.
"""

import argparse
import json
import sys
import threading
import webbrowser
from collections.abc import Callable, Sequence
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any

from lecture_transcriber_core.audio.capture import AudioSource, FileSource, list_microphones
from lecture_transcriber_core.engine.devices import parse_vulkan_devices
from lecture_transcriber_core.engine.errors import EngineError, EngineNotFoundError
from lecture_transcriber_core.engine.launch import EngineLaunch, prepare_engine, probe_log
from lecture_transcriber_core.engine.locate import find_whisper_server
from lecture_transcriber_core.engines import EngineStore, ensure_whisper_server
from lecture_transcriber_core.export import render
from lecture_transcriber_core.importer import import_audio
from lecture_transcriber_core.index import Index
from lecture_transcriber_core.models import VAD_MODEL, ModelStore
from lecture_transcriber_core.paths import index_path
from lecture_transcriber_core.recorder import LiveRecording, final_pass, open_microphone
from lecture_transcriber_core.recordings import Recording, RecordingStore
from lecture_transcriber_core.secrets_store import SecretStore, SecretStoreUnavailable
from lecture_transcriber_core.settings import Settings, merge_vocabulary
from lecture_transcriber_core.subjects import DEFAULT_COLOR, SubjectStore
from lecture_transcriber_core.summary.chatgpt import ChatGpt
from lecture_transcriber_core.summary.prompt import transcript_text
from lecture_transcriber_core.summary.providers import SummaryError, summarize
from lecture_transcriber_core.transcription.streaming import StreamingRecognizer
from lecture_transcriber_core.transcription_queue import Job, State, TranscriptionQueue

Emit = Callable[[dict[str, Any]], None]
OpenSource = Callable[[Recording, str | None], AudioSource]

_SLOW_COMMANDS = {
    "install",
    "engines.install",
    "record.stop",  # waits for the chunk being transcribed
    "summary.generate",  # the provider takes a while to answer
    "chatgpt.sign_in",  # waits for the user in the browser
    "chatgpt.sign_out",
    "chatgpt.models",
}  # answered from a thread so that other requests are not held up


_KEY_NAMES = {
    "anthropic": "anthropic.api_key",
    "gemini": "gemini.api_key",
    "openai_compatible": "openai_compatible.api_key",
}


def _installed_command(variant: str) -> list[str]:
    return [str(find_whisper_server(variant))]


class Daemon:
    """Handles the window's requests. ``emit`` sends a message to the window; it may be called
    from any thread."""

    def __init__(
        self,
        emit: Emit,
        recordings: RecordingStore,
        models: ModelStore,
        index: Index,
        subjects: SubjectStore,
        command_for: Callable[[str], list[str]] = _installed_command,
        open_source: OpenSource = lambda recording, device: open_microphone(recording, device),
        engine_store: EngineStore | None = None,
        secrets: SecretStore | None = None,
    ) -> None:
        self._emit = emit
        self._recordings = recordings
        self._models = models
        self._index = index
        self._subjects = subjects
        self._command_for = command_for
        self._open_source = open_source
        self._engine_store = engine_store or EngineStore.default()
        self._secrets = secrets or SecretStore()
        self._chatgpt = ChatGpt(self._secrets)
        self._summarizing: set[str] = set()  # recordings being summarized
        self._summarizing_lock = threading.Lock()
        self._settings = Settings.load()
        self._live: LiveRecording | None = None
        self._live_recording: Recording | None = None
        self._queue = TranscriptionQueue(  # each final pass loads the model
            self._queue_changed, self._settings.queue_order == "newest_first"
        )
        self._busy: dict[str, Recording] = {}  # recording or transcribing: the one live copy
        self._resume_unfinished()
        index.sync(recordings)

    def _resume_unfinished(self) -> None:
        """Run the final pass of recordings a crash or a kill left recording or transcribing."""
        # The oldest goes into the queue first; the queue puts each one where the order says.
        for recording in sorted(self._recordings.repair_unfinished(), key=lambda r: r.meta.created):
            self._enqueue(recording, self._launch, lambda: None)

    def handle(self, request: dict[str, Any]) -> None:
        """Run one request and send its reply."""
        command = str(request.get("cmd", ""))
        handler = getattr(self, "_cmd_" + command.replace(".", "_"), None)

        def run() -> None:
            try:
                if handler is None:
                    raise ValueError(f"unknown command {command!r}")
                result = handler(**request.get("args", {}))
            except Exception as exc:
                self._emit({"id": request.get("id"), "ok": False, "error": f"{exc}"})
            else:
                self._emit({"id": request.get("id"), "ok": True, "result": result})

        if command in _SLOW_COMMANDS:
            threading.Thread(target=run, daemon=True).start()
        else:
            run()

    def shutdown(self) -> None:
        """Stop and save the recording in progress; its final pass can be run later."""
        if self._live is not None:
            self._live.stop()
            self._live = None
        self._index.close()

    # --- setup and settings ---

    def _engine_installed(self) -> bool:
        try:
            self._command_for("cpu")
        except EngineNotFoundError:
            return False
        return True

    def _installed(self, name: str | None) -> bool:
        return name is not None and self._models.is_installed(self._models.spec(name))

    def _cmd_setup_status(self) -> dict[str, Any]:
        model_ready = self._installed(self._settings.model) and self._installed(VAD_MODEL)
        return {
            "engine_installed": self._engine_installed(),
            "model_installed": model_ready,
            "settings": asdict(self._settings),
        }

    def _cmd_settings_get(self) -> dict[str, Any]:
        return asdict(self._settings)

    def _is_streaming(self, name: str | None) -> bool:
        return any(s.name == name and s.kind == "streaming" for s in self._models.specs())

    def _cmd_settings_set(self, **changes: Any) -> dict[str, Any]:
        if self._is_streaming(changes.get("model")):
            raise ValueError("a streaming model can only be the live model")
        previous = self._settings.microphone
        self._settings.update(changes)
        if self._live is not None and self._settings.microphone != previous:
            try:
                self._live.switch_microphone(self._settings.microphone)
            except Exception:
                self._settings.microphone = previous
                raise
        self._settings.save()
        self._queue.newest_first = self._settings.queue_order == "newest_first"
        return asdict(self._settings)

    def _cmd_devices_microphones(self) -> list[dict[str, Any]]:
        return [asdict(microphone) for microphone in list_microphones()]

    def _cmd_models_list(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "kind": s.kind,
                "size": self._models.size_of(s),
                "installed": self._models.is_installed(s),
                "in_use": self._use_of(s.name),
            }
            for s in self._models.specs()
            if s.name != VAD_MODEL
        ]

    def _use_of(self, name: str) -> str:
        """The setting that uses the model: ``model`` or ``live_model``; empty if none."""
        if name == self._settings.model:
            return "model"
        return "live_model" if name == self._settings.live_model else ""

    def _cmd_models_remove(self, name: str) -> None:
        """Delete a downloaded model; not one the settings use, nor the voice activity model."""
        if name == VAD_MODEL:
            raise ValueError("the voice activity model is always needed")
        if self._use_of(name):
            raise ValueError(f"{name} is in use: choose another model in Settings first")
        self._models.remove(name)

    def _progress(self, item: str) -> Callable[[int, int], None]:
        return lambda done, total: self._emit(
            {"event": "progress", "stage": "install", "item": item, "done": done, "total": total}
        )

    def _cmd_install(self, model: str) -> None:
        """Download the engine, the voice activity model and ``model``, reporting progress."""
        for variant in ("cpu", "vulkan"):
            ensure_whisper_server(variant, self._progress(f"engine-{variant}"))
        self._models.ensure_installed(VAD_MODEL, self._progress("vad"))
        self._models.ensure_installed(model, self._progress(model))
        if self._engine_store.is_installed("openvino"):
            self._models.ensure_openvino_encoder(model, self._progress(f"{model}-encoder"))

    def _cmd_engines_list(self) -> list[dict[str, Any]]:
        """The optional engines (openvino) published for this platform."""
        store = self._engine_store
        return [
            {"variant": variant, "size": remote.size, "installed": store.is_installed(variant)}
            for variant, remote in store.optional().items()
        ]

    def _cmd_engines_install(self, variant: str) -> None:
        if variant not in self._engine_store.optional():
            raise ValueError(f"there is no optional engine {variant!r}")
        self._engine_store.ensure_installed(variant, self._progress(f"engine-{variant}"))
        if variant == "openvino" and self._installed(self._settings.model):
            assert self._settings.model is not None
            model = self._settings.model
            self._models.ensure_openvino_encoder(model, self._progress(f"{model}-encoder"))

    def _cmd_engines_remove(self, variant: str) -> None:
        if variant not in self._engine_store.optional():
            raise ValueError(f"there is no optional engine {variant!r}")
        self._engine_store.remove(variant)

    def _cmd_devices_gpus(self) -> list[dict[str, Any]]:
        """The GPUs the Vulkan engine sees (none until it and the chosen model are installed)."""
        model = self._settings.model
        if not self._installed(model):
            return []
        assert model is not None
        try:
            log = probe_log(
                self._command_for("vulkan"), self._models.path_of(self._models.spec(model))
            )
        except EngineError:
            return []
        return [
            {"name": d.name, "intel": d.intel, "integrated": d.integrated}
            for d in parse_vulkan_devices(log)
        ]

    # --- recordings ---

    def _cmd_recordings_list(
        self, subject: str | None = None, unassigned: bool = False
    ) -> list[dict[str, Any]]:
        known = self._subject_looks()
        listed: list[dict[str, Any]] = []
        for meta in self._index.recordings(subject, unassigned):
            name, color = known.get(meta.subject or "", (None, None))
            listed.append(
                {
                    "id": meta.id,
                    "title": meta.title,
                    "created": meta.created,
                    "duration_s": meta.duration_s,
                    "status": meta.status,
                    "source": meta.source,
                    "subject": meta.subject if name is not None else None,
                    "subject_name": name,
                    "subject_color": color,
                }
            )
        return listed

    def _subject_looks(self) -> dict[str, tuple[str, str | None]]:
        """Map each subject id to its name and the color to show (none if colors are off)."""
        show = self._settings.subject_colors
        return {s.id: (s.name, s.color if show else None) for s in self._subjects.subjects()}

    def _cmd_search(
        self, query: str, subject: str | None = None, unassigned: bool = False
    ) -> list[dict[str, Any]]:
        titles = {meta.id: meta for meta in self._index.recordings()}
        known = self._subject_looks()
        results: list[dict[str, Any]] = []
        for hit in self._index.search(query, subject, unassigned):
            meta = titles[hit.recording_id]
            results.append(
                {
                    "id": hit.recording_id,
                    "title": meta.title,
                    "subject_color": known.get(meta.subject or "", (None, None))[1],
                    "start": hit.start,
                    "end": hit.end,
                    "text": hit.text,
                }
            )
        return results

    def _recording(self, recording_id: str) -> Recording:
        """Return the recording; one that is being written must be the same object everywhere."""
        return self._busy.get(recording_id) or self._recordings.get(recording_id)

    def _cmd_recording_get(self, id: str) -> dict[str, Any]:
        recording = self._recording(id)
        segments = [asdict(segment) for segment in recording.segments()]
        return {
            "meta": asdict(recording.meta),
            "segments": segments,
            "summary": recording.summary(),
        }

    def _cmd_export(self, id: str, format: str, path: str) -> None:
        Path(path).write_text(render(self._recording(id), format), encoding="utf-8")

    # --- AI summaries ---

    def _key_name(self, provider: str) -> str:
        if provider not in _KEY_NAMES:
            raise ValueError(f"{provider!r} does not use an API key")
        return _KEY_NAMES[provider]

    def _cmd_summary_status(self) -> dict[str, bool]:
        """Tell which providers have a key; the keys themselves never leave the daemon."""
        try:
            keys = {p: self._secrets.get(name) is not None for p, name in _KEY_NAMES.items()}
            chatgpt = self._chatgpt.email() is not None
        except SecretStoreUnavailable:
            keys, chatgpt = dict.fromkeys(_KEY_NAMES, False), False
        return {**keys, "chatgpt": chatgpt}

    def _cmd_chatgpt_account(self) -> dict[str, str | None]:
        try:
            return {"email": self._chatgpt.email()}
        except SecretStoreUnavailable:
            return {"email": None}

    def _cmd_chatgpt_sign_in(self) -> dict[str, str | None]:
        return {"email": self._chatgpt.sign_in(lambda url: webbrowser.open(url))}

    def _cmd_chatgpt_cancel_sign_in(self) -> None:
        self._chatgpt.cancel_sign_in()

    def _cmd_chatgpt_sign_out(self) -> dict[str, bool]:
        """Forget the sign-in; ``revoked`` tells whether OpenAI confirmed it."""
        return {"revoked": self._chatgpt.sign_out()}

    def _cmd_chatgpt_models(self) -> list[dict[str, str]]:
        return self._chatgpt.models()

    def _cmd_summary_set_key(self, provider: str, key: str) -> None:
        name = self._key_name(provider)
        if not key.strip():
            raise ValueError("the key is empty")
        self._secrets.set(name, key.strip())

    def _cmd_summary_clear_key(self, provider: str) -> None:
        self._secrets.delete(self._key_name(provider))

    def _cmd_summary_generate(self, id: str) -> dict[str, str]:
        """Summarize the final transcript of a recording with the provider in the settings."""
        provider = self._settings.summary_provider
        if provider == "none":
            raise ValueError("Choose an AI provider in Settings")
        if provider not in self._settings.summary_consent:
            raise ValueError("Accept sending transcripts to this provider first")
        recording = self._recording(id)
        if recording.meta.status != "done":
            raise ValueError("Wait for the final transcript")
        segments = recording.segments()
        if not segments:
            raise ValueError("This recording has no text to summarize")
        with self._summarizing_lock:
            if id in self._summarizing:
                raise ValueError("This recording is already being summarized")
            self._summarizing.add(id)
        self._emit({"event": "summary", "id": id, "status": "generating"})
        try:
            prompt = transcript_text(segments)
            if provider == "chatgpt":
                text = self._chatgpt.summarize(self._settings.summary_model, prompt)
            else:
                text = summarize(
                    provider,
                    self._settings.summary_model,
                    self._settings.summary_base_url,
                    self._secrets.get(_KEY_NAMES[provider]),
                    prompt,
                )
            recording.write_summary(text)
        except (SummaryError, SecretStoreUnavailable) as exc:
            self._emit({"event": "summary", "id": id, "status": "failed", "error": f"{exc}"})
            raise
        finally:
            with self._summarizing_lock:
                self._summarizing.discard(id)
        self._emit({"event": "summary", "id": id, "status": "done"})
        return {"summary": text}

    # --- subjects ---

    def _cmd_subjects_list(self) -> list[dict[str, Any]]:
        return [asdict(subject) for subject in self._subjects.subjects()]

    def _cmd_subjects_create(self, name: str, color: str | None = DEFAULT_COLOR) -> dict[str, Any]:
        return asdict(self._subjects.create(name, color))

    def _cmd_subjects_update(self, id: str, **changes: Any) -> dict[str, Any]:
        return asdict(self._subjects.update(id, changes))

    def _cmd_subjects_delete(self, id: str) -> None:
        for recording_id in self._index.ids_with_subject(id):
            self._set_subject(recording_id, None)
        self._subjects.delete(id)

    def _cmd_recording_set_subject(self, id: str, subject: str | None) -> None:
        if subject is not None:
            self._subjects.get(subject)
        self._set_subject(id, subject)

    def _set_subject(self, recording_id: str, subject: str | None) -> None:
        recording = self._recording(recording_id)
        recording.meta.subject = subject
        recording.save_meta()
        self._index.update(recording)

    def _cmd_recording_rename(self, id: str, title: str) -> None:
        title = title.strip()
        if not title:
            raise ValueError("the title cannot be empty")
        recording = self._recording(id)
        recording.meta.title = title
        recording.save_meta()
        self._status(recording, recording.meta.status)
        self._queue_changed(self._queue.state())

    def _cmd_recording_delete(self, id: str) -> None:
        recording_now = self._live_recording if self._live is not None else None
        if recording_now is not None and recording_now.meta.id == id:
            raise ValueError("this recording is in progress")
        queued = {item["id"]: item["state"] for item in self._queue.state()["items"]}
        if queued.get(id) == "running":
            raise ValueError("this recording is being transcribed")
        if id in queued:
            self._queue.remove(id)
        self._busy.pop(id, None)
        self._recordings.delete(id)
        self._index.remove(id)
        self._emit({"event": "status", "id": id, "status": "deleted"})
        self._queue_changed(self._queue.state())

    def _launch(self, model_name: str | None = None) -> EngineLaunch:
        settings = self._settings
        if settings.model is None:
            raise ValueError("choose a model first")
        chosen = model_name or settings.model
        for name in (chosen, VAD_MODEL):
            if not self._installed(name):
                raise ValueError(f"model {name} is not installed")
        model, vad = (self._models.path_of(self._models.spec(n)) for n in (chosen, VAD_MODEL))
        return prepare_engine(settings.device, model, vad, self._command_for)

    def _launch_for_live_text(self, launch: EngineLaunch) -> EngineLaunch:
        """The engine for the text shown while recording: the live model if one is set."""
        live_model = self._settings.live_model
        if (
            live_model is None
            or live_model == self._settings.model
            or self._is_streaming(live_model)
        ):
            return launch
        return self._launch(live_model)

    def _streaming_recognizer(self) -> Callable[[], StreamingRecognizer] | None:
        """The recognizer that gives the live text, if the live model is a streaming one that is
        installed; otherwise the live text comes from Whisper."""
        live_model = self._settings.live_model
        if (
            live_model is None
            or not self._is_streaming(live_model)
            or not self._installed(live_model)
        ):
            return None
        folder = self._models.path_of(self._models.spec(live_model)).parent
        language = self._settings.language
        return partial(StreamingRecognizer, folder, "auto" if language == "es+en" else language)

    def _vocabulary_of(self, subject: str | None) -> str:
        """The terms of ``subject`` followed by the general ones."""
        own = self._subjects.get(subject).vocabulary if subject is not None else ""
        return merge_vocabulary(own, self._settings.vocabulary)

    def _new_recording(
        self, title: str, source: str, launch: EngineLaunch, subject: str | None
    ) -> Recording:
        recording = self._recordings.create(title, source)
        meta = recording.meta
        meta.subject = subject
        meta.language, meta.vocabulary = self._settings.language, self._vocabulary_of(subject)
        meta.model, meta.device = self._settings.model or "", launch.description
        recording.save_meta()
        self._index.update(recording)
        self._busy[meta.id] = recording
        return recording

    def _cmd_record_start(
        self, title: str = "Recording", subject: str | None = None
    ) -> dict[str, str]:
        if self._live is not None:
            raise ValueError("a recording is already in progress")
        if subject is not None:
            self._subjects.get(subject)
        launch = self._launch()
        recording = self._new_recording(title, "mic", launch, subject)
        source = self._open_source(recording, self._settings.microphone)
        text_launch = self._launch_for_live_text(launch)
        live = LiveRecording(
            source,
            recording,
            text_launch.make,
            self._settings.language,
            self._emit,
            self._streaming_recognizer(),
            recording.meta.vocabulary,
        )
        live.start()
        self._live, self._live_recording = live, recording
        return {"id": recording.meta.id}

    def _cmd_record_stop(self) -> dict[str, str]:
        """Save the recording; it waits as ``pending`` until ``recording.retry`` queues it."""
        live, recording = self._live, self._live_recording
        if live is None or recording is None:
            raise ValueError("there is no recording in progress")
        live.stop()
        self._live = None
        self._leave_pending(recording)
        return {"id": recording.meta.id, "title": recording.meta.title}

    def _cmd_import(
        self, path: str, title: str | None = None, subject: str | None = None
    ) -> dict[str, str]:
        source = Path(path)
        if not source.is_file():
            raise FileNotFoundError(f"{path} does not exist")
        if subject is not None:
            self._subjects.get(subject)
        launch = self._launch()
        recording = self._new_recording(title or source.stem, "import", launch, subject)
        self._enqueue(
            recording, lambda: launch, lambda: import_audio(source, recording, self._emit)
        )
        return {"id": recording.meta.id}

    def _cmd_recording_retry(self, id: str) -> None:
        recording = self._recording(id)
        if (
            recording.meta.status not in ("transcribing", "failed", "pending")
            or not recording.wav_path.exists()
        ):
            raise ValueError("this recording has nothing left to transcribe")
        self._enqueue(recording, self._launch, lambda: None)

    def _cmd_queue_list(self) -> State:
        return self._queue_state(self._queue.state())

    def _queue_state(self, state: State) -> State:
        """The queue plus the recordings left out of it (``pending``), newest first."""
        rows = {row["id"]: row for row in self._cmd_recordings_list()}
        pending = [
            {"id": meta.id, "title": meta.title}
            for meta in self._index.recordings()
            if meta.status == "pending"
        ]
        return {
            **state,
            "items": [self._described(item, rows) for item in state["items"]],
            "pending": [self._described(item, rows) for item in pending],
        }

    @staticmethod
    def _described(item: dict[str, Any], rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """``item`` plus the date, length and subject of its recording, to tell titles apart."""
        row = rows.get(item["id"], {})
        return {
            **item,
            **{
                key: row.get(key)
                for key in ("created", "duration_s", "subject", "subject_name", "subject_color")
            },
        }

    def _cmd_queue_remove(self, id: str) -> None:
        """Leave a waiting recording out of the queue until ``recording.retry`` queues it."""
        recording = self._recording(id)
        if not recording.wav_path.exists():  # an import is decoded when its turn comes
            raise ValueError("this recording cannot be taken out until its audio is ready")
        self._queue.remove(id)
        self._leave_pending(recording)

    def _leave_pending(self, recording: Recording) -> None:
        recording.meta.status = "pending"
        recording.save_meta()
        self._busy.pop(recording.meta.id, None)
        self._status(recording, "pending")
        self._queue_changed(self._queue.state())

    def _cmd_queue_move(self, id: str, position: int) -> None:
        self._queue.move(id, position)

    def _cmd_queue_hold(self) -> None:
        self._queue.hold()

    def _cmd_queue_release(self) -> None:
        self._queue.release()

    def _queue_changed(self, state: State) -> None:
        self._emit({"event": "queue", **self._queue_state(state)})

    def _enqueue(
        self,
        recording: Recording,
        launch: Callable[[], EngineLaunch],
        prepare: Callable[[], None],
    ) -> None:
        """Queue the final pass of ``recording`` (after ``prepare``); ``launch`` runs when its turn
        comes, and a recording that cannot be transcribed is marked failed instead."""
        meta = recording.meta

        def run() -> None:
            try:
                prepare()
                self._status(recording, "transcribing")
                final_pass(recording, launch().make, meta.language, self._emit, meta.vocabulary)
            except Exception as exc:
                meta.status, meta.error = "failed", str(exc)
                recording.save_meta()
                self._emit({"event": "error", "message": f"{meta.title}: {exc}"})
            self._status(recording, meta.status)
            self._busy.pop(meta.id, None)

        previous = meta.status
        meta.status = "transcribing"
        recording.save_meta()
        self._busy[meta.id] = recording
        self._index.update(recording)
        try:
            self._queue.add(Job(recording, run))
        except ValueError:
            meta.status = previous
            recording.save_meta()
            self._index.update(recording)
            raise
        self._status(recording, "transcribing")

    def _status(self, recording: Recording, status: str) -> None:
        self._index.update(recording)
        self._emit({"event": "status", "id": recording.meta.id, "status": status})


def _line_writer() -> Emit:
    lock = threading.Lock()

    def emit(message: dict[str, Any]) -> None:
        with lock:
            sys.stdout.write(json.dumps(message) + "\n")
            sys.stdout.flush()

    return emit


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lecture-transcriber-daemon")
    parser.add_argument(
        "--input", type=Path, help="test hook: play this WAV instead of the microphone"
    )
    parser.add_argument("--speed", type=float, default=1.0, help="test hook: speed of --input")
    args = parser.parse_args(argv)
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    emit = _line_writer()

    def open_source(recording: Recording, device: str | None) -> AudioSource:
        if args.input:
            return FileSource(args.input, args.speed)
        return open_microphone(recording, device)

    daemon = Daemon(
        emit,
        RecordingStore.default(),
        ModelStore.default(),
        Index(index_path()),
        SubjectStore.default(),
        open_source=open_source,
    )
    for line in sys.stdin:
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            emit({"event": "error", "message": "that line is not valid JSON"})
            continue
        daemon.handle(request)
    daemon.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
