# Native MCP restoration after abandoning Tranche 27/27B

The optional Shortcuts integration is abandoned as a product-direction decision.
No manually constructed Apple Shortcut is required. The local MCP uses its
bundled AppleScript, official Things URL routes and supported native interfaces.
Checklist, heading, authoritative Start/When and direct-tag provenance reads are
unsupported/deferred; they are not setup prerequisites or delivered features.

## Repository and preserved evidence

Starting branch: `main`. Starting HEAD:
`00697a2f110dfd5ef8869edc56304e57184a6440`. The starting tree contained eleven
modified and eleven untracked files, including Tranche 27B documentation.

Before removal, all 154 publishable files, their hashes, the starting diff/status
and HEAD were saved under ignored `.local/shortcuts-removal-h1_sj_8z/` with private
permissions. Hashes of 430 existing Tranche 25/26 private files were also saved.
No historical Things creation receipt or Tranche 1–26 report was removed.

HEAD advanced externally during the audit to
`c38cfcdd2c6aceb24a2d18a235ed15a3e614980e`. Its tree matched every saved entry file;
it incorporated the existing unpublished state without additional file changes.
The agent ran no commit, push, pull, reset, clean or history-changing command.
Further external commits, including `18c0ee66b406345469e5d72806bd194a84ab8470`
and `9058e579adda13ab54e6f873c4a33df1b87835ad`, incorporated rollback changes
during verification. The saved entry snapshot, not current Git status, defines
this task's change inventory. Those commits were not created by the agent.

Tranche 27's registered acceptance is retained as historical evidence, not current
feature support. Its report, the unfinished 27B review, helper instructions and
schemas are archived privately in the saved baseline rather than active docs.
The user had shown an empty Shortcuts library during 27B; subsequent draft
creation was not confirmed. No Shortcut was constructed or run by the agent, and
this removal neither inspects nor changes the user's Shortcuts library or Things.

## Removed and restored code

Removed files:

- `src/things3_everywhere/shortcuts_read.py`
- `src/things3_everywhere/shortcuts_contract.py`
- `tests/shortcuts_fixture.py`
- `tests/test_shortcuts_read.py` (85 tests)
- `scripts/check_shortcuts.py`
- `docs/shortcuts-read-helper.md`
- `docs/shortcuts-read-bridge.md`
- `docs/shortcuts-read-input.schema.json`
- `docs/shortcuts-read-reply.schema.json`
- `docs/tranche-27-report.md` (private archive retained)
- `docs/tranche-27b-feasibility-review.md` (private archive retained)

The CLI command/flags, subprocess transport, fixed-helper selection, review/export
records, helper authorization and protocol validators are removed, with no wrapper
or replacement helper. Diagnostics remove the optional marker and restore
`tranche26.0`. Six existing checker/test files restore only their schema assertions.
All 32 remaining production Python/AppleScript files match the starting Tranche 26
HEAD byte for byte, including the CLI, diagnostics, handlers and tool definitions.
Dependencies and lockfile are unchanged. The launcher and bootstrap are unchanged.

Preserved CLI commands: `health`, `doctor`, `call`, and `digest` with its existing
`preview` / `send-once` subcommands. The nineteen established MCP tools and all
59 operation descriptors are unchanged; hashes freeze the complete definitions
and disabled-policy model in three new native-startup regression tests.

Existing task/batch/project creation, exact typed identity, recovery receipts,
stop-on-uncertainty, no automatic retry/fallback/compensation, manual conflicts and
process-local authorization remain unchanged. Writes default false. Existing-task
execution remains blocked by `RECURRENCE_UNSAFE`. AppleScript activation_date,
deadlines, URL routes and fields.when previews remain available with their prior
semantics; `SCHEDULING_UNVERIFIED` still blocks scheduled execution.

## Documentation and roadmap

README, capabilities, setup and operations now describe local MCP setup without
additional automation authoring. The active audit/roadmap remove the helper track
and replace its scheduling prerequisites with an unsupported native-read gap.
Historical title-only project and two-task project-batch acceptance remain
preserved; no historical control was repeated or used as new authorization.

