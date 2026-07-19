"""Entry-point logic: argument parsing, tier→stage orchestration."""

import argparse
import json
import shutil
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError

from . import __version__
from .adapters.xcodebuild import parse_build_results
from .detector import detect_adapter
from .reporter import build_result, render
from .stages import TIERS, lint_command, parse_swiftlint, run_lint
from .util import EXIT_PASS, die_harness


def run_fixture(path, tier, as_json, max_shown):
    try:
        text = Path(path).read_text()
        if path.endswith(".xml"):
            from .adapters.spm import parse_xunit
            issues = parse_xunit(text)
        else:
            data = json.loads(text)
            issues = (parse_swiftlint(data) if isinstance(data, list)
                      else parse_build_results(data))
    except (OSError, json.JSONDecodeError, ParseError) as exc:
        die_harness(f"cannot read fixture {path}: {exc}")
    render(build_result(tier, "fixture", issues, [], {}, max_shown=max_shown),
           as_json)


def main(config):
    parser = argparse.ArgumentParser(
        prog="shipgate",
        description="Validation harness for iOS work. Exit codes: 0 pass, "
                    "1 validation failures, 2 harness/usage error.")
    parser.add_argument("tier", choices=list(TIERS),
                        help="quick: lint + build; full: + unit tests; "
                             "ui: + snapshot tests")
    parser.add_argument("--version", action="version",
                        version=f"shipgate {__version__}")
    parser.add_argument("--json", action="store_true",
                        help="emit structured JSON instead of text")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the commands that would run, without running them")
    parser.add_argument("--parse-fixture", metavar="FILE", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.parse_fixture:
        run_fixture(args.parse_fixture, args.tier, args.json, config["max_issues"])

    stages = TIERS[args.tier]
    adapter = detect_adapter(Path.cwd(), config)

    if args.dry_run:
        print(f"dry-run ({adapter.name}): commands that would run")
        if "lint" in stages:
            if shutil.which("swiftlint"):
                import shlex
                print(f"  {shlex.join(lint_command())}")
            else:
                print("  (swiftlint not installed — would warn and skip)")
        for line in adapter.dry_run_commands(stages):
            print(f"  {line}")
        sys.exit(EXIT_PASS)

    notes, artifacts = [], {}
    adapter.preflight(notes)

    issues, failed = [], False
    for index, stage in enumerate(stages):
        if stage == "lint":
            issues += run_lint(notes)
            continue
        stage_issues, stage_failed = getattr(adapter, stage)(notes, artifacts)
        issues += stage_issues
        if stage_failed:
            failed = True
            remaining = stages[index + 1:]
            if stage == "build" and remaining:
                notes.append(f"build failed — skipped: {', '.join(remaining)}")
                break

    render(build_result(args.tier, adapter.name, issues, notes, artifacts,
                        failed, max_shown=config["max_issues"]), args.json)
