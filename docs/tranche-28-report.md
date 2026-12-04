# Tranche 28 — safe manual deadline removal

## Registered native restoration acceptance

**REGISTERED NATIVE TRANCHE 26 RESTORATION ACCEPTED** on 2026-11-18 through the
actual registered MCP in the freshly launched client. Two information calls
reported `tranche26.0`, nineteen public tools, 59 operation descriptors,
`writes_enabled:false` and the same server instance identity. A bounded Today
query returned one ordinary task; its exact-ID notes-free read and one exact typed
project read passed. Task, one-item batch and project creation previews each
reported `mutated:false`; batch attempted count was zero. No creation, automatic
edit, completion, navigation, reveal or Shortcut execution was requested.

The native-startup tests passed before implementation. They checked the removed
CLI route, absence of helper imports/process dependencies, complete nineteen-tool
and 59-descriptor frozen hashes, and recurrence/scheduling blockers. All 32
production Python/AppleScript files were byte-identical to accepted Tranche 26
commit `00697a2f110dfd5ef8869edc56304e57184a6440`. Existing creation and manual
handoff contracts were unchanged at that acceptance checkpoint.

## Repository baseline and scope

Entry branch: `main`. Entry HEAD:
`c36993c55e5b750a7bf783e94ef39a8104a66e28` (`newcapturingthingsg`). Only
`docs/native-mcp-restoration.md` was already modified. Its entry bytes and tracked
file hashes were saved privately under ignored `.local/tranche28-baseline/`.
That pre-existing report is preserved without changes by this tranche.
The supplied source baseline was 743 passing tests, twelve synthetic checkers and
eight AppleScript compilations. No pull, reset, clean, commit, push or persistent
MCP registration change was performed. Git index changes were observed during
work; no staging command was issued by the agent.

Production changes are limited to `handoff.py`, `service.py`, `tools.py`,
`diagnostics.py` and `capabilities.py`. The existing AppleScript reads, transport,
automatic-edit validation, scheduling and creation implementations are untouched.
Documentation changes: `README.txt`, `docs/manual-handoff.md`,
`docs/capabilities.md`, `docs/operations.md`, `docs/tranche-15-roadmap.md` and this
report. Historical tranche reports and acceptance receipts are not rewritten.

New regression files are `tests/test_manual_clear_deadline.py` and
`tests/contract_fixture.py`. Existing native-startup, protocol, capability,
batch-creation, project-container, scheduled-creation, scheduling and UI contract
checks normalize only the exact authorized schema extension before comparing
unchanged historical hashes. Schema expectations in lifecycle, sorting,
batch-creation and protocol tests and the project-creation/scheduling checkers
advance to `tranche28.0`. Assertions, diagnostic size bounds and timeouts remain.

## Manual operation and session contract

`things_prepare_manual_change` adds `operation:clear_deadline`. Supply the exact
ordinary-task stable ID and omit `value` entirely; explicit null, any other value,
unknown arguments and invalid IDs are rejected. `change_deadline` still requires
a valid date. There are no new public tools or transport operations.

The guarded full snapshot retains title, complete notes, unordered observed tags,
deadline and status. With an existing deadline, preparation returns its exact
current date, `proposed:{"deadline":null}`, preserve fields title/notes/tags/status,
manual instructions, `automatic_execution:false` and `mutated:false`. It does not
reveal or change the task. An observed absent deadline instead returns
`inconclusive / NO_DEADLINE_TO_CLEAR` with no session and no claim of a successful
clear. Failed, malformed and unrequested deadline reads are not treated as absence.

Reveal still needs separate explicit user approval. Before its single reveal
attempt it compares the complete snapshot; any compared change retires the session
without showing the task. Exact typed ordinary membership, case-sensitive stable
ID checks, project-wrapper exclusion and duplicate-identity rejection are reused.

Verification consumes before reading, including failed reads. It succeeds only
when the originally present deadline is now absent on the same typed ordinary task
and title, complete notes, observed tag set and status match. An unchanged or
replacement date mismatches; unrelated changes mismatch without returning their
contents. Missing, ambiguous or unreadable items return unavailable/inconclusive.
No verification result authorizes correction, compensation, retry or automatic
preparation of a new baseline.

