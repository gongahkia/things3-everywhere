# Tranche 30 — safe manual project movement

Date: 2026-11-18. **REGISTERED TRANCHE 29 ACCEPTED.**
**TRANCHE 30 SOURCE-READY.** Source verification is recorded below. Source schema
`tranche30.0`, nineteen public tools and 59 operation descriptors. Persistent
registration is unchanged; the actual registered client remains `tranche29.0`.
No real Things mutation, reveal or UI navigation was dispatched.

## Registered Tranche 29 acceptance

The actual registered MCP reported exactly `tranche29.0`, nineteen registered
tools, 59 descriptors and `writes_enabled:false`. Two initial information calls
retained instance identity `c832852b55c5454d5bb1574febccec47`; a subsequent call
after source edits retained it and reported disk drift. The operation map covered
the nineteen registered tools. Manual cancellation appeared in the existing
prepare/reveal/verify operation lists. Automatic existing updates/completion
remained recurrence-blocked in diagnostics and the baseline guard tests;
automatic cancellation remained unsupported. No live execute call was attempted.

An existing ordinary Today task passed exact-ID, open-status, notes-free parent
inspection. Cancellation preparation returned current open, proposed canceled,
preserved title/notes/tags/deadline, a 900-second private snapshot,
`automatic_execution:false` and `mutated:false`. Explicit null and a supplied
non-null cancellation value were both rejected with `INVALID_INPUT`.
Notes-free before/after task and parent readbacks agreed. No task title, full
notes or session handle is retained here; this was not a cancellation approval.

Registered rename, notes replacement, deadline replacement and completion
preparations retained their contracts and read-only flags. The selected task had
no deadline, so registered clearing correctly returned
`inconclusive / NO_DEADLINE_TO_CLEAR` without a session. Positive clearing and
existing field comparisons passed synthetically in the actual baseline.
Native-startup tests retained the removed Shortcuts route/module/import checks
and historical contract hashes. No Shortcuts integration is present.

## Baseline and preservation

Entry branch `main`, HEAD `c36993c55e5b750a7bf783e94ef39a8104a66e28`.
The working tree already contained staged/unstaged native-restoration, Tranche 28
and Tranche 29 work and untracked reports/fixtures. Entry hashes, status and diff
were saved under ignored `.local/tranche30-baseline/` before editing. The actual
baseline command was:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

It passed **781 tests in 58.462 seconds**, without failures/errors/skips. Python
is 3.11.16; dependencies remain MCP 1.28.0, AnyIO 4.15.1 and jsonschema 4.26.0.
The manifest, launcher, CI, repository instructions, Tranche 15 audit/roadmap,
Tranches 28/29 reports, guarded task/collection readers, parent projection,
handoff lifecycle and fixtures were inspected. Older audit/roadmap source-status
paragraphs describe historical checkpoints; current executable state and this
registered acceptance govern the tranche.

Entry hashes verify that manifests, lockfile, launcher, restoration report,
original audit and all 30 preserved historical tranche documents retain their
contents; the roadmap is intentionally updated. No private receipts were edited. No pull,
reset, clean, stage, commit, push or persistent registration change was issued.
The experimental recurrence worktree was not accessed or merged.

## Input and supported destination

The existing public tool now accepts:

```json
{"id":"EXISTING_TASK_ID","operation":"move","destination":{"kind":"project","id":"DESTINATION_PROJECT_ID"}}
```

Both IDs are exact stable IDs. The typed destination has exactly `kind` and `id`;
only `project` is supported. Omit `value` entirely; explicit null is rejected.
Destination null, extra arguments/properties, invalid IDs, raw URLs/scripts and
title lookup requests are rejected before transport. Existing operations reject
any supplied destination, including null, and preserve their former contracts.

Only an existing eligible open project is supported. Direct areas, Inbox,
Someday/Anytime changes, closed projects, headings, Logbook, Trash and moving
projects into areas remain deferred. Built-in lists are never coerced to projects.
There is no public `things_move_task` or automatic movement route.

## Identity, parent observations and snapshot

The fixed internal `inspect_move` read reuses `handoffTasks`, `checkedBatchRow`,
`taskParent`, `scopedContainer` and `collectionDetails`. The original task must be
an active ordinary task, with exact case-sensitive ID, accepted `tstk`/`tslt`
class, no project/area wrapper collision and no Logbook membership. Duplicate or
unsupported identity fails closed. Preparation requires observed open status.
Recurrence classification is not a prerequisite for a human-performed move.

