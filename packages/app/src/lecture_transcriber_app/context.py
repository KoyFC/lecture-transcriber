"""The objects QML uses by name."""

from PySide6.QtCore import QObject

from lecture_transcriber_app.actions import Actions
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.models import RecordingsModel, TranscriptModel
from lecture_transcriber_app.recorder_controller import RecorderController
from lecture_transcriber_app.settings_controller import SettingsController
from lecture_transcriber_app.wizard_controller import WizardController


def context_objects(core: CoreClient) -> dict[str, QObject]:
    """Create what QML sees. The caller must keep the result alive, or QML sees null."""
    return {
        "core": core,
        "recordings": RecordingsModel(core),
        "transcript": TranscriptModel(core),
        "actions": Actions(core),
        "recorder": RecorderController(core),
        "settings": SettingsController(core),
        "setup": WizardController(core),
    }