Original Tranche 27/G14 direct-area acceptance remains pending for an eligible
existing area. Tranche-number reuse did not accept it. Recommended next scope is
Tranche 28/G20: verify a human-cleared deadline using the existing exact-ID
before/after readers and manual handoff snapshots. Preserve unrelated fields,
conflicts, expiry, single use and explicit reveal approval. This needs neither
an area fixture, recurrence classifier, scheduled execution nor user-built helper.
Cancel and typed move can follow separately. No new feature was implemented.

## Verification status

Three new focused regressions passed: the removed CLI route rejects before
startup while core commands remain, production bootstrap starts with helper
imports and all external processes/permission requests forbidden, and all nineteen
tool/59-descriptor contracts retain their independent hashes and safety blockers.
The startup test uses synthetic absence and a mocked event loop; fresh production
stdio/read checks are a separate acceptance category.

The expected suite is 743 tests: 825 minus 85 removed tests plus three new
regressions. The first complete run executed 743 in 152.380 seconds and had one
20-second osascript timeout in the unchanged synthetic
`NativeProjectionTests.test_production_convenience_loop_100_limit_with_over_500_candidates`.
An isolated retry also timed out at 20.013 seconds. The untouched pre-removal
snapshot then passed that same test in 18.712 seconds, near the unchanged limit;
this does not establish a root cause for the timing variation. The fixture rejects
any tell-application content and reads no Things data. Its assertions, source and
timeout were not changed. The final full run again executed 743 tests, in 93.456
seconds: **742 passed, one error, no skips**. The same synthetic projection test
timed out. A generation-only comparison confirmed that this test supplies identical
AppleScript before and after removal; it is not a changed projection implementation.
The cause of the timing variation remains unverified. No timeout was increased,
assertion weakened, unrelated test edited or test omitted to obtain a pass.

At that removal checkpoint, native acceptance passed but **full-suite verification
was blocked and source-ready acceptance was withheld**. The test-stability
follow-up below records the subsequent diagnosis, correction and verification.
The earlier 740/825 passing reports remain historical evidence, not current passes.

All twelve remaining synthetic checkers passed: MCP, workspace, lifecycle, batch,
sorting, UI/selection, capabilities, projections, scheduling observations, scheduled
creation, batch creation and project creation. Their inherited incomplete controls
remain: empty Inbox note projection, authoritative UI Start/When equivalence,
day rollover and known-repeat semantics. They do not unlock scheduling.

Python compileall, compilation-only checks of all eight AppleScript files,
documentation validation (49 Markdown files), shell syntax and diff checks passed.
A fresh production session through the existing launcher also passed Things
detection, exact tool/schema discovery, two stable information calls, bounded
Today (one item), exact-ID ordinary-task and project reads, and task/batch/project
creation previews. All task content remained in memory with notes omitted; saved
verification output contains only counts/outcomes. Writes stayed false, every
preview reported mutated=false, and no creation, navigation or Shortcut command
was executed. This fresh-process result is not registered-client rollback acceptance.

The 430 saved historical private-file hashes and all 25 retained historical
tranche-report hashes matched at that checkpoint. The removal-only inventory
against its entry snapshot was sixteen modified files, eleven removals and two additions
(`tests/test_native_mcp_startup.py` and this report).

## Test-stability follow-up — 2026-11-18

Status: **NATIVE MCP RESTORATION SOURCE ACCEPTED**. The complete suite and
established checks below passed. Registered-client acceptance remains separate.

This follow-up started on `main` at
`9058e579adda13ab54e6f873c4a33df1b87835ad`, with this report already modified.
The 145 entry files and hashes were preserved under ignored
`.local/native-projection-stability-47yq2eq9/`. An external commit advanced HEAD
to `c36993c55e5b750a7bf783e94ef39a8104a66e28` during verification; the agent ran
no Git history-changing command. Changes for this follow-up are confined to
`tests/test_projections.py` and this report.

