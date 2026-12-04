# Tranche 32 — native area containers and typed placement

## Outcome and baseline

**Source-ready; no live creation acceptance.** Source schema `tranche32.0`
exposes twenty public MCP tools and 59 operation descriptors. All original
nineteen tool definitions remain byte-exact. `create.area` replaces the old
`unsupported.create_area`; preview support, executable implementation and
synthetic-only acceptance are distinct descriptor fields. No additional helper
setup or Apple Shortcuts integration is introduced.

Project-container title/field acceptance descriptors now reflect the established
Tranche 31 live evidence (`tranche31_live`). This records the preserved control,
not additional creations or universal live coverage of every optional subset.

Entry branch was `main`, HEAD
`d21030e2660f11e98ded6426bdbc2e189c30b977`. Entry state already contained a modified
Tranche 31 report, the independent project-verifier correction and its two
untracked regression files. They are preserved. Dependencies, lockfiles,
historical reports and private receipts remain unchanged. No Git history/index
operation or recurrence-worktree access was performed.

The full baseline was re-established: **887 tests passed**, zero failures,
errors or skips, in 70.365 seconds. Tranche 31's original production creation
receipt and initial independent failure remain intact. Its later successful
read-only recovery is a separate event at 2026-11-18T07:10:44Z, not a rewrite of
the first result or an atomic creation-time snapshot.

Private baseline snapshots, hashes, installed dictionary, logs, live read-only
responses and inventory are under ignored `.local/tranche32-ce4hi8tc/`. Private
project/task content is not reproduced in this report.

## Public interface and native evidence

