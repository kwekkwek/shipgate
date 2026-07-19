# shipgate

A validation harness that lets Claude Code (or any coding agent) verify its
own iOS work: `./shipgate quick` detects the repo's build system, runs
SwiftLint and a build, reports errors as `file:line:col` from structured tool
output, and exits 0 or 1 — so "the build passes" is a checked fact, not a
claim. Ships with a Claude Code skill that makes the agent run validation
after every Swift edit and refuse to report "done" while it fails.

## Architecture

```
shipgate                → entry point + CONFIG block
shipgate_core/
├── detector.py         → figures out which build system you're on
├── adapters/
│   ├── xcodebuild.py   → .xcodeproj / .xcworkspace (.xcresult via xcresulttool JSON)
│   ├── spm.py          → Package.swift (swift build / swift test --xunit-output)
│   ├── tuist.py        → Project.swift (delegates to xcodebuild once generated)
│   └── bazel.py        → MODULE.bazel / WORKSPACE (detection only in v1)
├── stages.py           → lint → build → test → snapshot (tier = stage set)
└── reporter.py         → normalized output: human summary + --json mode
```

Detection precedence: tuist → bazel → xcodebuild → spm (so a repo with both
a checked-in project and a `Package.swift` builds via Xcode). Errors are
parsed from structured output — `xcresulttool get build-results` JSON for
xcodebuild, compiler diagnostic lines and JUnit XML for SwiftPM — never by
scraping xcodebuild's raw log.

| Adapter | build | test | snapshot | Status |
|---|---|---|---|---|
| xcodebuild | ✓ | exit 2 | exit 2 | implemented, fixture-verified only (needs Xcode 16+) |
| spm | ✓ | ✓ | exit 2 | implemented, verified end-to-end |
| tuist | delegates | delegates | delegates | needs `tuist generate` first |
| bazel | exit 2 | exit 2 | exit 2 | detection only |

## Requirements

- For Xcode projects: **Xcode 16 or later** installed and selected
  (`sudo xcode-select -s /Applications/Xcode.app/Contents/Developer`) —
  the harness needs the `xcresulttool get build-results` subcommand.
- For pure SwiftPM packages: the Command Line Tools are enough to build;
  running tests still needs Xcode (XCTest does not ship with the CLT).