### Diagnosis and bounded measurements

The unmodified isolated test passed in 15.778 seconds in this follow-up. Its
earlier 20-second failures were not reproduced in that controlled isolated run.
The generated pre-change script remained byte-identical to the preserved
pre-removal script (SHA-256
`599c45f2aa7c32e851636e84d99da80636e48bf17acdb6954abcbb1a51522f16`).
All diagnostic AppleScript runs retained guards excluding application tells and
direct notes expressions, and used only synthetic fixture text.

An instrumented aggregate run passed in 10.5065 seconds, using 10.3452 seconds
of child CPU time. Its per-scenario branch measurements were:

| Operation | Notes excluded | Notes included |
| --- | --- | --- |
| today | 1.5123 s | 1.8290 s |
| inbox | 1.5355 s | 1.8787 s |
| search | 1.6012 s | 1.8574 s |

The 601-candidate construction took about 0.0003 seconds in that run, and stayed
below 0.002 seconds across the isolated scenario probes. Compilation-only took
0.0643 seconds; an otherwise identical no-stress startup/compilation control took
0.2246 seconds. Six separately bounded diagnostic scenarios all passed, with wall
times of 1.7460–2.0727 seconds. These measurements include their original scenario
loops and are diagnostic figures, not a promised execution time.

The dominant cost was not constructing 601 records or Foundation array append:
100 projections through synthetic list-item references took 2.1911 seconds even
without the Foundation array, while appending a prebuilt row 100 times took
0.0188 seconds. The same projection probe took 0.0037 seconds with an explicitly
dereferenced candidate and 0.0013 seconds with the direct fixture value. Those
probes isolate the expensive reference behavior of the synthetic representation;
the accepted test retains that representation and production branch unchanged.

[Inference] The best-supported diagnosis is accumulated synthetic list-reference
projection work under one shared 20-second budget for six logical requests.
Observed run-time variation made that aggregate budget marginal. The exact cause
of earlier timing variation is not established. The standard unittest runner is
sequential and no parallel test runner is configured; no concurrent full-suite
test execution was identified as the cause. Ambient load averages were recorded,
but they do not establish CPU contention or another OS-level root cause.

### Test-only correction and retained coverage

The original test method now iterates the three operations and two projection
modes in Python subtests, invoking the existing native helper once per pair.
Each subprocess retains its original 20-second timeout. No timeout, production
code, native helper, malformed-response test or safety guard changed.

Every native invocation still constructs 601 candidates, executes the same
extracted production branch with the same candidate-query stub, requires exactly
100 rows and has_more=true, and checks zero excluded-note reads or exactly 100
requested-note reads. Expected note-read counts remain tied to the request flag,
independently of the production branch's parsed includeNotes variable. The script
still runs through real osascript; no mock substitutes for native execution.

The focused corrected test passed in 29.127 seconds overall, across six bounded
processes. The total is allowed to exceed 20 seconds because each operation/flag
pair models a separate request. It remains one test with six subtests; suite
discovery remains 743, and focused runs are not added to that count. The source
prefix containing every other projection test and the native helper is
byte-identical to the follow-up entry snapshot. All 32 production files still
match accepted Tranche 26 HEAD `00697a2f110dfd5ef8869edc56304e57184a6440`.

### Completed source verification

