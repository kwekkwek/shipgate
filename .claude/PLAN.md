# shipgate 1.0 — production readiness

Goal: a user or CI can trust shipgate's exit codes under bad input, bad
toolchains, and hangs — and the repo proves itself via its own test suite.

1. **Hardening** (M) — no traceback is ever user-visible output: guard
   `json.loads`/int parses in adapters (→ exit-2 messages), `errors="replace"`
   on subprocess text, stage timeout (default 1800s, `SHIPGATE_STAGE_TIMEOUT`),
   Ctrl-C → exit 130, canonical tier order in --help, `--version`, scratch
   pruning (delete only `$TMPDIR/shipgate/*` older than 7 days).
   Verify: malformed fixtures produce exit 2 + message, no traceback.
2. **Test suite** (L) — `tests/test_shipgate.py`, stdlib unittest: parsers,
   reporter contract (cap/counts/exit codes/summary), detector precedence,
   CLI subprocess tests, opt-in e2e (`SHIPGATE_TEST_E2E=1`) building a
   committed mini package `tests/e2e_package/`.
   Verify: `python3 -m unittest discover -s tests` green, then again with
   e2e enabled.
3. **CI** (S) — `.github/workflows/ci.yml`: macOS runner, bash -n, unittest
   with e2e on. NOT runnable locally — verified by YAML parse only.
4. **Version + docs** (S) — `__version__ = "1.0.0"`, README dev section
   gains the test commands. Commit.

Status: slices 1–4 shipped 2026-07-20 (23 tests green, e2e included;
CI workflow unverified until a GitHub remote exists). No plan revisions
were needed beyond a test-expectation fix in slice 2 (off-by-one line
number in the e2e assertion — harness output was correct).

Riskiest assumption: none new — every mechanism (subprocess, unittest,
fixtures) is already exercised in this repo; hardening goes first because
the test suite asserts on its error messages.

Post-1.0 (unscheduled): xcodebuild test stage, snapshot stage, bazel
execution, `--changed` lint scoping, real-Xcode verification of the
xcresult schema assumptions (see .claude/LESSONS.md).
