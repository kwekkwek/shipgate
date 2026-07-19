"""Shared helpers: process running, harness errors, scratch dirs."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXIT_PASS, EXIT_FAIL, EXIT_HARNESS = 0, 1, 2


def die_harness(message):
    print(f"validate: harness error: {message}", file=sys.stderr)
    sys.exit(EXIT_HARNESS)


def run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def relativize(path):
    try:
        return str(Path(path).relative_to(Path.cwd()))
    except ValueError:
        return path


def make_scratch_dir():
    scratch = (Path(tempfile.gettempdir()) / "ios-validate"
               / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch
