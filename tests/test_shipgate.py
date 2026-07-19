"""shipgate test suite — stdlib unittest only.

Fast by default; set SHIPGATE_TEST_E2E=1 to also run the real `swift build`
end-to-end tests (needs a Swift toolchain).

    python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shipgate_core import __version__  # noqa: E402
from shipgate_core.adapters.bazel import BazelAdapter  # noqa: E402
from shipgate_core.adapters.spm import (  # noqa: E402
    SpmAdapter, parse_diagnostics, parse_xunit)
from shipgate_core.adapters.tuist import TuistAdapter  # noqa: E402
from shipgate_core.adapters.xcodebuild import (  # noqa: E402
    XcodebuildAdapter, parse_build_results)
from shipgate_core.reporter import build_result, summary_line  # noqa: E402
from shipgate_core.stages import TIERS, parse_swiftlint  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
SHIPGATE = ROOT / "shipgate"


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text())


def run_cli(args, cwd=None, env=None):
    full_env = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, str(SHIPGATE)] + args,
                          capture_output=True, text=True, cwd=cwd,
                          env=full_env, timeout=300)


class XcresultParserTests(unittest.TestCase):
    def test_three_errors_one_warning(self):
        issues = parse_build_results(load_fixture("build-errors-3.json"))
        self.assertEqual(len(issues), 4)
        self.assertEqual(sum(1 for i in issues if i["severity"] == "error"), 3)

    def test_locations_convert_zero_to_one_indexed(self):
        first = parse_build_results(load_fixture("build-errors-3.json"))[0]
        self.assertTrue(first["file"].endswith("ContentView.swift"))
        self.assertEqual((first["line"], first["col"]), (12, 6))

    def test_garbage_shapes_do_not_crash(self):
        for bad in ({}, {"errors": "nope"}, {"errors": [42, {"sourceURL": 3}]},
                    {"errors": [{"sourceURL":
                     "file:///f.swift#StartingLineNumber=xyz"}]}, []):
            parse_build_results(bad)  # must not raise


class SwiftlintParserTests(unittest.TestCase):
    def test_severity_and_rule_id(self):
        issues = parse_swiftlint(load_fixture("swiftlint.json"))
        self.assertEqual([i["severity"] for i in issues], ["error", "warning"])
        self.assertIn("(force_cast)", issues[0]["message"])
        self.assertTrue(all(i["source"] == "lint" for i in issues))


class DiagnosticsParserTests(unittest.TestCase):
    SAMPLE = """\
error: emit-module command failed with exit code 1 (use -v to see invocation)
/tmp/pkg/Sources/A.swift:3:19: error: cannot convert value of type 'String' to specified type 'Int'
  |                   `- error: cannot convert value
/tmp/pkg/Sources/A.swift:3:19: error: cannot convert value of type 'String' to specified type 'Int'
/tmp/pkg/Sources/B.swift:9:1: warning: variable 'x' was never used
"""

    def test_dedupes_and_skips_noise(self):
        issues = parse_diagnostics(self.SAMPLE)
        self.assertEqual(len(issues), 2)
        self.assertEqual(issues[0]["line"], 3)
        self.assertEqual(issues[1]["severity"], "warning")


class XunitParserTests(unittest.TestCase):
    def test_failure_extracted(self):
        issues = parse_xunit((FIXTURES / "xunit-failure.xml").read_text())
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["source"], "test")
        self.assertIn("XCTAssertEqual failed", issues[0]["message"])


class ReporterTests(unittest.TestCase):
    def issue(self, n, severity="error"):
        return {"file": f"F{n:03d}.swift", "line": n, "col": 1,
                "severity": severity, "message": "m", "source": "build"}

    def test_cap_and_counts(self):
        result = build_result("quick", "spm",
                              [self.issue(n) for n in range(25)], [], {},
                              max_shown=20)
        self.assertEqual(len(result["issues"]), 20)
        self.assertEqual(result["counts"],
                         {"errors": 25, "warnings": 0, "total": 25, "shown": 20})
        self.assertEqual(result["exit_code"], 1)

    def test_errors_sort_before_warnings(self):
        result = build_result("quick", "spm",
                              [self.issue(1, "warning"), self.issue(2)], [], {})
        self.assertEqual(result["issues"][0]["severity"], "error")

    def test_pass_summary(self):
        result = build_result("quick", "spm", [], [], {})
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(summary_line(result), "shipgate quick: PASS")

    def test_fail_summary_names_sources_and_artifacts(self):
        result = build_result("quick", "spm", [self.issue(1)], [],
                              {"dir": "/tmp/x"})
        line = summary_line(result)
        self.assertIn("FAIL — 1 error (build)", line)
        self.assertIn("artifacts: /tmp/x", line)

    def test_build_failed_with_no_issues_still_fails(self):
        result = build_result("quick", "spm", [], [], {}, failed=True)
        self.assertEqual(result["status"], "fail")


class DetectorPrecedenceTests(unittest.TestCase):
    def make(self, *markers):
        tmp = Path(tempfile.mkdtemp(prefix="shipgate-test-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for marker in markers:
            if marker.endswith((".xcodeproj", ".xcworkspace")):
                (tmp / marker).mkdir()
            else:
                (tmp / marker).touch()
        return tmp

    def test_each_adapter_detects_its_marker(self):
        cases = [("Project.swift", TuistAdapter),
                 ("MODULE.bazel", BazelAdapter),
                 ("WORKSPACE", BazelAdapter),
                 ("App.xcodeproj", XcodebuildAdapter),
                 ("Package.swift", SpmAdapter)]
        for marker, cls in cases:
            with self.subTest(marker=marker):
                self.assertTrue(cls.detect(self.make(marker)))

    def test_precedence_tuist_over_xcodebuild_over_spm(self):
        from shipgate_core.adapters import ADAPTERS
        tmp = self.make("Project.swift", "App.xcodeproj", "Package.swift")
        winner = next(cls for cls in ADAPTERS if cls.detect(tmp))
        self.assertIs(winner, TuistAdapter)
        tmp = self.make("App.xcodeproj", "Package.swift")
        winner = next(cls for cls in ADAPTERS if cls.detect(tmp))
        self.assertIs(winner, XcodebuildAdapter)


class CliContractTests(unittest.TestCase):
    def test_version(self):
        proc = run_cli(["--version"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn(__version__, proc.stdout)

    def test_bad_tier_exits_2(self):
        self.assertEqual(run_cli(["bogus"]).returncode, 2)

    def test_no_build_system_exits_2(self):
        tmp = tempfile.mkdtemp(prefix="shipgate-test-")
        self.addCleanup(shutil.rmtree, tmp, True)
        proc = run_cli(["quick"], cwd=tmp)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("no supported build system", proc.stderr)

    def test_fixture_exit_codes(self):
        for fixture, code in [("build-errors-3.json", 1), ("clean.json", 0),
                              ("xunit-failure.xml", 1)]:
            with self.subTest(fixture=fixture):
                proc = run_cli(["quick", "--parse-fixture",
                                str(FIXTURES / fixture)])
                self.assertEqual(proc.returncode, code, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)

    def test_malformed_fixture_is_harness_error_not_traceback(self):
        proc = run_cli(["quick", "--parse-fixture",
                        str(FIXTURES / "malformed.json")])
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)

    def test_text_output_caps_at_20_with_more_line(self):
        proc = run_cli(["quick", "--parse-fixture",
                        str(FIXTURES / "errors-25.json")])
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(sum(1 for l in lines if ": error: " in l), 20)
        self.assertIn("… and 5 more", lines)
        self.assertTrue(lines[-1].startswith("shipgate quick: FAIL"))

    def test_json_output_shape(self):
        proc = run_cli(["quick", "--json", "--parse-fixture",
                        str(FIXTURES / "build-errors-3.json")])
        data = json.loads(proc.stdout)
        for key in ("tier", "adapter", "status", "exit_code", "counts",
                    "issues", "notes", "artifacts"):
            self.assertIn(key, data)
        self.assertEqual(data["counts"]["errors"], 3)

    def test_tiers_map_matches_help(self):
        self.assertEqual(list(TIERS), ["quick", "full", "ui"])


@unittest.skipUnless(os.environ.get("SHIPGATE_TEST_E2E") == "1"
                     and shutil.which("swift"),
                     "set SHIPGATE_TEST_E2E=1 (and have swift) to run")
class SpmEndToEndTests(unittest.TestCase):
    def package_copy(self):
        tmp = Path(tempfile.mkdtemp(prefix="shipgate-e2e-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(ROOT / "tests" / "e2e_package", tmp / "pkg")
        return tmp / "pkg"

    def test_clean_package_passes(self):
        proc = run_cli(["quick"], cwd=self.package_copy())
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("shipgate quick: PASS", proc.stdout)

    def test_broken_package_fails_with_location(self):
        pkg = self.package_copy()
        source = pkg / "Sources" / "DemoKit" / "DemoKit.swift"
        source.write_text(source.read_text() + "let broken: Int = \"x\"\n")
        proc = run_cli(["quick"], cwd=pkg)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("DemoKit.swift:6:19:", proc.stdout)
        self.assertIn("error:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
