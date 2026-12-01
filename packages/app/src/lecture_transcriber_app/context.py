"""The objects QML uses by name."""

from PySide6.QtCore import QObject

from lecture_transcriber_app.actions import Actions
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.models import RecordingsModel, SearchModel, TranscriptModel
from lecture_transcriber_app.queue_controller import QueueController
from lecture_transcriber_app.recorder_controller import RecorderController
from lecture_transcriber_app.settings_controller import SettingsController
from lecture_transcriber_app.subjects_controller import SubjectsController
from lecture_transcriber_app.wizard_controller import WizardController


HISTORY_SIZE = 20  # the transcriptions the Queue page lists as history


def context_objects(core: CoreClient) -> dict[str, QObject]:
    """Create what QML sees. The caller must keep the result alive, or QML sees null."""
    recordings = RecordingsModel(core)
    latest = RecordingsModel(core)  # unfiltered, for Home: the list the user filters is another
    history = RecordingsModel(core, status="done", limit=HISTORY_SIZE)  # for the Queue page
    transcript = TranscriptModel(core)
    subjects = SubjectsController(core)
    subjects.changed.connect(recordings.refresh)
    subjects.changed.connect(latest.refresh)
    subjects.changed.connect(history.refresh)
    transcript.subjectChanged.connect(recordings.refresh)
    transcript.subjectChanged.connect(latest.refresh)
    transcript.subjectChanged.connect(history.refresh)
    actions = Actions(core)
    actions.recordingsChanged.connect(recordings.refresh)
    actions.recordingsChanged.connect(latest.refresh)
    actions.recordingsChanged.connect(history.refresh)
    return {
        "core": core,
        "recordings": recordings,
        "latest": latest,
        "history": history,
        "transcript": transcript,
        "subjects": subjects,
        "search": SearchModel(core),
        "actions": actions,
        "recorder": RecorderController(core),
        "queue": QueueController(core),
        "settings": SettingsController(core),
        "setup": WizardController(core),
    }