- `python3` 3.8+ (ships with the Command Line Tools; no packages needed).
- [SwiftLint](https://github.com/realm/SwiftLint) — optional. When missing,
  the harness prints `note: swiftlint not installed — lint skipped` and
  continues; install with `brew install swiftlint` to get the lint stage.

## Install: run install.sh against your app repo

Point the script at the root of the iOS app repo (the directory containing
your `.xcworkspace` or `.xcodeproj`):

```sh
./install.sh /path/to/YourApp
cd /path/to/YourApp
./shipgate quick
```

The script copies `shipgate`, the `shipgate_core/` package, and
`.claude/skills/shipgate/SKILL.md`. It is safe to re-run: unchanged files
report `up to date`, and a file you have edited in the target repo is skipped
with a warning — pass `--force` to overwrite it with this repo's version.

`./shipgate` must run from the app repo root: it discovers the first
`*.xcworkspace` (else `*.xcodeproj`) in the current directory.

### Pointing it at your scheme

No configuration is needed when the project has exactly one shared scheme —
the harness auto-detects it via `xcodebuild -list -json`. Otherwise, pick one
of:

```sh
export SHIPGATE_SCHEME=YourScheme    # per-shell override
```

or edit the `CONFIG` block at the top of `./shipgate`:

```python
SCHEME = "YourScheme"   # "" = $SHIPGATE_SCHEME, else auto-detect
CONTAINER = ""          # path to .xcworkspace/.xcodeproj; "" = auto-discover
DESTINATION = "generic/platform=iOS Simulator"
MAX_ISSUES_SHOWN = 20
```

## Usage: three tiers, escalating cost

| Command | Stages | Use it |
|---|---|---|
| `./shipgate quick` | lint + build | After every Swift edit |
| `./shipgate full` | lint + build + test | Before calling work done |
| `./shipgate ui` | lint + build + test + snapshot | Before calling UI work done |

A stage the detected adapter does not implement exits 2 with a message
naming the adapter and stage (see the adapter table above); a failed build
skips the later stages.

Flags: `--json` for structured output, `--dry-run` to print the exact
commands without running them, `--version`.

Environment variables: `SHIPGATE_SCHEME` (scheme override),
`SHIPGATE_STAGE_TIMEOUT` (seconds before a hung build/test command is
killed as a harness error; default 1800). Run artifacts under
`$TMPDIR/shipgate/` are pruned automatically after 7 days.

## Output contract

Text mode prints issues (errors first, at most 20), any notes, then exactly
one summary line:

```
Sources/App/ContentView.swift:12:6: error: cannot find 'viewModel' in scope
Sources/App/Model.swift:3:1: warning: initialization of immutable value 'x' was never used
shipgate quick: FAIL — 1 error, 1 warning (build) — artifacts: /tmp/shipgate/20260720-.../
```

The artifacts directory holds the full `build.log` and the `.xcresult`
bundle for digging past the one-line messages.

`--json` emits one object instead:

```json
{
  "tier": "quick",
  "status": "fail",
  "exit_code": 1,
  "counts": {"errors": 1, "warnings": 1, "total": 2, "shown": 2},
  "issues": [{"file": "...", "line": 12, "col": 6, "severity": "error",
              "message": "...", "source": "build"}],
  "notes": [],
  "artifacts": {"dir": "...", "log": "...", "xcresult": "..."}
}
```

`issues` is capped at 20; `counts` always carries the real totals.

### Exit codes

| Code | Meaning | Agent behavior |
|---|---|---|
| 0 | Validation passed | May proceed / report done |
| 1 | Lint errors or build failed | Fix and re-run; never report done |
| 2 | Harness or usage error (no Xcode, no scheme, bad args) | Report the message verbatim — says nothing about the code |

Lint **errors** fail the run; lint and build **warnings** are reported but do
not fail. If `xcodebuild` fails but zero errors parse from the result bundle
(schema drift, unexpected Xcode version), the run still fails loudly with a
note pointing at the build log — a broken parser can never produce a false
PASS.

## Claude Code integration

`.claude/skills/shipgate/SKILL.md` is picked up automatically once copied
into the app repo. It instructs the agent to:

1. Run `./shipgate quick` after every Swift edit.
2. Run the highest implemented tier before claiming work is done.
3. Never report work as done, fixed, or working while validation fails.
4. Treat exit 2 as a harness problem to report, not a code result.

## v1 status: what is and is not proven

Verified end-to-end on a real SwiftPM package: detection, the spm build
stage (clean build → PASS/0; a planted type error → its exact
`file:line:col` → FAIL/1), stage skipping, artifacts, `--json`, and the
install script. Verified against committed fixtures (`tests/fixtures/`):
xcresult, SwiftLint-JSON, and JUnit-XML parsing, the 20-issue cap, summary
line, and exit codes.

**Not yet verified against a real Xcode toolchain** (the development machine
had no Xcode.app): the live `xcodebuild` → `.xcresult` → `xcresulttool`
round-trip, the assumption that `sourceURL` fragment line/column values are
0-indexed, and real `swift test` xunit output (XCTest needs Xcode). On the
first run against a real project, sanity-check one known error's reported
`file:line:col` against Xcode's. `.claude/LESSONS.md` tracks these
assumptions; the false-PASS guard above bounds the damage if one is wrong.

Not in v1: the snapshot stage everywhere, the xcodebuild test stage
(`build-for-testing` / `test-without-building`), and bazel execution — the
adapter contract in `shipgate_core/adapters/base.py` is where each lands.

## Developing the harness itself

The test suite is stdlib-only `unittest`; CI (`.github/workflows/ci.yml`)
runs it on a macOS runner with the end-to-end tests enabled:

```sh
python3 -m unittest discover -s tests            # fast: parsers, reporter, detector, CLI (<1s)
SHIPGATE_TEST_E2E=1 python3 -m unittest discover -s tests   # + real swift-build runs (~30s)
```

Individual pieces are also drivable by hand without Xcode:

```sh
./shipgate quick --parse-fixture tests/fixtures/build-errors-3.json   # exit 1, 3 errors + 1 warning
./shipgate quick --parse-fixture tests/fixtures/errors-25.json        # cap: 20 lines + "… and 5 more"
./shipgate quick --parse-fixture tests/fixtures/clean.json            # exit 0, PASS
./shipgate full  --parse-fixture tests/fixtures/xunit-failure.xml     # test-failure issue, exit 1
./shipgate quick --dry-run                                            # prints the exact commands
```

A fixture is `xcresulttool get build-results` JSON (object with
`errors`/`warnings` arrays), SwiftLint `--reporter json` output (array), or
JUnit XML from `swift test --xunit-output` (`.xml` extension); the harness
tells them apart by shape and extension.
