"""Shared helpers: process running, harness errors, scratch dirs."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXIT_PASS, EXIT_FAIL, EXIT_HARNESS = 0, 1, 2

SCRATCH_MAX_AGE_SECONDS = 7 * 86400


def stage_timeout():
    try:
        return int(os.environ.get("SHIPGATE_STAGE_TIMEOUT", "1800"))
    except ValueError:
        return 1800


def die_harness(message):
    print(f"shipgate: harness error: {message}", file=sys.stderr)
    sys.exit(EXIT_HARNESS)


def run(cmd, timeout=None, **kwargs):
    timeout = timeout or stage_timeout()
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              errors="replace", timeout=timeout, **kwargs)
    except subprocess.TimeoutExpired:
        die_harness(f"command timed out after {timeout}s: {' '.join(cmd)} — "
                    "raise SHIPGATE_STAGE_TIMEOUT if the build legitimately "
                    "needs longer")


def relativize(path):
    try:
        return str(Path(path).relative_to(Path.cwd()))
    except ValueError:
        return path


def make_scratch_dir():
    base = Path(tempfile.gettempdir()) / "shipgate"
    # Prune only our own namespace: run dirs older than a week.
    if base.is_dir():
        cutoff = time.time() - SCRATCH_MAX_AGE_SECONDS
        for old in base.iterdir():
            try:
                if old.is_dir() and old.stat().st_mtime < cutoff:
                    shutil.rmtree(old, ignore_errors=True)
            except OSError:
                pass
    scratch = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch
