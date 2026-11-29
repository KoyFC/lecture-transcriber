"""Measure the installed size of the app and the RAM of any command.

Usage:
  python tools/measure_footprint.py size <folder>
  python tools/measure_footprint.py ram <seconds> <command> [args...]

``ram`` runs the command, waits for ``warmup`` seconds, samples the memory of the command and
all its child processes for ``seconds`` seconds and prints the average and the peak, in MB.
USS is the memory only that process uses; PSS (Linux only) also counts a fair share of the
memory it shares with others.
"""

import shutil
import sys
import tempfile
import time
from pathlib import Path

import psutil

MB = 1_000_000
WARMUP_S = 3
SAMPLE_INTERVAL_S = 0.25
LARGEST_FILES = 15


def report_size(folder: Path) -> None:
    files = sorted(
        (f for f in folder.rglob("*") if f.is_file() and not f.is_symlink()),
        key=lambda f: f.stat().st_size,
        reverse=True,
    )
    total = sum(f.stat().st_size for f in files)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(shutil.make_archive(str(Path(tmp) / "app"), "zip", folder))
        zipped = archive.stat().st_size
    print(f"installed size: {total / MB:.1f} MB in {len(files)} files; zip: {zipped / MB:.1f} MB")
    for f in files[:LARGEST_FILES]:
        print(f"  {f.stat().st_size / MB:8.1f} MB  {f.relative_to(folder)}")


def memory_now(root: psutil.Process) -> tuple[int, int]:
    """Return (USS, PSS) in bytes summed over ``root`` and its descendants."""
    uss = pss = 0
    for process in [root, *root.children(recursive=True)]:
        try:
            info = process.memory_full_info()
        except psutil.NoSuchProcess:
            continue
        uss += info.uss
        pss += getattr(info, "pss", 0)
    return uss, pss


def report_ram(seconds: float, command: list[str]) -> None:
    root = psutil.Popen(command)
    try:
        time.sleep(WARMUP_S)
        samples = []
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and root.is_running():
            samples.append(memory_now(root))
            time.sleep(SAMPLE_INTERVAL_S)
    finally:
        for process in [*root.children(recursive=True), root]:
            process.terminate()
    if not samples:
        sys.exit("the command ended before it could be sampled")
    for index, name in enumerate(["USS", "PSS"]):
        values = [s[index] / MB for s in samples]
        if max(values) > 0:
            print(f"{name}: average {sum(values) / len(values):.1f} MB, peak {max(values):.1f} MB")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["size", folder]:
            report_size(Path(folder))
        case ["ram", seconds, *command] if command:
            report_ram(float(seconds), command)
        case _:
            sys.exit(__doc__)