| Check | Result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS: 743 tests in 92.648 seconds, no failures/errors/skips |
| All twelve remaining `scripts/check_*.py --fake` checkers listed above | PASS |
| Native startup, compatibility, task/project creation, workspace/notes, batch, lifecycle/sorting, navigation-preview and manual-handoff regressions | PASS as part of the full suite; not added again to its count |
| Complete nineteen-tool definition and 59-descriptor compatibility hashes | PASS, unchanged |
| Production comparison with accepted Tranche 26 | PASS, all 32 Python/AppleScript files byte-identical |
| Python `compileall -q src tests scripts` | PASS |
| Eight repository AppleScript files, osacompile only | PASS; compilation executed no script |
| Documentation validation | PASS, 49 Markdown files |
| `sh -n scripts/run_mcp.sh` and `git diff --check` | PASS |
| Fresh native launcher MCP session | PASS: Things detected, tranche26.0, nineteen tools, 59 descriptors, stable identity, writes disabled |
| Bounded existing-data reads | PASS: one Today item, exact-ID ordinary task and typed project; notes omitted |
| Task, batch and project creation previews | PASS: preview only, mutated=false, READ_ONLY retained; no dispatch |

The three startup regressions still reject the removed CLI route and imports,
allow only the existing CLI commands, and establish startup with external
process/permission requests forbidden in the synthetic startup control. The real
launcher session did not invoke Shortcuts or require a user-built automation.
RECURRENCE_UNSAFE, SCHEDULING_UNVERIFIED, the default false write policy and all
existing creation/manual-handoff safeguards remain unchanged. All 430 previously
hashed historical private files still match; dependencies, lockfile, historical
reports and receipts were not modified by this follow-up.

Diagnostic scripts and counts-only verification records are private under the
ignored follow-up directory. Structural input capture was used only to compare
generated scripts; timed probes and the corrected regression executed real
osascript. No mock replaced native behavior in the committed test.

The actual registered client was rechecked after source verification: it still
reported tranche27.0, nineteen tools, 59 descriptors, disabled writes and instance
`f45c3d3eea649e434a365668892f6e3c`, with disk drift true. Persistent registration
was not changed or restarted. Fresh registered acceptance is now appropriate
after finishing handoffs and restarting/reconnecting the client; source acceptance
does not claim that the retained interpreter loaded tranche26.0.

Existing semantic subcontrols remain incomplete as documented above. Checklist,
heading, authoritative Start/When and tag-provenance gaps, original G14 direct-area
acceptance, scheduled execution and recurrence eligibility are not unlocked by
this test correction. The next recommended feature remains manual clear-deadline
verification in a separately scoped Tranche 28; it was not begun here. No Things
mutation, navigation, Shortcuts launch, permission change or private database
access occurred. UI focus/selection was not independently compared.

## Minimum local setup and registered-runtime boundary

Use a Mac with Things 3, the documented Python/uv dependencies and an MCP client.
Run the existing `scripts/setup.py --apply` explicitly if installation is needed;
this review reuses the existing installation and does not resync dependencies.
Register the absolute `scripts/run_mcp.sh` command over stdio with
`THINGS_ALLOW_WRITES=false`. README and [operations](operations.md#registration-and-updates)
contain the existing deliberate Codex registration commands. Other compatible
clients use that same command/environment. Grant ordinary Automation access to
Things when needed; no additional helper, Full Disk Access or Shortcuts permission
is required.

The registered client before and after removal still reported `tranche27.0`, nineteen tools,
59 descriptors, disabled writes and stable instance
`f45c3d3eea649e434a365668892f6e3c`. Its disk-drift flag became true after removal.
Source schema is restored to `tranche26.0`.
A separately launched production process is not registered rollback acceptance.
Persistent registration is unchanged; finish handoffs and restart/reconnect the
client before verifying the restored version through its actual registered tools.

## Remaining references and boundaries

Earlier iPhone Shortcuts/Telegram guides and Tranche 1–26 reports predate this
bridge and remain intact. Official-interface comparison rows can mention SC
properties that the native MCP does not expose; they are not a helper roadmap.
The new regression contains removed names solely to reject imports/routes and
check that source modules are absent. This removal report and private archive
retain audit references, not construction instructions or active feature claims.

No real creation, edit, completion, cancellation, movement, deletion or navigation
is authorized or dispatched by this removal. No Shortcut is imported, installed,
executed or removed, and no permission, registration, persistent write policy,
private database or experimental recurrence worktree is changed. UI focus and
selection are not independently instrumented; no UI action is requested.
