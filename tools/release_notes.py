"""Print the CHANGELOG.md section of a version: the body of its GitHub release.

Usage: python tools/release_notes.py <version>   (for example 0.1.0)
"""

import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def release_notes(changelog: str, version: str) -> str:
    """Return the text under the ``## v<version>`` heading, with or without a date after it."""
    notes: list[str] = []
    in_section = False
    for line in changelog.splitlines():
        if line.startswith("## "):
            in_section = line.split()[1] == f"v{version}"
        elif in_section:
            notes.append(line)
    return "\n".join(notes).strip()


if __name__ == "__main__":
    notes = release_notes(CHANGELOG.read_text(encoding="utf-8"), sys.argv[1])
    if not notes:
        sys.exit(f"CHANGELOG.md has no section for v{sys.argv[1]}")
    print(notes)