The existing 900-second lifetime, 32 active sessions, instance-tagged handles,
one-use verification, one reveal attempt, bounded 128 tombstones and process-local
snapshots remain. There is no snapshot persistence. Sequential observations are
non-atomic and cannot attribute the edit, detect every intervening change or
establish scheduling equality. Start/When is outside the comparison: instructions
require preserving it and no scheduling mutation is dispatched.

`RECURRENCE_UNSAFE` and `SCHEDULING_UNVERIFIED` are unchanged. Automatic deadline
clearing remains unsupported; `things_update_task` still rejects null deadlines.
No recurrence override, cancellation, movement, private database classification,
additional helper or Shortcuts transport is added.

## Verification

**TRANCHE 28 SOURCE-READY**. Final verification:

| Check | Result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS: 759 tests in 73.115 seconds, no failures/errors/skips |
| All twelve established synthetic MCP checkers, `--fake` | PASS after final source changes |
| Handoff-specific, native-startup and compatibility checks | PASS within the full suite; focused runs not double-counted |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS |
| All eight AppleScript files, `osacompile` only | PASS; no script execution |
| `.venv/bin/python scripts/check_docs.py` | PASS: 50 Markdown files |
| `sh -n scripts/run_mcp.sh` and `git diff --check HEAD` | PASS |
| Entry restoration-report bytes and 28 historical tranche documents | PASS: unchanged entry hashes |
| Fresh-source production stdio MCP | PASS: tranche28.0, 19 tools, 59 descriptors, stable identity, disabled writes |
| Existing exact-ID no-deadline handoff preparation | PASS: inconclusive, no session, no mutation/reveal |
| Positive live preparation and human clearing | INCOMPLETE: no eligible existing deadline found |
| Registered Tranche 28 acceptance | PENDING: current registered instance still tranche26.0 |

No verification is skipped in the final full suite. There is no configured
standalone formatter, linter or static type-check command in the project manifest
or CI workflow; Python compilation and the established project checks ran.

Fifteen focused deadline-clear tests plus one stdio protocol test are added;
focused runs are included in the full count, not added again. Existing handoff,
native startup, reads, batch/project creation, notes search, workspace/lifecycle,
sorting, navigation previews, scheduling and recurrence tests remain in the suite.
All automated task data and transports are synthetic/mocked. Native guard tests
execute isolated synthetic AppleScript without reading or editing real Things data.

The first full run executed 759 tests and reported seven failures: six historical
hash comparisons had not normalized the authorized manual schema extension, and
new repeated capability metadata exceeded the existing 40 KB diagnostics bound.
Original hashes and the bound were retained. Exact schema normalization and
compact evidence wording corrected those failures; no timeout was increased.

The twelve established `scripts/check_*.py --fake` checkers passed: MCP,
workspace, lifecycle, batch reads, sorting, UI/selection, capabilities, projections,
scheduling observations, scheduled creation, batch creation and project creation.
All eight repository AppleScript files compiled with `osacompile`; none was
executed by compilation. Python compilation, shell syntax, documentation and Git
diff validation also passed.

## Live read-only evidence and remaining acceptance

Registered bounded reads found no deadline-bearing task in Today (one task with
null deadline), Upcoming (141 scanned), Anytime (82), Inbox (zero), Someday (zero),
or any of seven existing projects (12, 3, 3, 40, 2, 7 and 14 scanned respectively).
Scopes overlap; these counts are not unique-task totals. Notes were omitted and
all queries completed without truncation. No task was modified to create a fixture.
This is bounded current evidence, not a claim that no task anywhere can have a
deadline. Logged-only tasks are not eligible for preparation.

Positive live `clear_deadline` preparation remains incomplete: no suitable
existing ordinary task with an actual deadline was found. A fresh production stdio MCP returned `tranche28.0`, nineteen tools, 59
descriptors, disabled writes and stable identity across two calls. The existing
Today task was retrieved by exact ID without notes; its guarded clear-deadline
preparation returned `inconclusive / NO_DEADLINE_TO_CLEAR`, no session, no mutation
and zero active handoffs. It was not revealed. Full notes were read privately only
by the guarded handoff snapshot and were neither printed nor persisted.