One source-level observation reads full title, full notes, unordered observed
tags, deadline, status and direct parent IDs. If a source parent exists, its
typed collection must contain exactly the same ID with agreeing contents and
parent context. A project child's direct area is null; its project's area is
inherited context, not a second direct parent. Direct area sources and null/null
unfiled sources are supported; null/null does not identify Inbox or a schedule.

The destination resolves uniquely through the existing application-project
reader with genuine project type, exact ID, open status and no ordinary-task or
area identity collision. Exact-ID destination membership must agree with direct
parent context. Matching member references must agree on supported contents and
parent. Project notes and unrelated tasks' contents are never fetched.

Exactly two complete observations are compared, including destination details
and membership. Changed supported fields, parent or destination produce a conflict
without retries or a session. These are **bounded sequential observations, not
an atomic snapshot**. Each invocation uses multiple Apple Events; consistency
cannot establish every intervening state, exclude changes after the final sample,
or attribute who changed an item. Changed-and-reverted states can escape detection.

Preparation retains the complete supported fields, source parent and destination
details privately in one process-local session. The response includes exact task
ID, context title, source parent, typed destination/ID, current/proposed placement,
preserved fields, human instructions, lifetime and false automatic/mutated flags.
Full unrelated notes are not exposed. An already-matching project returns
`inconclusive / ALREADY_IN_DESTINATION`, without a session or movement claim.

## Lifecycle, conflicts and verification model

The existing three-tool lifecycle remains prepare, separately approved reveal,
human action, then one-use verification. The server cannot establish
conversational approval. Preparation never implies reveal or movement permission.

Reveal repeats bounded observation, compares full supported fields, source parent
and destination details, and revalidates open-project eligibility. Changed or
contradictory observations retire the session before navigation. Failed movement
prechecks also retire it. Passing checks permit one existing `show_task` attempt;
uncertain navigation is never retried. Only the user performs the move in Things.

Verification consumes before reading, including on missing, ambiguous, expired,
unavailable or mismatched results. The exact ID must remain an active open
ordinary task with the intended direct project, null direct area, valid typed
open destination and agreeing membership. Source disappearance alone is never
proof. Completed, canceled, missing, logged or wrong-ID tasks cannot verify.
Title, full notes and deadline must remain equal.

| Field | Interpretation |
| --- | --- |
| `placement_verified` | Same eligible open ordinary task belongs directly to the intended valid typed project with agreeing membership. Null for unavailable/conflicting observation. |
| `content_fields_preserved` | Title, full notes and deadline are exactly unchanged. Tags/status are separately checked. Null for unavailable comparison. |
| `observed_tags_changed` | Unordered observed tags differ; added/removed names are explicit in `observed_tag_difference`. Null for unavailable comparison. |
| `overall_verification` | `verified` only when all required comparisons pass; `mismatched` for placement/content failure; `inconclusive` for unresolved tags or unavailable/conflicting observations. Read errors may retain outer outcome `unavailable`. |

The current tag projection is `name of tags of t`. It does not identify direct
assignments or reliably distinguish inherited project/area tags. Equal observed
sets satisfy the established comparison, without establishing provenance. Changed
tags may reflect inheritance or user edits: placement/content may pass separately,
but overall verification is `inconclusive / OBSERVED_TAGS_CHANGED`. The service
does not claim direct tags were preserved, ignore differences or compensate by
editing tags. Existing field/status handoff tag comparisons are unchanged.

The 900-second lifetime, 32-session cap, instance-specific handles, one reveal
attempt, one-use verification, monotonic expiry, sanitized failures and bounded
128 tombstones remain. No private task contents are persisted. There are no move
retries, repairs, compensating actions or automatic replacement sessions.
`RECURRENCE_UNSAFE`, `SCHEDULING_UNVERIFIED`, creation routes, navigation approval,
cancellation and deadline clearing remain intact. Human movement does not make
automatic movement safe. Start/When, checklists, reminders, recurrence and Cloud
sync remain outside comparison.

## Verification evidence

Final full-suite command:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