The [official AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents `make new area with properties {name:...}` and also demonstrates
creation-time `tag names`. This release deliberately supports title only, mapping
it to `name`. The installed dictionary confirms area `tsaa` inherits list `tsls`,
with read-only stable ID, writable name, tags and to-dos; `make` returns an object
specifier. Area has no declared status, deadline or notes. Optional fields,
children, projects, arbitrary scripts and raw parameters are rejected.

The [official URL reference](https://culturedcode.com/things/support/articles/2803573/)
documents task destination `list-id` and project `area-id`, with no `add-area`
command. Native area creation therefore uses **`applescript_make_area`**, never a
fabricated URL. These documentation examples were not executed during research.

```json
{"fields":{"title":"Engineering"},"execution":"preview"}
```

Title must be nonblank valid Unicode, without NUL, at most 500 Unicode characters.
No normalization, trimming, truncation, implicit tag creation or optional
properties are applied. Unknown envelope keys are rejected. The native script
independently checks the fixed operation, keys and Unicode scalar title bound.
Input is JSON stdin, never shell interpolation or generated AppleScript source.

## Preflight, dispatch and verification

Preview checks Things/dictionary compatibility and scans at most 500 typed
application areas with a 2,000,000-byte UTF-8 name budget. It validates actual
area classes and stable IDs, rejects duplicate identities and counts byte-exact
name matches. An exact name blocks execution with `AREA_NAME_EXISTS`; distinct
names are not identity selectors. Zero areas is successful empty data. Preflight
performs no mutation and is not a reservation against other clients.
The application-project count must also fit the 500-project readback budget
before dispatch; a known oversized verification scope fails preflight.

The module area-attempt slot and existing shared service write lock reject busy
requests without queuing. Future execution requires separate exact-request user
approval, explicit `execution=execute` and process-local write opt-in. Native
preflight is repeated immediately before one fixed `make new area`. The returned
object supplies the ID directly. No title search reconstructs its identity.

Readback uses only that ID and requires exactly one genuine `tsaa` member of
application areas, the exact name, observed tags `[]`, zero direct to-dos and
zero assigned projects. No unsupported area status, deadline or parent property
is invented. Project children are excluded from the direct-to-do count. Because
area does not declare a project collection in the installed dictionary, project
counting uses at most 500 application projects and their supported direct area
parents. Coverage is these supported public collections, not Trash or arbitrary
historical records. Failed or missing properties/counts are unavailable and fail
verification; they are never represented as zero.

The independent `scripts/check_created_area.applescript` takes
`{"area_id":"RETURNED_NATIVE_ID","fields":{"title":"EXACT_TITLE"}}`
on stdin. It independently checks typed identity, exact name, empty tags, zero
area-collection to-dos and zero assigned application projects. Zero total area
to-dos is stronger than zero direct to-dos for this new-empty-area control. Its
reads are independent of the production response, with no mutation/navigation.

Native requests are capped at 8,192 bytes; observations and parsed records at
200,000 bytes. Existing timeouts remain 10 seconds for dictionary reads, 15 for
Apple Events and 20 for native subprocesses. Creation uses no callback receiver.
An acknowledged creation with a missing/invalid ID or failed readback is
accepted-but-unverified. A lost dispatch/result or post-dispatch timeout is
unknown. Valid recovery IDs, stages and sanitized errors remain in private
receipts. Keep those receipts; the response is not an automatic durable journal.
There is no retry, fallback, corrective write, compensation or deletion.

## Task and project placement

Direct-area task creation preserves the existing Things URL `add` route,
exact typed area destination and callback task ID. It still supports supplied
title only. Notes, tags and deadline combinations retain `AREA_FIELDS_UNVERIFIED`;
scheduling retains `SCHEDULING_UNVERIFIED`. Verification requires an ordinary task,
matching direct area parent, absent project parent, exactly one raw area
collection match, exactly one direct-area match and zero Inbox memberships.
Duplicate/missing raw collection counts now fail alongside direct-count checks.
Inheriting an area's relationship through a project is insufficient.

Project creation's optional exact `area_id` remains preview-only under
`PROJECT_AREA_UNVERIFIED`. Correct, wrong, absent, missing and masquerading parent
cases are covered synthetically. A missing/ambiguous typed destination cannot
trigger area creation or fallback. Existing-task execution still requires safe
recurrence and remains blocked by `RECURRENCE_UNSAFE`. Batch area restrictions,
manual handoff, scheduling and navigation approval boundaries are unchanged.

## Verification results

- Final complete suite: **929 passed**, zero failures, errors or skips, in
  81.212 seconds. This is 887 baseline plus 42 new tests; focused totals are not
  added again.
- Focused area/placement/independent-area/existing creation run: 68 passed.
  Another overlapping creation/capability/native-startup run passed 165; it is
  not an additional test count.
- All **13 synthetic MCP checkers passed**, including the new area checker.
  Native execution tests replace every Things event with local handlers;
  synthetic success, duplicate rejection, permission/timeout/receipt failures,
  missing IDs, wrong classes, wrong content and child counts retain no-retry
  behavior. These do not constitute live area execution evidence.
- All **10 AppleScript files compiled**. Python compilation and launcher shell
  syntax passed. Documentation and whitespace validation are recorded in the
  final verification evidence.
- The original diagnostics-size assertion remains below 40,000 bytes; no limit,
  timeout, golden compatibility hash or unrelated assertion was relaxed.

Intermediate failures remain in private logs: new fixture subtests initially
retained earlier synthetic creations and correctly hit the duplicate gate; their
independent scenarios now reset fixture state. A synthetic AppleScript fixture
needed parentheses around a Foundation result before integer coercion. The first
integration run found current inventory assertions, a redundant descriptor split
exceeding the diagnostics bound and legacy placement fixtures missing the newly
required raw area count. Those assertions/fixtures were updated to the authorized
interface, and redundant metadata was removed. No production safeguard was
weakened. Final tests passed after those corrections.

## Live read-only observations and registered status

Both fresh source and the actual registered MCP returned **zero areas**, without
error or truncation. A new-area preview preserved its exact title, reported
zero duplicates and only `READ_ONLY`, with `supported_for_execution=true` and
`mutated=false`. Unknown area detail/task/project destinations returned
`NOT_FOUND` without fallback. One existing project and one ordinary task's parent
relationships were read without notes; their established supported kinds and
relationships remained available.

Read-only instrumentation forbade adapter creation methods, non-read native
operations and callback receiver binding. It recorded **zero real creation
dispatches, zero callback binds and zero UI navigation commands**. No Things
editing, movement, completion, cancellation or deletion was issued.

Fresh source diagnostics reported `tranche32.0`, twenty tools, 59 descriptors,
stable instance identity and disabled writes. The actual registered client still
reports **`tranche31.0`, nineteen tools and 59 descriptors**, writes false, instance
`dc7a2ec0765b5f92db4f37c44d81c602`, with disk changed since startup. This is not
registered Tranche 32 acceptance. No client was reconnected or registration
changed. Positive live area/child-count/placement controls remain unavailable.

## Staged future acceptance

First separately accept a newly loaded registered Tranche 32 interface, leaving
persistent writes disabled. No action below is authorized by this report.

### Stage 1 — one empty native area, separate exact approval

Recheck the following exact preview immediately before any approved execution:

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 32 area acceptance — 20261118 — 4f908a"
  },
  "execution": "preview"
}
```

Future tool: `things_create_area`. Proposed exact execution request, requiring
new separate approval:

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 32 area acceptance — 20261118 — 4f908a"
  },
  "execution": "execute"
}
```

