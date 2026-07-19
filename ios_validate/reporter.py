"""Normalized output: human summary + --json mode.

Issue shape everywhere in the harness:
{file, line, col, severity: error|warning, message, source: build|lint|test}
"""

import json
import sys

from .util import EXIT_FAIL, EXIT_PASS


def build_result(tier, adapter, issues, notes, artifacts, failed=False,
                 max_shown=20):
    issues = sorted(issues, key=lambda i: (i["severity"] != "error",
                                           i["file"], i["line"], i["col"]))
    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    failed = failed or errors > 0
    return {
        "tier": tier,
        "adapter": adapter,
        "status": "fail" if failed else "pass",
        "exit_code": EXIT_FAIL if failed else EXIT_PASS,
        "counts": {"errors": errors, "warnings": warnings,
                   "total": len(issues), "shown": min(len(issues), max_shown)},
        "issues": issues[:max_shown],
        "notes": notes,
        "artifacts": artifacts,
        "_all_issues": issues,  # stripped before JSON output
    }


def summary_line(result):
    counts = result["counts"]
    if result["status"] == "pass" and counts["total"] == 0:
        line = f"validate {result['tier']}: PASS"
    else:
        sources = sorted({i["source"] for i in result["_all_issues"]}) or ["build"]
        parts = []
        if counts["errors"] or result["status"] == "fail":
            parts.append(f"{counts['errors']} error{'s' if counts['errors'] != 1 else ''}")
        if counts["warnings"]:
            parts.append(f"{counts['warnings']} warning{'s' if counts['warnings'] != 1 else ''}")
        line = (f"validate {result['tier']}: {result['status'].upper()} — "
                f"{', '.join(parts)} ({', '.join(sources)})")
    if result["status"] == "fail" and result["artifacts"]:
        line += f" — artifacts: {result['artifacts'].get('dir', '')}"
    return line


def render(result, as_json):
    if as_json:
        clean = {k: v for k, v in result.items() if k != "_all_issues"}
        print(json.dumps(clean, indent=2))
    else:
        for i in result["issues"]:
            print(f"{i['file']}:{i['line']}:{i['col']}: {i['severity']}: {i['message']}")
        hidden = result["counts"]["total"] - result["counts"]["shown"]
        if hidden > 0:
            print(f"… and {hidden} more")
        for note in result["notes"]:
            print(f"note: {note}")
        print(summary_line(result))
    sys.exit(result["exit_code"])
