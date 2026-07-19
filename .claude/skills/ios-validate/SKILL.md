---
name: ios-validate
description: Validate iOS work by running ./validate (SwiftLint, xcodebuild, tests). Use after editing any Swift file, before claiming an iOS change is done/fixed/working, or when asked to build, test, or verify the iOS app.
---

# ios-validate

`./validate <tier>` from the repo root proves iOS changes actually lint,
build, and pass tests. Never rely on "the code looks right" — run the
harness and read its exit code.

## Tiers

| Command | Stages | Mandatory when |
|---|---|---|
| `./validate quick` | lint + build | After every Swift edit (or coherent batch of edits), before moving on |
| `./validate full` | lint + build + unit tests | Before claiming any work is done |
| `./validate ui` | lint + build + tests + snapshot tests | Before claiming UI-facing work is done |

The harness auto-detects the build system (tuist, bazel, xcodebuild, spm).
A stage the detected adapter does not implement exits 2 with a message
saying so — in that case the highest tier that runs is the done-gate, and
your completion report must state which stages did NOT run.

## Rules

1. Run `./validate quick` after every Swift edit. Do not stack further edits
   on top of a failing build.
2. Run the highest implemented tier before claiming work is done.
3. **Never report work as done, fixed, or working while validation fails.**
   If you cannot make it pass, report the failure and the remaining errors
   instead.
4. Exit 2 means the *harness* is broken (bad config, missing Xcode, no
   scheme), not the code. Report the harness error verbatim; do not claim
   the code passed or failed.

## Reading the output

- Exit codes: `0` pass · `1` validation failures (fix them) · `2` harness or
  usage error (see rule 4).
- Issues print as `path:line:col: error|warning: message`, errors first,
  at most 20, then `… and N more`. The final line is always a one-line
  summary, e.g. `validate quick: FAIL — 3 errors, 1 warning (build)`.
- Add `--json` for structured output instead:
  `{tier, status, exit_code, counts{errors,warnings,total,shown}, issues[], notes[], artifacts{}}`.
  `issues[]` is capped at 20; `counts` always has the real totals.
- On failure the summary names the scratch dir holding the full build log
  and `.xcresult` bundle — read the log there if an error message alone is
  not enough context.

## Fix-loop

Fix errors top-down (first error is usually the root; later ones are often
cascade). After each fix batch, re-run `./validate quick`. If SwiftLint is
not installed the harness warns and skips lint — that is a pass with a
caveat, not a failure.
