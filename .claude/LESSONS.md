# Lessons

- **CommandLineTools can build SwiftPM but never test it** (verified
  2026-07-20): `swift build` works and emits parseable
  `path:line:col: severity: message` diagnostics (duplicated per
  emit-module/compile job — dedupe when parsing), but neither XCTest nor the
  swift-testing `Testing` module ship with the CLT, so `swift test` always
  fails with "no such module". The spm adapter's build stage is therefore
  verifiable on this machine; its test stage and `parse_xunit` are verified
  only against `tests/fixtures/xunit-failure.xml` until Xcode is installed.

- **This machine has no Xcode.app** (as of 2026-07-20): `xcode-select -p` →
  CommandLineTools, `mdfind` on Xcode's bundle ID finds nothing, `xcodebuild`
  exits 72. Any e2e verification of `./validate` is impossible until Xcode is
  installed and selected — verify with the fixtures under `tests/fixtures/`
  and `--dry-run` / `--parse-fixture` instead, and say so in reports.
- **Unverified schema assumptions in `validate`** (check first thing once
  Xcode + the app repo exist): (1) `xcrun xcresulttool get build-results
  --path X` emits JSON with top-level `errors`/`warnings` arrays;
  (2) `sourceURL` fragment line/column values are 0-indexed (parser adds 1).
  The false-PASS guard in `run_build()` catches a mismatch (failed build +
  zero parsed errors → loud FAIL), but the line numbers themselves need a
  real-bundle diff.
- **Preflight order matters for error quality**: the Xcode check must run
  before project discovery, or a machine without Xcode reports the misleading
  "no .xcodeproj found" error instead of the actionable install instruction.