**PASS: final run 833 tests in 56.768 seconds, no failures/errors/skips.** This is the
781-test baseline plus 51 movement tests and one stdio movement contract test.
Focused and repeated runs are included in that total, not added again. The
earlier complete run passed 832 tests before the final reveal-timeout regression
was added. A subsequent 833-test run passed in 61.209 seconds; the final run also
includes the internal adapter protocol declaration. Repeated runs are not a
separate contribution to the final count.

The new focused tests cover validation/nulls/unknown fields; project, unfiled and
direct-area sources; typed identities, status, membership contradictions and
no-ops; private full snapshots; reveal conflicts/expiry/one attempt; read and
navigation timeouts; exact-ID success, wrong/missing/logged/closed destinations;
field/tag changes; non-atomic conflicts; session consumption and no compensation.
Two native AppleScript guard tests execute extracted production handlers with
mocked public-interface values, never live task movement. A stdio protocol test
covers the new typed contract without writes or reveal.

Initial focused capability verification failed because diagnostics measured
40,002 bytes against the unchanged 40,000-byte bound. Shorter new manual
diagnostic wording brought it below the existing limit; the assertion and
production timeouts were not changed. Exact asserted normalization of the
authorized schema/descriptor additions preserves historical contract hashes.

All twelve established `scripts/check_*.py --fake` MCP checkers passed. Their
existing limitations remain explicit: the projection fixture has an empty Inbox,
so its positive Inbox notes comparison is `INCOMPLETE`; scheduling metadata still
marks UI When equivalence, rollover and known-repeating controls incomplete, with
activation filtering not implemented. These are not skipped Python tests or
accepted scheduling claims. No standalone formatter/linter/type-check workflow
is configured in the manifest/CI.

Fresh production `scripts/check_capabilities.py --live` passed: source
`tranche30.0`, nineteen tools, 59 descriptors, stable repeated instance and writes
false, with zero task-tool calls. Python compilation, all eight AppleScript
compilations, shell syntax and diff checks passed. Documentation validation
passed for 52 Markdown files.

| Check | Command / outcome |
| --- | --- |
| Complete Python suite | Command above: 833 tests passed. |
| Movement focus | `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -p 'test_manual_move.py' -q`: 51 passed. |
| Stdio protocol focus | `test_protocol.py`: 20 passed, including the movement stdio contract; the same case passed in both final complete suites. |
| Existing handoffs/clearing/cancellation, parent details and project identity | `PYTHONPATH=tests THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest test_handoff test_logged_handoff test_manual_clear_deadline test_manual_cancel test_manual_move test_details test_creation_identity test_project_containers -q`: 236 passed; included in full suite, not double-counted. |
| Twelve synthetic MCP checkers | `check_mcp`, `check_workspace`, `check_batch`, `check_batch_creation`, `check_capabilities`, `check_lifecycle`, `check_projections`, `check_project_creation`, `check_scheduled_creation`, `check_scheduling`, `check_sorting`, `check_ui`, each `scripts/NAME.py --fake`: all passed. |
| Capability diagnostics | `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_capabilities.py --live`: passed, diagnostic calls only. |
| Python compilation | `.venv/bin/python -m compileall -q src tests scripts`: passed. |
| AppleScript compilation | `osacompile -o TEMP_OUTPUT EACH_SOURCE` for all eight source/script files: passed, without execution. |
| Documentation | `.venv/bin/python scripts/check_docs.py`: 52 Markdown files passed. |
| Shell | `sh -n scripts/run_mcp.sh`: passed. |
| Diff hygiene | `git diff --check HEAD`: passed. |
| Preservation | Entry SHA-256 comparisons: manifests, lockfile, launcher, restoration report, audit and historical tranche documents passed. |

## Live read-only preparation

The registered project discovery exposed seven existing open projects. A bounded
read-only project query found an existing open ordinary task. A fresh production
stdio process then independently read that exact task and its parent, read the
different destination using `things_get_collection`, and prepared movement:

| Observation | Exact evidence |
| --- | --- |
| Task ID | `4PkS3ZqrQfXF6fFfA7FoMG` |
| Initial status | `open` |
| Source direct project | `2uDXRQbE2yYDPieXMsyZU8` |
| Source direct area | null |
| Destination project | `68P66t8LWGY7KenTaP4jcL` |
| Destination | Genuine `project`, open, `application_projects` membership |
| Preparation | `prepared`, current source project, proposed destination project, null direct area |
| Preserved fields | title, full notes, observed tags, deadline, status |
| Flags/lifetime | `automatic_execution:false`, `mutated:false`, 900 seconds |
| Notes-free task/parent before versus after | Equal |
| Same-source-project no-op control | `inconclusive / ALREADY_IN_DESTINATION`, no extra session |
| Fresh source diagnostics | `tranche30.0`, 19 tools, 59 descriptors, stable instance, writes false |

