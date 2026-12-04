# Tranche 29 — safe manual task cancellation

Date: 2026-11-18. **REGISTERED TRANCHE 28 ACCEPTED.**
**TRANCHE 29 SOURCE-READY.** Source schema `tranche29.0`, nineteen public tools,
59 operation descriptors. Registered Tranche 29 acceptance remains pending a
fresh client. No Things data change, UI navigation or reveal was dispatched.

## Registered Tranche 28 acceptance

The actual registered MCP in this fresh Codex session reported exactly
`tranche28.0`, nineteen tools, 59 descriptors and `writes_enabled:false`.
Repeated information calls retained instance identity
`d42192b754e9d7ff376d203654372cda`. The operation map covered all nineteen
registered tool names. The existing manual operation list was rename, replace
notes, change deadline, complete and clear deadline.

An existing Today ordinary task was observed open without a deadline. Its exact-ID
`clear_deadline` preparation returned `inconclusive / NO_DEADLINE_TO_CLEAR`,
`automatic_execution:false`, `mutated:false` and no session. Explicit null and
non-null `value` were rejected with `INVALID_INPUT`. A valid date replacement
(`change_deadline`, value `2026-12-10`) returned a read-only prepared proposal;
this created one process-local snapshot and did not change the actual deadline.
A repeated no-deadline preparation left the active-session count at one.
Automatic update preview with null deadline returned `UNSUPPORTED_FIELD`.
No reveal, editing, completion, cancellation or creation was called.

The re-established 759-test baseline passed, including native-startup, creation,
identity, recurrence, scheduling and existing manual-edit regressions. Native
startup checks retain complete historical tool/capability hashes and the removed
Shortcuts/helper-route checks. No helper dependency or Shortcuts integration was
introduced. The registered schema and essential read-only/safety behavior passed;
a live human-cleared deadline was not required to advance this independent feature.

### Earlier deadline controls

| Exact stable ID | Previous deadline | Fresh bounded result | Manual handoff reader | Eligible future control |
| --- | --- | --- | --- | --- |
| `Af8Nxnid1k9AodEUWQWdoL` | `2026-12-10` | `things_get_tasks`: not found | `clear_deadline` preparation: unavailable / `NOT_FOUND`, no session | No |
| `FPnYYSLEEuH3qLRhQEgPX1` | `2026-11-20` | `things_get_tasks`: not found | `clear_deadline` preparation: unavailable / `NOT_FOUND`, no session | No |

Both were checked by exact ID through supported bounded read-only APIs. Neither
is currently accessible through those paths. Their ordinary-task eligibility,
open status and previous deadline retention are **I cannot verify this**.
These results do not establish deletion, cancellation or completion. No replacement
task or deadline was manufactured. Positive live deadline-clearing acceptance
remains incomplete; the historical Tranche 28 report is unchanged.

## Repository baseline and preservation

Entry branch `main`; HEAD `c36993c55e5b750a7bf783e94ef39a8104a66e28`.
The working tree already contained staged and unstaged native-restoration and
Tranche 28 changes, plus untracked Tranche 28 report/contract fixture files.
Entry file hashes, status and the existing diff were saved under ignored
`.local/tranche29-baseline/` before editing. The manifest pins MCP 1.28.0,
AnyIO 4.15.1 and jsonschema 4.26.0; Python is 3.11.16.

Actual baseline:
`THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q`
passed **759 tests in 57.763 seconds**, no failures/errors/skips. Repository
instructions, manifest, launcher, CI, Tranche 15 roadmap/audit, Tranche 28 report,
handoff/status/guarded reader code, lifecycle observations and fixtures were
reviewed before implementation. The historical audit is an earlier checkpoint;
current executable contracts and registered evidence govern this tranche.

The Tranche 28 roadmap recommendation linked cancellation advancement to a positive
clearing control. This request explicitly superseded that sequencing requirement:
registered safety acceptance was the gate; live clearing remains a separate gap.

Entry hashes confirm preservation of 29 historical tranche documents (including
Tranche 28), the restoration report, manifest/lockfile, service, adapter,
native transport/AppleScript readers and launcher. No pull, reset, clean, staging,
commit, push or persistent MCP registration change was issued. The isolated
recurrence experiment was not accessed or merged.

