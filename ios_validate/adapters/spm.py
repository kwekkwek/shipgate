"""SwiftPM adapter: pure Package.swift packages, driven by `swift build` and
`swift test`. SwiftPM has no result bundle, so build issues are parsed from
the compiler's machine-readable `file:line:col: severity: message` diagnostic
lines (duplicates collapsed — the driver emits each once per emit-module and
compile job); test results come from `swift test --xunit-output` XML."""

import re
import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

from .base import Adapter
from ..util import make_scratch_dir, relativize, run

DIAGNOSTIC_RE = re.compile(
    r"^(?P<file>/[^\s:]+):(?P<line>\d+):(?P<col>\d+): "
    r"(?P<severity>error|warning): (?P<message>.+)$")


def parse_diagnostics(text, source="build"):
    issues, seen = [], set()
    for raw_line in text.splitlines():
        match = DIAGNOSTIC_RE.match(raw_line.strip())
        if not match:
            continue
        key = match.groups()
        if key in seen:
            continue
        seen.add(key)
        issues.append({
            "file": relativize(match["file"]),
            "line": int(match["line"]),
            "col": int(match["col"]),
            "severity": match["severity"],
            "message": match["message"],
            "source": source,
        })
    return issues


def parse_xunit(text):
    """Parse JUnit-style XML from `swift test --xunit-output` into issues.
    Test failures carry no reliable file:line, so `file` is the test id."""
    issues = []
    root = ET.fromstring(text)
    for case in root.iter("testcase"):
        for failure in case.findall("failure"):
            issues.append({
                "file": f"{case.get('classname', '?')}.{case.get('name', '?')}",
                "line": 0, "col": 0,
                "severity": "error",
                "message": failure.get("message") or "test failed",
                "source": "test",
            })
    return issues


class SpmAdapter(Adapter):
    name = "spm"

    @classmethod
    def detect(cls, root):
        return (Path(root) / "Package.swift").exists()

    def preflight(self, notes):
        proc = run(["swift", "--version"])
        if proc.returncode != 0:
            from ..util import die_harness
            die_harness("`swift --version` failed — install Xcode or the "
                        "Command Line Tools (xcode-select --install)")

    def dry_run_commands(self, stages):
        lines = []
        if "build" in stages:
            lines.append(shlex.join(["swift", "build"]))
        if "test" in stages:
            lines.append(shlex.join(
                ["swift", "test", "--xunit-output", "<scratch>/tests.xml"]))
        return lines

    def _scratch(self, artifacts):
        if "dir" not in artifacts:
            scratch = make_scratch_dir()
            artifacts["dir"] = str(scratch)
        return Path(artifacts["dir"])

    def build(self, notes, artifacts):
        scratch = self._scratch(artifacts)
        log = scratch / "build.log"
        artifacts["log"] = str(log)
        proc = run(["swift", "build"], cwd=self.root)
        output = proc.stdout + proc.stderr
        log.write_text(output)
        failed = proc.returncode != 0
        issues = parse_diagnostics(output)
        if failed and not any(i["severity"] == "error" for i in issues):
            notes.append(f"swift build exited {proc.returncode} but no "
                         f"diagnostics were parsed — see log: {log}")
        return issues, failed

    def test(self, notes, artifacts):
        scratch = self._scratch(artifacts)
        xunit = scratch / "tests.xml"
        log = scratch / "test.log"
        artifacts.update({"test_log": str(log), "xunit": str(xunit)})
        proc = run(["swift", "test", "--xunit-output", str(xunit)],
                   cwd=self.root)
        output = proc.stdout + proc.stderr
        log.write_text(output)
        failed = proc.returncode != 0

        # Compile errors in test targets surface as normal diagnostics.
        issues = parse_diagnostics(output)
        if xunit.exists():
            try:
                issues += parse_xunit(xunit.read_text())
            except ET.ParseError as exc:
                notes.append(f"could not parse xunit output ({exc}) — "
                             f"see log: {log}")
        if failed and not any(i["severity"] == "error" for i in issues):
            notes.append(f"swift test exited {proc.returncode} but no "
                         f"failures were parsed — see log: {log}")
        return issues, failed