The process held one session after preparation and still one after the no-op,
then exited, discarding its private snapshot. No notes, titles or session handles
are retained in this report. This is positive read-only preparation evidence,
not a human movement control or approval to use that task for a real move.

The actual registered client remains accepted Tranche 29 at the original instance
with disk drift. A fresh Codex client is required for registered Tranche 30
acceptance. No persistent registration or write-policy setting was changed.

## Conditional future manual acceptance proposal

**No task/destination pair has been user-approved for a real move.** The exact
read-only control above is a reviewable candidate only; it must not be moved or
revealed without new approval. I cannot verify a user-approved movement target
because none was supplied. If the user explicitly chooses these exact IDs:

1. Reconnect a fresh client and accept registered `tranche30.0`, 19 tools, 59
   descriptors, stable identity and disabled writes. Previous private sessions
   cannot be recovered or transferred.
2. Re-read exact task `4PkS3ZqrQfXF6fFfA7FoMG`, confirm open status and current source
   project `2uDXRQbE2yYDPieXMsyZU8`, and independently validate open destination
   `68P66t8LWGY7KenTaP4jcL`. Stop if observations differ from the approved proposal.
3. Prepare only the approved request:

   ```json
   {"id":"4PkS3ZqrQfXF6fFfA7FoMG","operation":"move","destination":{"kind":"project","id":"68P66t8LWGY7KenTaP4jcL"}}
   ```

4. Review the fresh proposal. Preserve title, full notes, deadline, open status,
   direct tags and Start/When. Observed tags may change through inheritance;
   differences must be explicit and block full verification while unresolved.
5. Obtain **separate reveal approval**, then call once:

   ```json
   {"session_id":"FRESH_RETURNED_SESSION_ID"}
   ```

   Tool: `things_reveal_manual_change`. No reveal has been executed here.
6. Only the user manually moves that exact task to that exact project in Things.
   The agent dispatches no move and changes no fields or tags.
7. After the user reports completion, call `things_verify_manual_change` once
   with that fresh session ID. The session binds exact task
   `4PkS3ZqrQfXF6fFfA7FoMG`; no title or replacement task can substitute. An optional
   independent `things_get_task` with that exact ID and `include_parent:true`
   may corroborate the result but cannot replace the consumed snapshot.
8. Stop on expiry, changed source/destination, wrong parent, content/tag mismatch,
   missing/logged/closed task, read failure or partial verification. Review the
   exact ID manually. Do not retry, compensate, recreate a session automatically,
   or use any previous creation approval as movement authorization.

Live reveal and user-performed movement remain unverified. Recommended Tranche 31
scope is fresh registered Tranche 30 acceptance followed by one separately
approved manual project-to-project control, including observed-tag outcomes.
Do not expand destinations or automatic mutation. Tranche 31 has not begun.

## Files changed relative to entry

Runtime: `src/things3_everywhere/adapter.py`, `capabilities.py`, `details.py`,
`diagnostics.py`, `handoff.py`, `model.py`, `service.py`, `things.applescript`, `tools.py`,
`transport.py`.

Checks/tests: `scripts/check_capabilities.py`, `check_project_creation.py`,
`check_scheduling.py`; `tests/contract_fixture.py`, `fake_server.py`,
`test_batch_creation.py`, `test_capabilities.py`, `test_lifecycle.py`,
`test_native_mcp_startup.py`, `test_protocol.py`, `test_sorting.py`; new
`tests/test_manual_move.py`. Existing test/checker edits retain historical hashes
and assertions while recognizing the authorized schema extension/version.

Documentation: `README.txt`, `docs/capabilities.md`, `manual-handoff.md`,
`operations.md`, `tranche-15-roadmap.md`; new `docs/tranche-30-report.md`.
Historical Tranche 28/29 reports and receipts remain unchanged. Ignored baseline
and synthetic checker output files are local verification artifacts only.