## Cancellation contract and implementation

The existing tool accepts:

```json
{"id":"USER_CHOSEN_EXACT_STABLE_ID","operation":"cancel"}
```

Omit `value` entirely. Explicit null, non-null values, unknown arguments, invalid
IDs and unsupported operations are rejected before reads. The service-level
entry also rejects supplied null, preserving this rule outside JSON Schema.
No new public tool, transport operation, URL command or automatic endpoint exists.

Preparation reuses active-only exact-ID typed ordinary-task resolution. It
requires initial status `open` and retains the full existing supported snapshot:
title, complete notes, unordered observed tags, deadline and status. The session
binds the exact requested ID. The successful response preserves the existing
structure and privacy limits:

```json
{
  "operation":"cancel",
  "current":{"status":"open"},
  "proposed":{"status":"canceled"},
  "preserve_fields":["title","notes","tags","deadline"],
  "automatic_execution":false,
  "mutated":false
}
```

It additionally returns one process-local session, expiry, context title and clear
manual instructions. Notes are retained privately, not exposed by cancellation
preparation. The agent must obtain separate reveal approval; only the human may
cancel in Things. Start/When must be preserved but is outside snapshot comparison.

Already canceled returns `inconclusive / ALREADY_CANCELED`, current/proposed
canceled status, no session and no new-change claim. Completed returns
`inconclusive / INITIAL_STATUS_NOT_OPEN` without a session. Missing, project
wrapper, unsupported kind, duplicate/ambiguous identity, wrong ID and unavailable
reads fail closed. Completion remains a separate proposal expecting `completed`.

## Verification, Logbook and conflict behavior

The existing verifier already compares the proposed status against the exact
snapshot and requires all unrelated fields unchanged. Only preparation and its
schema needed extension; no new verification or lookup mechanism was necessary.
Because cancellation preparation requires open status, successful comparison
establishes an observed open-to-canceled difference on the same supported ID.

Verification uses the existing guarded active/Logbook path. It rechecks exact ID,
ordinary-task class, project exclusion and typed membership. Agreeing records in
both collections are accepted, with unordered tags; conflicting records are
`TASK_LOOKUP_AMBIGUOUS` and inconclusive. A canceled task may be verified in either
supported collection. No immediate logging assumption is required. Open or
completed final status is `PROPOSED_VALUE_NOT_OBSERVED`. Missing, deleted,
Trash-only, wrong identity or unavailable records never establish success.
Disappearance and Logbook membership cannot substitute for explicit canceled status.

Title, full notes, observed tag set and deadline must remain unchanged. Any
unrelated compared change returns `UNEXPECTED_FIELDS_CHANGED`, without exposing
new private contents. Changes before reveal retire the session and dispatch no
show. The source retains 900-second expiry, maximum 32 active sessions, one reveal
attempt, one-use verification, bounded 128 tombstones, sanitized failures and
private process-local snapshots without persistence. Verification consumes before
reading, including failed/inconclusive observations. No automatic retry,
resnapshot, corrective mutation, compensation or replacement session is added.
Sequential observations cannot establish authorship or every intervening state.

Tranche 18 independently observed a completed record exposing a cancellation date.
The handoff reader does not project lifecycle dates: explicit canceled status is
mandatory, and no cancellation date is required or used as a substitute. A fresh
registered read-only query of explicit Logbook with status canceled and lifecycle
projection found **zero matches among 351 candidates**, without truncation.
There is no live canceled record with which to establish positive Logbook
readback. Synthetic tests establish canceled active, logged and agreeing-overlap
readback. Positive live canceled lifecycle evidence remains incomplete.

## Safety and compatibility

`RECURRENCE_UNSAFE`, `SCHEDULING_UNVERIFIED`, automatic existing-task update and
completion restrictions, null-deadline rejection, creation/callback verification,
single/batch/project creation, navigation approval, manual clearing/completion,
notes privacy and task identity guards remain intact. No automatic cancellation,
status-changing URL dispatch, helper, new permission, private database access,
Trash search or Shortcuts bridge is added.