Use the production CLI with process-local
`THINGS_ALLOW_WRITES=true` only for that separately authorized invocation and its
children. Persistent registration stays false. Dispatch once and preserve the
complete receipt and native returned ID. Require one actual `tsaa` application
area with that exact ID/name, observed tags `[]`, zero direct to-dos and zero
assigned projects. Independently pass that ID and the exact title to
`scripts/check_created_area.applescript` as JSON stdin; require agreement and
zero total area-collection to-dos. Expected defaults are verification conditions,
not current live acceptance claims.

Any timeout, missing/ambiguous ID, unavailable read or mismatch stops the test.
Preserve private evidence and any valid returned ID; inspect that ID read-only.
Never search by title to substitute identity, repeat creation, repair or delete.
Another attempt requires new approval. Stage 1 approval never authorizes Stage 2.

### Stage 2 — one title-only direct-area task, separate approval

Only after Stage 1 identity is independently accepted, discover/recheck that
exact area ID and propose one exact title-only task via `things_create_task` with
`destination.kind=area`. Capture its callback ID and verify ordinary-task class,
exact content/defaults, direct area parent, no project parent, raw/direct counts
of one and zero Inbox count. Use the existing independent task placement reader.
Do not run automatically after Stage 1 or add optional area fields.

### Stage 3 — project-area investigation, separate scope and approval

Only after a verified area exists, investigate one exact project-area proposal.
Keep `PROJECT_AREA_UNVERIFIED` until its implementation and independent live
acceptance contract meet their own gates. Stages 1/2 do not enable or authorize
project placement. No stage is an automatic sequence or a cleanup plan.

## Changes and next boundary

New production files: `area_creation.py` and `area_creation.applescript`.
Integration changes: adapter, service, fixed transport allowlist/dictionary gate,
tool definition, schema and capability descriptor. Existing direct-area placement
validation additionally requires its already-fetched raw collection count.

New verification files: area/native synthetic fixtures, area creation and
placement tests, independent area verifier/tests and synthetic MCP area checker.
Existing test/checker edits advance exact schema/inventory assertions or supply
the newly required placement field. Historical compatibility hashes stay intact.
Documentation changes are capabilities, destination/project creation, operations,
the Tranche 15 roadmap and this new report. The detailed entry-relative inventory
is retained privately with verification evidence.

**Tranche 32 is source-ready, not registered/live-area accepted.** Recommended
Tranche 33 scope is registered Tranche 32 acceptance and, only with separate
exact-request approval, Stage 1 empty-area live acceptance. Direct-area task and
project placement remain later independent gates. No Tranche 33 implementation
or pending Tranche 30 manual movement was started.
