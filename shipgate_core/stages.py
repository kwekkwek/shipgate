"""Stage definitions. Tiers map to stage sequences; lint is harness-level
(SwiftLint is build-system independent), the rest belong to the adapter."""

import json
import shutil

from .util import relativize, run

TIERS = {
    "quick": ("lint", "build"),
    "full": ("lint", "build", "test"),
    "ui": ("lint", "build", "test", "snapshot"),
}


def lint_command():
    return ["swiftlint", "lint", "--quiet", "--reporter", "json"]


def parse_swiftlint(data):
    """Parse `swiftlint lint --reporter json` output (a list of violations)."""
    issues = []
    for item in data:
        message = item.get("reason", "(no message)")
        if item.get("rule_id"):
            message += f" ({item['rule_id']})"
        issues.append({
            "file": relativize(item.get("file", "<unknown>")),
            "line": item.get("line") or 0,
            "col": item.get("character") or 0,
            "severity": (item.get("severity") or "warning").lower(),
            "message": message,
            "source": "lint",
        })
    return issues


def run_lint(notes):
    if shutil.which("swiftlint") is None:
        notes.append("swiftlint not installed — lint skipped")
        return []
    proc = run(lint_command())
    try:
        return parse_swiftlint(json.loads(proc.stdout or "[]"))
    except json.JSONDecodeError:
        notes.append(f"swiftlint output was not JSON (exit {proc.returncode}) — lint skipped")
        return []
