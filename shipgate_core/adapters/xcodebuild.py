"""xcodebuild adapter: .xcodeproj / .xcworkspace projects. Build issues come
from the .xcresult bundle via `xcrun xcresulttool get build-results` JSON —
never from regexing raw xcodebuild output."""

import json
import os
import urllib.parse
from pathlib import Path

from .base import Adapter
from ..util import die_harness, make_scratch_dir, relativize, run


def parse_build_results(data):
    """Parse `xcresulttool get build-results` JSON (Xcode 16+ schema:
    top-level `errors`/`warnings` arrays, location in each issue's
    sourceURL fragment)."""
    if not isinstance(data, dict):
        return []
    issues = []
    for severity, key in (("error", "errors"), ("warning", "warnings")):
        items = data.get(key)
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            file, line, col = "<unknown>", 0, 0
            url = item.get("sourceURL") or ""
            if isinstance(url, str) and url:
                parsed = urllib.parse.urlparse(url)
                if parsed.path:
                    file = relativize(parsed.path)
                frag = urllib.parse.parse_qs(parsed.fragment)
                # Fragment values are 0-indexed (LocationEncoding=1);
                # unverified against a real bundle — see the false-PASS
                # guard in build().
                try:
                    if "StartingLineNumber" in frag:
                        line = int(frag["StartingLineNumber"][0]) + 1
                    if "StartingColumnNumber" in frag:
                        col = int(frag["StartingColumnNumber"][0]) + 1
                except (ValueError, TypeError):
                    line, col = line or 0, col or 0
            issues.append({
                "file": file, "line": line, "col": col,
                "severity": severity,
                "message": item.get("message", "(no message)"),
                "source": "build",
            })
    return issues


class XcodebuildAdapter(Adapter):
    name = "xcodebuild"

    @classmethod
    def detect(cls, root):
        return bool(cls._find_container(root))

    @staticmethod
    def _find_container(root):
        for pattern in ("*.xcworkspace", "*.xcodeproj"):
            matches = sorted(Path(root).glob(pattern))
            if matches:
                return matches[0]
        return None

    def container(self):
        configured = self.config.get("container")
        if configured:
            path = Path(configured)
            if not path.exists():
                die_harness(f"configured CONTAINER not found: {configured}")
            return path
        found = self._find_container(self.root)
        if not found:
            die_harness("no .xcworkspace or .xcodeproj in the current "
                        "directory — run from the app repo root, or set "
                        "CONTAINER in ./shipgate")
        return found

    @staticmethod
    def container_flag(container):
        return "-workspace" if container.suffix == ".xcworkspace" else "-project"

    def preflight(self, notes):
        try:
            proc = run(["xcodebuild", "-version"])
        except FileNotFoundError:
            proc = None
        if proc is None or proc.returncode != 0:
            dev_dir = run(["xcode-select", "-p"]).stdout.strip() or "<unknown>"
            die_harness(
                f"xcodebuild is not usable (active developer dir: {dev_dir}). "
                "Install Xcode.app, then run: "
                "sudo xcode-select -s /Applications/Xcode.app/Contents/Developer")

    def resolve_scheme(self, allow_placeholder=False):
        scheme = os.environ.get("SHIPGATE_SCHEME") or self.config.get("scheme")
        if scheme:
            return scheme
        if allow_placeholder:
            return "<scheme: auto-detected at run time>"
        container = self.container()
        proc = run(["xcodebuild", "-list", "-json",
                    self.container_flag(container), str(container)])
        if proc.returncode != 0:
            die_harness(f"xcodebuild -list failed:\n{proc.stderr.strip()}")
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            die_harness("xcodebuild -list did not emit JSON — set SCHEME in "
                        "./shipgate or export SHIPGATE_SCHEME")
        schemes = (data.get("workspace") or data.get("project") or {}).get("schemes") or []
        if len(schemes) == 1:
            return schemes[0]
        if not schemes:
            die_harness(f"no schemes found in {container.name} — create a shared scheme")
        die_harness(f"multiple schemes in {container.name}: {', '.join(schemes)} — "
                    "set SCHEME in ./shipgate or export SHIPGATE_SCHEME")

    def commands(self, scheme, xcresult):
        container = self.container()
        build = ["xcodebuild", "build",
                 self.container_flag(container), str(container),
                 "-scheme", scheme,
                 "-destination", self.config["destination"],
                 "-resultBundlePath", str(xcresult),
                 "-quiet"]
        parse = ["xcrun", "xcresulttool", "get", "build-results",
                 "--path", str(xcresult)]
        return build, parse

    def dry_run_commands(self, stages):
        import shlex
        scheme = self.resolve_scheme(allow_placeholder=True)
        build_cmd, parse_cmd = self.commands(scheme, "<scratch>/build.xcresult")
        lines = []
        if "build" in stages:
            lines += [shlex.join(build_cmd), shlex.join(parse_cmd)]
        if "test" in stages:
            lines.append("(test stage not implemented for xcodebuild yet)")
        return lines

    def build(self, notes, artifacts):
        scheme = self.resolve_scheme()
        scratch = make_scratch_dir()
        xcresult = scratch / "build.xcresult"
        log = scratch / "build.log"
        artifacts.update({"dir": str(scratch), "log": str(log),
                          "xcresult": str(xcresult)})

        build_cmd, parse_cmd = self.commands(scheme, xcresult)
        proc = run(build_cmd)
        log.write_text(proc.stdout + proc.stderr)
        failed = proc.returncode != 0

        issues = []
        parse_proc = run(parse_cmd)
        if parse_proc.returncode == 0:
            try:
                issues = parse_build_results(json.loads(parse_proc.stdout))
            except (json.JSONDecodeError, ValueError, KeyError) as exc:
                notes.append(f"could not parse xcresulttool output ({exc}) — "
                             f"see log: {log}")
        else:
            notes.append("xcresulttool get build-results failed "
                         f"(exit {parse_proc.returncode}) — see log: {log}")

        # False-PASS guard: a failed build with zero parsed errors means the
        # xcresult schema didn't match expectations. Fail loudly, never pass.
        if failed and not any(i["severity"] == "error" for i in issues):
            notes.append(f"xcodebuild exited {proc.returncode} but no errors "
                         f"were parsed from the result bundle — see log: {log}")
        return issues, failed