The final registered information call still returned `tranche26.0` and the same
instance identity as Phase A, with disabled writes, 19 tools, 59 descriptors and
zero sessions. It correctly reported source disk changes since startup. This
confirms the existing process has not reloaded Tranche 28.

Source schema is `tranche28.0`, with nineteen public tools and 59 descriptors.
Manual operations already share three lifecycle descriptors; their operation lists
include clearing and their evidence wording separates synthetic clearing from
historical live handoffs. `unsupported.clear_deadline` refers to automatic clearing.
A fresh production stdio process is source evidence, not registered Tranche 28
acceptance. The original registered process remains Tranche 26 until a fresh client
loads the source; persistent registration stays unchanged.

## Proposed future manual live acceptance

An exact eligible target and current date cannot be supplied from the observed
data. No target is approved and no reveal or edit is authorized. Once a separately
approved existing ordinary task has an observed deadline:

1. Record that exact stable ID and observed current deadline through supported
   bounded and exact typed reads; never substitute a title or manufacture a date.
2. Prepare `things_prepare_manual_change({"id":"APPROVED_EXACT_ID","operation":"clear_deadline"})`
   with no `value` in a fresh registered Tranche 28 connection. Expect the observed
   current date, `proposed:{"deadline":null}`, preserve fields
   `[title,notes,tags,status]`, disabled automatic execution and no mutation.
3. Obtain separate explicit approval to reveal that exact proposal, then call
   `things_reveal_manual_change({"session_id":"RETURNED_SESSION_ID"})` once.
4. The human removes only the deadline in Things, leaving Start/When, title,
   notes, observed tags and status unchanged, then confirms completion.
5. In the same process within 15 minutes call
   `things_verify_manual_change({"session_id":"RETURNED_SESSION_ID"})` once.
   Expect `verified`, `expected_change_observed:true`, changed fields `[deadline]`
   and no unexpected fields. This does not prove the human's authorship or atomicity.
6. On mismatch, unavailable read, expiry or identity failure, stop and retain the
   sanitized outcome. Do not retry reveal/verification, correct, restore the date,
   compensate or prepare another session automatically. User-directed inspection
   and fresh authorization are required for any subsequent workflow.

Recommended Tranche 29 scope: manual cancellation only, after fresh Tranche 28
registered acceptance and a separately approved positive deadline-clear control.
Review canceled-status observations and unchanged-field verification; keep typed
movement, manual tags and rescheduling separate. Tranche 29 has not begun.

## Final boundaries

No Things item was created or modified. No UI navigation or reveal occurred.
No Apple Shortcut was run, installed or restored; no private Things database was
accessed. Persistent writes and registration remain unchanged. HEAD remains the
entry commit. Tranche 29 was not started. Source readiness does not imply
registered Tranche 28 or a completed live human-clearing acceptance.

## Changed files relative to entry

- `README.txt`
- `docs/capabilities.md`
- `docs/manual-handoff.md`
- `docs/operations.md`
- `docs/tranche-15-roadmap.md`
- `docs/tranche-28-report.md`
- `scripts/check_project_creation.py`
- `scripts/check_scheduling.py`
- `src/things3_everywhere/capabilities.py`
- `src/things3_everywhere/diagnostics.py`
- `src/things3_everywhere/handoff.py`
- `src/things3_everywhere/service.py`
- `src/things3_everywhere/tools.py`
- `tests/contract_fixture.py`
- `tests/test_batch_creation.py`
- `tests/test_capabilities.py`
- `tests/test_lifecycle.py`
- `tests/test_manual_clear_deadline.py`
- `tests/test_native_mcp_startup.py`
- `tests/test_project_containers.py`
- `tests/test_protocol.py`
- `tests/test_scheduled_creation.py`
- `tests/test_scheduling.py`
- `tests/test_sorting.py`
- `tests/test_ui.py`