The three existing `manual.*` descriptors gain cancel in their operation lists.
Their compact evidence scope `history_clear_cancel_mocked` distinguishes synthetic
clear/cancel verification from historical live handoffs. `unsupported.cancel`
now explicitly means automatic cancellation only. Descriptor count remains 59
because variants share prepare/reveal/verify descriptors. Public tool count remains
19. The schema is `tranche29.0`. Historical frozen hashes remain, with exact
asserted normalization of the authorized extensions rather than weaker comparisons.

## Verification results

| Check | Result |
| --- | --- |
| Full Python suite | PASS: **781 tests in 58.729 seconds**, no failures/errors/skips |
| New focused cancellation regressions | PASS: 20 tests; included in full count |
| New capability and stdio cancellation cases | PASS: two tests; included in full count |
| Existing handoff, clearing, completion, native startup | PASS within full suite |
| Workspace/lifecycle, notes/search, batch reads, sorting/pagination | PASS within full suite and applicable synthetic checkers |
| Creation, callback, batch/project creation, recurrence/scheduling | PASS within full suite and applicable synthetic checkers |
| All twelve `scripts/check_*.py --fake` MCP checkers | PASS |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_capabilities.py --live` | PASS: fresh production diagnostics only, 19 tools / 59 descriptors / stable instance / writes false |
| Fresh-source production stdio cancellation preparation | PASS: exact ID, open status, typed preparation, canceled proposal, preserve fields, zero UI/mutation calls |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS |
| `osacompile` for all eight repository AppleScript files | PASS; none executed by compilation |
| `.venv/bin/python scripts/check_docs.py` | PASS: 51 Markdown files |
| `sh -n scripts/run_mcp.sh` | PASS |
| `git diff --check HEAD` | PASS |
| Historical/entry hashes and unchanged infrastructure | PASS |

The full count is 759 baseline plus 22 new tests. Focused and repeated runs are
not added again. All automated cancellation data and public-interface responses
are synthetic/mocked. Existing isolated native guard tests exercise synthetic
AppleScript membership/class checks, not real cancellation. No production timeout
was increased, no assertion weakened and no test skipped.

An intermediate 121-test focused run failed one existing assertion: diagnostics
were 40,027 bytes against the unchanged 40,000-byte bound. Shortening only the new
repeated evidence wording corrected this; the affected 27-test run and final full
suite passed. An initial instruction-read shell command failed because a loop
variable used Zsh's special `path` name; it was corrected and instructions were
read successfully. No repository or Things state was changed by that failed read.

The projection checker retains its explicit incomplete positive Inbox note
comparison because its fixture is empty. Scheduling checker metadata still labels
UI Start/When equivalence, rollover and repeating controls incomplete; these are
existing evidence limitations, not skipped Python tests or newly accepted claims.
There is no configured standalone formatter, linter or static type-check command
in the manifest/CI. Compilation and established project checks ran.

## Live preparation and registered-client status

A fresh production stdio process listed 19 tools and exposed cancel in the manual
enum, reporting source schema `tranche29.0`, 59 descriptors, disabled writes and
stable repeated identity. The existing open ordinary Today task
`M2jbpWYXDukMnZEjYs24SD` passed exact-ID notes-free reading and the guarded full
handoff read. Cancellation preparation returned current open, proposed canceled,
preserve fields title/notes/tags/deadline, automatic execution false and mutated
false. Session count changed from zero to one. Before/after notes-free task
readbacks agreed. No title, notes or session handle is persisted in this report.
That source process exited, discarding its private snapshot.

This existing task was only a read-only control. It has **not** been selected or
authorized for actual cancellation, and must not be reused as such by implication.
The registered process still reports `tranche28.0` with its original instance ID,
19 tools, 59 descriptors and writes false. It correctly reports disk changes
since startup. Registered Tranche 29 acceptance is **pending** a fresh client
loading the updated source; no persistent registration change was made.

No Things task was created, edited, completed, canceled, moved, deleted or logged.
No reveal, activation or UI-navigation command was sent. Persistent write settings
remain unchanged. Source-readiness does not imply live human cancellation passed.

## Future manual acceptance proposal — target not yet chosen

The user was asked for an explicitly chosen ordinary task and asked what cancel
means instead; the meaning and manual-only boundary were explained. No exact
future cancellation ID has been supplied. Assigning the read-only control or an
earlier test task would exceed that choice. An exact chosen ID and its current
open status are therefore **I cannot verify this**. This proposal is conditional;
no reveal or human cancellation is authorized in this tranche.

1. In a fresh registered Tranche 29 session, record the user's explicitly chosen
   exact stable ID as `USER_CHOSEN_EXACT_STABLE_ID`. Read that ID through supported
   APIs, observing open status and eligible ordinary active membership. Do not
   substitute a title, manufacture a task or reuse earlier test IDs automatically.
2. Prepare exactly
   `things_prepare_manual_change({"id":"USER_CHOSEN_EXACT_STABLE_ID","operation":"cancel"})`,
   omitting value. Review current open, proposed canceled, preserve fields
   title/notes/tags/deadline and disabled automatic execution/no mutation. Retain
   its returned `RETURNED_SESSION_ID` only in that process.
3. Obtain separate explicit approval to reveal that exact proposal, then call
   `things_reveal_manual_change({"session_id":"RETURNED_SESSION_ID"})` once.
   Approval of preparation or this document is not reveal approval.
4. The human cancels only that exact ordinary task in Things, preserving title,
   full notes, tags, deadline and Start/When, then reports performing the action.
   On Mac, Things documents Option-clicking its checkbox as the cancel control;
   [official Mac controls](https://culturedcode.com/things/support/articles/2785159/).
   The agent sends no cancel, complete, delete, logging or movement command.
5. Within fifteen minutes in the same process, call
   `things_verify_manual_change({"session_id":"RETURNED_SESSION_ID"})` once.
   Expect exact-ID typed active/Logbook status canceled, `outcome:verified`,
   `expected_change_observed:true`, changed fields `[status]` and no unexpected
   fields. Open, completed, disappearance or location alone must not pass. No
   cancellation date is required; observations cannot prove who made the change.
6. If inconclusive, mismatched, unavailable, expired or consumed, stop. Retain
   the sanitized result. Do not retry reveal/verification, cancel again, undo,
   compensate or automatically prepare a replacement. Any user-directed supported
   inspection and newly authorized handoff requires a fresh explicit decision;
   never reconstruct the lost snapshot or infer success from disappearance.

## Files changed relative to Tranche 29 entry

Production: `src/things3_everywhere/handoff.py`, `tools.py`, `diagnostics.py`,
`capabilities.py` (four files only).

Tests: `tests/test_manual_cancel.py` (new), `tests/contract_fixture.py`,
`tests/test_capabilities.py`, `tests/test_native_mcp_startup.py`,
`tests/test_protocol.py`, `tests/test_batch_creation.py`,
`tests/test_lifecycle.py`, `tests/test_sorting.py`.

Checkers: `scripts/check_capabilities.py`, `scripts/check_project_creation.py`,
`scripts/check_scheduling.py`. The latter two only advance schema expectations.

Documentation: `README.txt`, `docs/manual-handoff.md`, `docs/capabilities.md`,
`docs/operations.md`, `docs/tranche-15-roadmap.md` and this report. The test
compatibility helper and historical hash normalization assert only the exact
authorized manual extension; historical hashes and prior assertions remain.

## Remaining work and next scope

Tranche 29 is source-ready. Registered Tranche 29, an explicitly chosen manual
cancellation control, positive live cancellation/Logbook verification and positive
human deadline-clearing acceptance remain incomplete. Recurrence, authoritative
Start/When, checklist/heading and direct/inherited tag provenance limits remain.
The target-selection gap does not justify changing real data or repeating tests.

Recommended Tranche 30 scope: manual typed task movement contract and native
feasibility, checking exact project/area destinations and direct-parent snapshot
and readback requirements before implementation. Keep scheduling/tag changes
separate and automatic existing-task mutations blocked. **Tranche 30 has not begun.**
