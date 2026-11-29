"""The core package must stay free of any UI dependency."""

import subprocess
import sys
import tomllib
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]


def test_importing_core_loads_no_qt_modules() -> None:
    code = (
        "import sys, lecture_transcriber_core, lecture_transcriber_core.cli;"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
        "{'PySide6', 'shiboken6', 'PyQt5', 'PyQt6', 'lecture_transcriber_app'});"
        "print(','.join(bad)); raise SystemExit(1 if bad else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, f"UI modules imported by core: {result.stdout.strip()}"


def test_core_declares_no_ui_dependency() -> None:
    data = tomllib.loads((CORE_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(data["project"]["dependencies"]).lower()
    for forbidden in ("pyside", "pyqt", "shiboken", "lecture-transcriber-app"):
        assert forbidden not in deps
