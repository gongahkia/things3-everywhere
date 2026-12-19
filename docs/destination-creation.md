# Destination-aware creation

> Current source: `tranche37d.0`, 33 tools / 73 descriptors. Since the accepted `tranche34.0` candidate, the source added approved task creation, delete and Put Back through Things' Trash, project edits, checklist reads, and Touch ID approval; fresh registered acceptance is pending. Historical evidence below does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

Current source schema **`tranche32.1`** retains `things_create_task` and
`things_create_tasks` for bounded sequential batches. New project containers use
[`things_create_project`](project-creation.md), a distinct operation. The original singular tool
definition and defaults are unchanged.
The public arguments remain `fields`, optional top-level `destination`, and
`execution` (default `"preview"`). Destination is never an editable task field.

```json
{"fields":{"title":"Synthetic task"},"destination":{"kind":"project","id":"DISCOVERED_PROJECT_ID"},"execution":"preview"}
```

Discover stable IDs through `things_list_collections`. Names are descriptive;
duplicate names never select a container. Unknown keys, conflicting selectors,
malformed IDs and unsupported kinds fail validation. Without `fields.when`, omitted destination means
Inbox, as does `{"kind":"builtin","id":"Inbox"}`. Other built-ins are unsupported.
Update and completion do not accept destination.

## Small sequential batches (Tranche 25)

```json
{
  "tasks": [
    {"fields":{"title":"Review backend architecture","notes":"Inspect API and database boundaries.","deadline":"2026-12-10"},"destination":{"kind":"project","id":"DISCOVERED_PROJECT_ID"}},
    {"fields":{"title":"Prepare engineering notes","tags":["Pending"]},"destination":{"kind":"project","id":"DISCOVERED_PROJECT_ID"}}
  ],
  "execution":"preview"
}
```

The example is a proposal only. `Pending` must already exist uniquely. The new
tool requires 1–5 entries, each with required `fields.title` and optional
`destination`. Execution defaults to preview. Each entry uses singular creation
validation, including independent notes, tags and date-only deadline. Omitted
destination defaults to Inbox unless `when` changes the scheduling preview
contract. Every unknown top-level or entry key is rejected, including entry-level
`execution`; there is no raw script, URL, SQL or JSON passthrough. Duplicate input
titles use exact Unicode equality without trimming/case folding and reject every
duplicate index. Distinct titles do not establish uniqueness in Things.

Executable batch destinations are **Inbox and explicit open project IDs only**.
Inbox uses the existing AppleScript route with notes up to 20,000 characters;
projects use the existing URL route with notes up to 10,000. Both admit title,
notes, existing tags and date-only deadline. Supplying any valid `when` retains
`SCHEDULING_UNVERIFIED`; any area adds `BATCH_AREA_UNVERIFIED`, including title-only
area requests. Either blocks execution of the entire batch. Invalid scheduling,
reminders, recurrence and other unsupported fields are rejected. Singular area
previews and its existing restrictions remain unchanged.

### Full preflight and preview

All entries are syntactically validated before eligibility reads. Every eligible
entry then uses the singular preview to resolve the exact destination, open-project
status, supported fields and uniquely existing tag names. Local dispatcher
prerequisites are checked without opening a URL or binding a callback. The native
eligibility read exercises app/dictionary/read availability; callback port and URL
delivery availability cannot be proven without execution and are not claimed.
Aggregate resource limits and duplicate titles are checked before dispatch.
An invalid item rejects the whole batch with indexed, sanitized reasons; valid
siblings are `not_attempted`, never silently removed and executed.

The response includes `operation=create_batch`, overall `outcome`,
`requested_count`, caller-ordered zero-based `items`, `verified_count`,
`attempted_count`, `mutated`, `retry_safe=false`, authorization, recovery and
non-atomic semantics. Each successfully preflighted item includes its normalized
request, resolved destination, selected backend/notes limit, expected properties,
execution blockers and `supported_for_execution`. That last flag describes field
and destination support, independent of write permission. A valid preview has
overall `outcome=preview` and item `outcome=not_attempted`; `READ_ONLY` does not
prevent inspecting it. Rejected previews return `rejected_before_dispatch`.
Envelope/count/aggregate preview-size failures have a sanitized top-level error.
Previews dispatch no creation, bind no receiver, change no policy and grant no
approval. Preflight is neither a reservation nor an atomic snapshot.

### Execution and partial results

Real execution requires **separate explicit approval of the exact batch**, a
process-local `THINGS_ALLOW_WRITES=true` opt-in and `execution="execute"`.
Historical single-task approvals do not authorize batches. This tranche exercised
execution only through synthetic transports. It did not enable writes or change
persistent MCP registration.

The entire batch holds the existing service write lock. Every item rechecks local
prerequisites, then calls singular creation exactly once. That path revalidates
destination/tag eligibility immediately before dispatch and performs unchanged
stable-ID content and placement verification. It checks ordinary task kind,
exact title/notes, observed tag set, exact deadline or absence, open status and
destination. Project tasks require the exact direct project ID, one project
membership and zero Inbox membership. Inbox keeps its existing verification.
Only after verification and receipt capture does the next item begin.

Overall execution is `verified`, `stopped` or `rejected_before_dispatch`.
`stopped` and rejection set MCP `isError=true` **with the structured batch body**;
callers must inspect that body, not discard it as a generic error. Item outcomes:

| Outcome | Meaning |
| --- | --- |
| `verified` | Singular content and destination verification passed; full receipt retained. |
| `accepted_unverified` | Acknowledgment or identity was returned but the required evidence is incomplete/mismatched. Recovery ID is retained when available. |
| `unknown` | Dispatch may have happened, including callback timeout/interruption. |
| `rejected_before_dispatch` | An explicit preflight/support/policy/eligibility/lifetime check rejected this item before dispatch. |
| `not_attempted` | Preview or an untouched sibling/remainder; no singular execute call made. |

For example, `[verified, verified, unknown, not_attempted, not_attempted]` is
`stopped`, `verified_count=2`, `attempted_count=3`. Nothing may report that as
“nothing created.” `mutated=null` means mutation is uncertain; otherwise it is
true when any item verified and false when none dispatched. `attempted_count`
counts verified/uncertain attempts, not definitive pre-dispatch rejections.
Each reached item retains the original singular success/error receipt. A duplicate
returned ID stops with both receipts and `DUPLICATE_CREATED_ID`. An unexpected
oversized receipt is compacted to a sanitized unverified receipt retaining its ID.

Stop at **every nonverified result**, including known pre-dispatch failures after
earlier success. Never retry, continue, repair placement, move, roll back, delete
or reconstruct an ID through title search. Receipts and recovery IDs are private
response data, absent from diagnostics/logs. Preserve them privately, inspect exact
acknowledged IDs read-only, and involve a human for unknown outcomes without IDs.
No automatic remainder restart is available. A deliberate new request requires a
fresh review and separate approval. Process interruption has no durable journal:
previously returned receipts remain evidence; an in-flight response can be lost.

### Resource and concurrency limits

| Resource | Initial limit |
| --- | --- |
| Task count | 1–5 |
| Serialized request | 524,288 bytes of compact ASCII-escaped JSON |
| Aggregate notes | 100,000 Unicode characters and 262,144 UTF-8 bytes |
| Per-task fields | Existing title 500, tags 25 × 80, notes Inbox 20,000 / URL 10,000; unchanged date validation |
| Preview body | 750,000 bytes of compact ASCII-escaped JSON, checked before dispatch |
| Individual receipt | 350,000 bytes with private recovery identity retained on overflow |
| Complete body / MCP envelope | 2,600,000 / 8,000,000 bytes, including both MCP copies |
| Batch lifetime | 900 seconds from preflight; admit another item only with 180 seconds remaining |
| Individual transport | Existing dictionary timeout 10s, native subprocess 20s / Apple Event 15s, callback TTL 60s and callback request 8,192 bytes |
| Concurrent process-local batch attempts | One, including previews; competing attempts fail `CREATION_BATCH_BUSY`, without a queue |

Response caps follow from the checked preview plus at most five bounded receipts;
tests also measure Unicode escaping and both MCP result copies. Large Unicode
requests can hit serialization/preview limits before character limits. The 180s
admission reserve covers the existing bounded production item path; batch expiry
does not kill an in-flight mutation or interrupt receipt reconciliation. This is
a cooperative lifetime bound, not a hard real-time guarantee during OS/process
suspension. Single writes on the same service cannot interleave with a batch.
Other processes are not locked; there is no global exactly-once delivery,
cross-process atomicity, persistent queue, worker or database.

Synthetic MCP check: `scripts/check_batch_creation.py --fake`. Registered source
acceptance requires a later fresh Codex session: **18 tools, `tranche25.0`, 57
operation descriptors**. See the [Tranche 25 report](tranche-25-report.md).

## Scheduled creation previews (Tranche 24B)

The same public tool accepts optional `fields.when`: exact lowercase `today` or a
validated `YYYY-MM-DD`. This names the URL request, not an activation-date alias.
Omission preserves all existing creation behavior. Null, empty, boolean, invalid
dates, natural language, tomorrow/evening/anytime/someday, reminders and times are
rejected by this narrow contract. Deadline remains independent and may accompany
`when`. All scheduled notes use the URL limit of 10,000 Unicode characters.

```json
{"fields":{"title":"Synthetic scheduling preview","when":"2032-02-29","deadline":"2032-03-03"},"execution":"preview"}
```

This example is offline/synthetic, not a proposed live acceptance request.
Preview selects `things_url`, preserves destination omission in `normalized_request`
and reports `SCHEDULING_UNVERIFIED`. No destination supplies no `list-id`; the
preview describes an unfiled organizational request without promising Inbox
membership. Project and direct-area IDs remain separate `list-id` selectors.
Explicit Inbox plus `when` additionally reports `INBOX_WHEN_CONFLICT`; the pure
builder rejects that contradictory selector. Area scheduling retains
`AREA_FIELDS_UNVERIFIED` as well. Today is never a destination alias.

Eligibility reads check existing tags and any explicit organizational container;
with no container the existing Inbox preflight is used only for app/tag eligibility.
No scheduling property is sent to that read script. Preview opens no URL and
binds no receiver. Service, adapter, native transport, URL transport and dispatch
attempt reject scheduled execution even under an enabled immutable policy.
There is no automatic AppleScript fallback or create-then-reschedule route.

The pure evidence comparator separates identity, content, organizational placement,
requested Start and deadline. Its `StartObservation` input seam is synthetic only:
there is no production supported Start reader. Raw activation and membership leave
Start unknown. Current live creation verification is unchanged and is never called
for a scheduled request. Details and readiness B are in
[scheduling observations](scheduling-observations.md) and the
[Tranche 24B report](tranche-24b-report.md).

## Routing and accepted fields

| Destination | Execution route | Executable fields |
| --- | --- | --- |
| Inbox or omitted | Existing AppleScript creation | Title, notes, existing tags, date-only deadline |
| Explicit project ID | Official Things `add` URL and bounded callback | Title, notes, existing tags, date-only deadline |
| Explicit direct area ID | Same Things URL backend | Title only; live placement untested |

URL notes for projects and areas allow at most **10,000 unencoded Unicode code
points**; Inbox keeps its **20,000-character** limit. The public field schema accommodates Inbox while
shared destination-aware validation enforces the selected limit at CLI/MCP,
service, adapter and URL transport boundaries. Oversized project notes return
`URL_NOTES_LIMIT` before destination reads, binding or dispatch, including during
preview. Values are never truncated. The normalized request distinguishes omitted
notes/tags from explicit `""`/`[]`; Inbox and projects support both forms, while
area previews retain those values and block their execution. Deadline must
be a valid date-only `YYYY-MM-DD`, without natural-language parsing or clearing.

Area previews retain optional fields and report `AREA_FIELDS_UNVERIFIED` whenever
anything besides title is supplied, including empty notes or tags. Those executions
fail with `UNSUPPORTED_CREATION_COMBINATION` before reads/binding/dispatch. A
title-only area execution still needs a unique eligible typed area and separate
human approval; discovery and preview are not approval. There is no AppleScript
project/area fallback,
Inbox-then-move path, second backend attempt or parent-property correction.

All destinations are checked through supported typed exact-ID reads. A project
must resolve uniquely in the active application project collection with open
status. Wrong kinds, missing objects, ambiguous identity and closed projects fail
closed. Eligibility is revalidated immediately before URL dispatch. These are
sequential reads, not a lock against Things, other clients or Cloud. Area status
is unavailable in the installed dictionary; recurrence stays unknown. Open status
is not evidence of nonrecurrence. Existing-task execution restrictions remain.

## Preview and authorization

Preview resolves destination and any requested existing tags without binding a
socket or opening a URL. It returns `creation_backend`, `normalized_request`,
resolved destination, explicitly supplied fields, separate `default_properties`,
`backend_limits` and `execution_blockers`, including `READ_ONLY` where applicable. Default notes
are empty, tags empty, deadline absent and status open. A preview is neither a
lock nor human approval, and never enables writes or executes afterward.

Execution requires explicit `execution="execute"`, process-local
`THINGS_ALLOW_WRITES=true`, validated fields and fresh eligibility checks. The
registered MCP remains `THINGS_ALLOW_WRITES=false`. The adapter, URL attempt,
dispatcher and fixed opener each enforce execution policy. Process-local opt-in
is passed only to the child opener. Neither an execute flag nor a previous live
experiment authorizes a new real task. A separately approved exact request is
required for live testing.

## URL and callback contract

The [official URL scheme](https://culturedcode.com/things/support/articles/2803573/)
supports `things:///add` with an exact `list-id` for a project or area. The pure
builder and project execution transport support documented title, notes, existing
tag names and date-only `deadline`. These combinations are implemented and
synthetically tested. One separately approved combined project request has passed
live acceptance; area execution remains title-only pending separate acceptance.
Deadline means deadline, not start date. Values are UTF-8 percent encoded,
including reserved characters, Unicode, multiline text and callback URLs.
Notes have a maximum of 10,000 unencoded characters. Unknown tags may be silently
ignored by Things; the bridge resolves each requested name uniquely before
binding and again immediately before dispatch. A returned name must match the
requested UTF-8 bytes exactly; app comparison/coercion is not sufficient. Tags
are at most 25 distinct exact existing names of at most 80 code points; ASCII
commas, CR/LF and surrounding whitespace are rejected. Empty tags encode as an
empty parameter without requesting a new tag. The read interface exposes the
native tag collection without an established direct/inherited assignment split.
The verifier compares its entire observed name set, without hierarchy expansion
or allowance for extra inherited tags. A mismatch remains accepted-unverified. Multi-task `titles`,
clipboard input, executable scheduling, reminders, headings, checklists, project/area
creation, recurrence and arbitrary URL parameters are rejected. No authorization
token is requested or embedded for `add`.

Each execution reserves one dynamically assigned port bound to **127.0.0.1 only**.
A fresh random 256-bit path correlates the active request's `x-success`, `x-error`
and `x-cancel` callbacks. The receiver runs synchronously with a 60-second
operation deadline, no background service or task database. It rejects wrong or
missing correlation, duplicate callbacks, incorrect Host/peer, request bodies
and transfer encoding. Header reads have an 8 KiB total cap, callback targets a
4 KiB cap, and socket reads a 0.5-second timeout bounded by the operation deadline.
The receiver closes on completion, timeout, error or caught interruption.
A hard process termination remains outside normal teardown guarantees.

Only one `open location` dispatch is attempted. Its stdin JSON is data, never
executable source or a URL in process arguments. Success must contain exactly one
valid `x-things-id`; multiple IDs are rejected. Error, cancellation, malformed
callback and timeout remain distinct sanitized codes. Dispatcher acknowledgment
alone does not establish creation. The correlation is a capability, not proof
that Things originated a callback. HTTP callbacks may involve a browser and its
history; delivery is not guaranteed. Raw URLs, correlations, private IDs, notes
and exception text do not enter diagnostic logs.

## Verification, receipts and recovery

The callback's stable ID is read through the existing AppleScript adapter with
active ordinary-to-do and exact-ID guards. Content verification checks title,
notes, observed tags, date-only deadline and open status. Missing/unfetched
properties fail rather than becoming known absence. Raw `tstk` and `tslt` classes
remain supported behind exact-ID, typed-membership and project-exclusion guards. Every project creation checks supplied fields and omitted defaults; unexpected inherited tags remain unverified.
Destination verification is separate:

| Destination | Required observation |
| --- | --- |
| Inbox | One exact-ID Inbox match; no project or area parent |
| Project | Exact direct project ID; one exact-ID project collection match; zero Inbox matches |
| Direct area | Exact area ID; no project parent; one exact-ID direct area match; zero Inbox matches |

The area count is drawn from the requested typed area's exact-ID to-do collection
and includes only references with no project parent and the expected area ID. An
inherited area relationship through a project is insufficient. Container status
and recurrence information unavailable for areas remain unknown.

Content remains available when placement reads fail. A wrong parent, unavailable
membership or disagreement never yields `verified`. Queries target the returned
ID and requested container; no title search or whole-library enumeration is used.
These observations are sequential and non-atomic, not a lasting guarantee.

Receipts preserve `outcome`, `id`, `task`, `retry_safe=false`, destination and
verified properties. New creation receipts/errors distinguish
`creation_acknowledged`, `content_verified` and `destination_verified` (null means
not established). `verification_stage` and fixed `verification_code` identify the
failing boundary without raw task content. Existing-task receipt compatibility
and all recurrence guards remain unchanged.

- `not_attempted`: rejected before dispatch, including unsupported combinations
  or receiver startup failure.
- `unknown`: dispatch attempted but creation unconfirmed, including timeout,
  error/cancel or lost callback. The task may already exist.
- `accepted_unverified`: success acknowledged but ID, read-back, content or
  placement incomplete/mismatched. A valid recovery ID is retained privately.
- `verified`: all content and placement postconditions passed.

The CLI's `--summary` removes recovery IDs. Preserve the full receipt privately
when recovery is needed. If an ID exists, bounded read-only inspection can target
that same task even after a failed verifier. A crash before ID capture/receipt
output can lose the recovery ID; the production MCP has no durable journal.
A callback can arrive after the receiver closes. Never automatically retry,
search by title as a replacement identity, move, delete or roll back. A
service-local lock and one-dispatch state do not provide cross-process exactly-once
execution, Cloud atomicity or protection against independent repeated requests.

## Actual evidence

The [Tranche 12 report](tranche-12-report.md) records the failed original live
project acceptance. Content passed but placement was Inbox with no project parent;
the result remains accepted-unverified. The [Tranche 12.1 investigation](tranche-12-1-report.md)
records a narrow locator candidate and offline descriptor tests that reject every
outgoing event. The separately approved retest also returned accepted-unverified.
Its [read-only recovery](tranche-12-1-recovery.md) confirms matching content and
wrong placement; no serializer repair or changed success criterion is justified.
The verifier continues to reject that same task with sanitized stage detail.
Both one-creation approvals are consumed. Any new creation needs separate
exact-request approval.

## Tranche 12.2 — native control preparation record

**Later outcome:** the subsequently approved native control dispatched once and
returned an acknowledged stable ID. Independent reads found correct title/open
status but no project parent, zero project matches and one Inbox match. Its
placement acceptance failed. The preparation text below is historical; the latest
positive reader control and URL feasibility work is recorded under Tranche 12.3.

The preparation baseline was a clean checkout with **177 passing tests**. The
production creation candidate and read-only verifier are preserved. No existing
task was read again or mutated, and original request/receipt hashes were retained.
Current capability claims are:

| Capability | Actual evidence |
| --- | --- |
| Create a task in a project | Implemented; both live placement acceptances failed |
| Create a task directly in an area | Implemented; live placement untested |
| Inbox creation | Preserve its separately established historical status; no new Inbox acceptance claimed here |

The separate [native control source](../scripts/native_project_control.applescript)
follows the vendor's documented nested `tell project` form, with an explicitly
typed `project id` reference. Input is JSON stdin (`project_id`, synthetic title,
execution mode), never interpolated code. It checks unique application-project
membership, exact ID, project kind and open status. The core operation is one
ordinary `make new to do` with **only name** in the property record. Notes, tags,
deadline, scheduling and recurrence properties are omitted. There is no generic
creationContainer, destination-result wrapper, parent correction or move.

Execution requires explicit execute mode and process-local write opt-in. The
script is a diagnostic control, not a second production backend or a replacement
for the full creation contract. Flags do not prove human approval. Only preview
has run; the proposed live command remains unexecuted.

### Non-dispatched event comparison

The test-only recorder now has an optional full-descriptor mode. It installs a
component-local OSA send callback before script execution, aborts if installation
fails, and rejects **every** runtime event with `errAEEventNotHandled`. It never
calls a forwarding send routine. Native and bridge command-fragment captures each
show one rejected `core/crel` and OSA execution status -1753. No creation event was
delivered to Things. Compilation consults the installed dictionary; interception
is not installed into the user's persistent runtime or unrelated processes.

The comparison uses synthetic IDs and titles. Full descriptor formatting includes
all supplied parameters and subject/consideration context; target address and
send callback options are also recorded. The 15-second source timeout is retained
in fixtures. Observations on Things **3.24.1**, macOS **26.5.2**:

| Element | Current bridge form | Minimal nested-project form |
| --- | --- | --- |
| Resolved target | `com.culturedcode.ThingsMac` | Same |
| Event class / ID | `core` / `crel` | Same |
| Requested object | `tstk` (to-do) | Same |
| Insertion parameter | Beginning of all `tstk` elements, enclosed by a `tspt` project selected by stable ID | No insertion parameter supplied |
| Subject attribute | Explicit null | Typed `tspt` project, `form=ID`, exact synthetic ID, null root container |
| Initial properties | `pnam`, empty `note`, empty `tnam` | `pnam` only |
| Deadline property | Omitted in this comparison | Omitted |
| Consideration context | `csig=65536`; `cons` absent | Same |
| Send options | mode 4179, priority 0, timeout 900 ticks | Same |
| Other captured attributes | `timo=0`, `inte=112` | Same |

A separate, title-only bridge *fixture* retains the bridge insertion/subject
structure while removing optional properties. It is not a proposed live variant
or a production change. Simple aliases, text coercion of an ID, and a plain
handler/list reference return produced equivalent relevant descriptors within
each form. These comparisons identify no specific bridge defect.

The attempted Cocoa-dictionary-wrapper fixture was blocked earlier at a local
`ascr/psbr` dictionary call to the recorder host. It never reached creation. That
full wrapper path remains unmeasured; it must not be reported as equivalent or
faulty. The recorder was not loosened to forward local events to obtain a result.

Different descriptors do not prove the nested form works. Equivalent fixture
descriptors do not prove Things honors either form. The original failed invocation
was not instrumented or replayed. These are command-fragment observations, not
live placement verification or an application-behavior oracle.

### Exact private proposal and later command

The proposed synthetic title has the prefix
`THINGS3-EVERYWHERE-NATIVE-PROJECT-CONTROL-` and a new 12-hex-digit suffix. The
exact title and known project ID are stored in ignored
`.local/tranche12-2-native-control/execute.json`; its ID is copied from the original
approved request and checked against the native preview result. The same project
resolved uniquely, with correct kind/ID and open status. A bounded exact-title
count returned zero in active tasks, Logbook and Trash. This does not lock against
future concurrent changes. No prior task's content/placement investigation was
repeated.

Complete source is linked above. The exact proposed shell command is saved
privately in `run-after-approval.sh` in the same directory. Its structure, to be
run from the repository root **only after separate approval**, is:

```sh
(
    set -eu
    set -C
    THINGS_ALLOW_WRITES=true /usr/bin/osascript scripts/native_project_control.applescript \
        < .local/tranche12-2-native-control/execute.json \
        > .local/tranche12-2-native-control/receipt.json \
        2> .local/tranche12-2-native-control/stderr.txt
)
```

The output files do not yet exist. Noclobber avoids overwriting them on repeated
invocation; file existence alone does not prove whether an event was dispatched.
The maximum is one creation attempt. Write opt-in applies to this one invocation;
registered MCP configuration remains unchanged. No live-control approval has been
received. Source/request hashes are saved privately for rechecking after approval.

The receipt preserves a returned ID privately. Acknowledgment is explicitly
unverified. After a separately approved execution, use that exact ID for bounded,
read-only kind/title/status/direct-parent checks and exact-ID membership counts
in the intended project and Inbox. Placement requires matching direct project ID,
one project match and zero Inbox matches. Read omitted notes/tags/deadline only
to report observed defaults or unavailability; do not assume empty/absent values
or elevate this title-only probe to full bridge acceptance. Read-only recovery is
allowed after acknowledgment even if the usual bridge verifier fails.

On timeout or an unavailable ID, preserve evidence and report uncertainty. Do not
retry, substitute title matching for identity, or move/edit/complete/delete either
existing task or a later control task.

### Decisions fixed before execution

- If direct placement succeeds, it establishes that this runtime supports the
  reference path. Compare it with the bridge, without immediately attributing the
  difference to a specific cause. Optional-property integration remains a separate
  evidence question; retain content and placement checks in any justified repair.
- If the minimal control also lands in Inbox, stop automatic live variants. Keep
  the minimal source, runtime versions and sanitized observations as a potential
  vendor reproduction. This is not definitive attribution to a Things bug. Do not
  contact the vendor or introduce another fallback without approval.
- If the result is inconclusive, identify the missing ID/property/event evidence.
  Do not declare direct creation unsupported or the bridge repaired.

### Preparation verification

The final suite passes **184 tests**, including seven new native-control tests;
focused subsets are not added again. Compilation, synthetic MCP/workspace checks,
Python compilation, documentation checks, shell syntax and diff checks pass.
The control's live read-only preview reports no dispatch and an eligible project.
No live control or other mutation was executed.

During recorder preparation, an SDK constant name needed correction. An initial
fixture expected an absent bridge subject; the full capture instead showed
explicit null, and the expectation was corrected. The blocked Cocoa experiment
is retained as an explicit limitation rather than treated as a successful
comparison. All final tests ran and passed on this Mac; no skip is hidden as a pass.

## Tranche 12.3 — placement positive control and URL feasibility

Baseline: branch `main`, HEAD `a4c5125c25194f5ed002aca4d7911158ee6e0d24`, clean
working tree, **184 tests passed** before modifications. All three original
creation receipts and prior requests were present and preserved. The approved
native control was executed once after the Tranche 12.2 preparation above;
its recovered state also failed project placement. All three historical attempts
remain acknowledged-but-unverified. No task was created or modified in Tranche
12.3. Existing AppleScript creation, reads, verifier diagnostics and manual handoff
are unchanged; the URL experiment is not wired into MCP or the production service.

### Placement reader positive control

The actual registered workspace tools returned two projects in one bounded page.
The original project ID was found with supported project kind and open status.
One project-task page (`page_size=2`, open status, notes excluded) returned two
ordinary tasks, with more results available. One returned task ID was selected;
this was not a complete project enumeration.

The current production `get_created_task` reader accepted that existing task's
project placement. Separately written typed-ID AppleScript queries, bypassing
`scopedContainer`, `handoffTasks` and `nullableID`, observed:

| Observation | Result |
| --- | --- |
| Exact task and project IDs | Match |
| Ordinary task and supported project kinds | Match |
| Direct project property | Matches intended project ID |
| Exact-ID project collection membership | One |
| Exact-ID Inbox membership | Zero |

The positive control passes. No placement-reader defect was demonstrated. These
are distinct public query forms and helper implementations, **not independent
backends**: all ultimately use Things' public AppleScript model. No manual Things
UI comparison was performed. The first monolithic diagnostic probe failed to
complete; the subsequent isolated property/count queries above succeeded and
agreed with the bridge. Its failure is not evidence of a reader disagreement.
Private task IDs, titles and notes are excluded from this report and fixtures.

### Official URL interface and installed handling

Sources: [Things URL scheme](https://culturedcode.com/things/support/articles/2803573/)
and the linked [x-callback specification](https://x-callback-url.com/specification/).
The documented `things:///add` accepts a single title, notes, tags, deadline and
`list-id` for a project or area. It defaults to Inbox when destination/scheduling
are omitted. The experiment always requires an explicit typed project/area ID
and emits `list-id`; it never chooses a name or falls back locally. Invalid-ID
behavior inside Things is not established by documentation, so exact-ID placement
verification remains necessary.

Parameter values are percent-encoded UTF-8. The builder uses `%20` for spaces,
encodes reserved characters and multiline text, and also encodes callback URLs
as parameter values. Existing title/tag/date validation is reused; the URL-specific
notes maximum is 10000 characters, rejected rather than truncated. Unsupported
parameters, multi-title creation, clipboard input, scheduling, reminders, headings,
updates and completion are rejected. The experiment does not request a token:
`add` has no authorization-token requirement; existing-data updates require one.
No token or Cloud credentials were read or requested. Unknown tag names may be
ignored by Things, so execution preflight revalidates tags through existing reads.

All commands support `x-success`, `x-error` and `x-cancel`. The documented success
parameter for add is **`x-things-id`**, a comma-separated set of created IDs. This
single-task experiment requires exactly one valid ID; it does not select the first
of several. Error message text is not logged or retained by the callback parser.
Error/cancel, missing/malformed IDs and timeouts do not authorize replay.

Installed Things 3.24.1 declares the `things` scheme in its public bundle metadata;
LaunchServices resolves it to `com.culturedcode.ThingsMac`. Registration alone does
not prove a URL command executes. A separate live **read-only `version` command**
with correlated loopback callbacks returned success, scheme version `2`, client
build `32401504`, in approximately 0.39 seconds. The synchronous receiver closed
after the callback. No add URL was opened and no setting was changed. This proves
one version-callback round trip, not add ID capture or reliable future delivery.
First-use enablement prompts remain possible on other installations.

### Separate experimental components

- [url_creation.py](../src/things3_everywhere/url_creation.py): pure structured add
  builder, callback parser, one-dispatch state and lazy bounded HTTP receiver.
- [url_add_probe.py](../scripts/url_add_probe.py): standalone diagnostic runner;
  default preview performs no app access, network bind or URL opening.
- [open_add_url.applescript](../scripts/open_add_url.applescript): fixed public URL
  opener for a separately approved experiment; URL data arrives on stdin, not
  executable source or argv. Its process gate requires write opt-in.
- [test_url_creation.py](../tests/test_url_creation.py): synthetic tests with no
  Things or network requirement. Unexpected socket creation fails the tests.

The proposed interface is `prepare_add(fields, destination, callbacks)` followed,
only after approval and existing policy checks, by `AddAttempt.dispatch_once(send)`.
Production creation remains AppleScript. The standalone probe revalidates the
container and tags through the existing read-only adapter before binding or
sending; no change to editable task fields or existing-task guards was made.

The callback receiver binds only `127.0.0.1` at an approved fixed high port, has no
background thread, and is serviced synchronously for 60 seconds (API maximum 120).
Accepted sockets have a 0.5-second read timeout. Host, loopback peer and a fresh
256-bit correlation path are checked. Unrelated callbacks are ignored; duplicates
and callbacks after consumption/expiry are rejected. No callback URL, ID, error
message, note or credential is written to HTTP logs. The result is never marked
verified from callback delivery alone.

An exclusive private callback receipt is opened before dispatch and flushed/fsynced
once the terminal callback/result is available, before task verification. An
available stable ID survives read-back or later errors in private results. A
process crash before capture/persistence can still lose it; there is no task
database or cross-process exactly-once claim. The listener closes on completion,
error or deadline; it does not persist or silently recreate an expired walk.

The documented callback is a URL to open. HTTP callbacks may involve the system
browser, its history, local permissions or a first-use prompt. Our logs are
suppressed; no claim is made about browser/history behavior outside this process.
The correlation is a capability, not cryptographic authentication of Things.
Exact-ID content and placement read-back remains required. Callback loss means
unknown outcome, not proof no task was created. No automatic retry, compensation,
move, deletion, cleanup or title-search identity substitution is present.

### One exact proposed live URL test — not executed

A new synthetic title with prefix `THINGS3-EVERYWHERE-URL-PROJECT-CONTROL-` is
stored with the original project ID in ignored
`.local/tranche12-3/url-control-request.json`. Only title is supplied; notes, tags,
deadline and scheduling are omitted. This is a placement/callback feasibility
control, not complete optional-property acceptance. The exact encoded URL and all
parameters are saved privately in `url-control-full-url.txt` and
`url-control-parameters.json`; the nonce and project ID are not published here.

Callbacks use the approved port 51743 and distinct success/error/cancel paths
containing the same unpredictable per-request token. The exact proposed command
is in `run-url-control-after-approval.sh`. It enables writes only for one probe
invocation, uses exclusive output files, binds a temporary loopback receiver,
and opens one add URL through the fixed stdin-based opener. It has **not run**.
If the fixed port or output paths are unavailable, stop before dispatch; do not
silently generate a different URL, nonce or port under an existing approval.

After a valid success ID, the probe uses the existing read-only verifier for exact
identity, supported kind, requested contents/defaults and direct placement. The
live acceptance must additionally count that ID once in the intended project
and zero times in Inbox. Read-only recovery is allowed after any acknowledged
creation. Missing ID or uncertainty is retained privately, without a title search
or retry. No previous creation approval carries forward.

Readiness: the builder, callback state and listener are offline-tested, and the
system's version-callback route has one live read-only success. The prototype is
ready for a **separately approved experimental single creation**, subject to fresh
identity/eligibility, URL-handler, fixed-port and output-file preflight. Add callback
ID semantics, project placement and default tag/property behavior remain live
untested. Area URL creation is also untested. This is not production-backend
acceptance and does not replace or bypass any existing verifier.

### Verification status

The final suite passes **213 tests**, including **29 new network-free URL tests**.
Focused runs are not added again. Tests cover ID targeting, percent encoding,
Unicode/multiline data, URL-specific limits, unsupported fields, missing/malformed
and duplicate IDs, wrong correlations, error/cancel, timeout/closed sessions,
single dispatch, read-only gates, fake loopback binding/closure, receipt retention
before read-back, and uncertainty without retries. Existing workspace, handoff,
recurrence and diagnostics coverage still passes.

Python compilation, synthetic MCP/workspace integration, AppleScript compilation,
shell syntax, documentation and diff checks pass. The placement positive control
and version-callback read are separate live observations. No real creation URL
was opened, no item was mutated, no persistent listener was started, and no global
MCP configuration or pinned dependencies changed. No commit, push, reset or clean
was performed. The only current approval boundary is a new exact URL-control
request and its one-shot receiver; that approval has not been granted.

## Later Tranche 12.3 URL-control outcome

The separately approved experimental URL control subsequently dispatched exactly
one title-only add request and received a success callback with one stable ID.
Its private receipt and independent read-only result record matching identity,
title and open status, the intended direct project parent, one project match and
zero Inbox matches. The receiver closed and released its fixed port. This passed
that one native URL experiment on the installed Things version. It did not test
optional supplied properties, areas, dynamic ports, concurrency or interruption.
The three earlier AppleScript placement failures remain failed. No prior approval
is reusable.

## Tranche 12.4 — production integration and read-only evidence

The initial baseline was `main` at `a4c5125c25194f5ed002aca4d7911158ee6e0d24`
with **213 passing tests** and unpublished URL prototype/documentation work.
That work was retained. During implementation HEAD advanced through `81900c5`
to `4dabed2`; these commits contain the prototype and part of the integration.
No commit, stage, push, reset, clean, pull, lockfile/environment update or MCP
registration change was issued by this work. The pinned Python 3.11.16 environment
and frozen lockfile are retained.

The public input schema remains compatible and still exposes thirteen tools;
the capability schema deliberately changes to **`tranche12.4`**. The adapter now
routes project creation internally through `ProjectURLTransport`. AppleScript's
write transport and script reject project/area execution, retaining the existing
Inbox operation. The pure URL builder remains useful for unaccepted optional
fields, but the service, adapter and URL dispatch/session boundaries all block
those executions. Preview never starts a receiver. An interrupted acknowledged
read-back retains its recovery ID; content and placement results are separate.

Implementation and regression files changed during integration (some incorporated
into the advancing HEAD above):

- `src/things3_everywhere/adapter.py`, `model.py`, `service.py`, `errors.py`: routing,
  read-back/membership verification, separate receipt facts and recovery IDs.
- `src/things3_everywhere/url_creation.py`, `open_add_url.applescript`: dynamic
  bounded callback lifecycle, canonical URL validation and guarded single opener.
- `src/things3_everywhere/validation.py`, `transport.py`, `things.applescript`:
  accepted field/destination policy, Inbox-only AppleScript writes and exact-ID
  placement counts without discarding available content.
- `src/things3_everywhere/diagnostics.py`, `tools.py`, `cli.py`, `server.py`: schema,
  routing/acceptance evidence and diagnostic descriptions.
- `scripts/url_add_probe.py`, `scripts/check_workspace.py`: retained experimental
  route with execution acceptance gate; current capability expectation.
- `tests/test_project_creation.py`, `test_creation.py`, `test_adapter.py`,
  `test_service.py`, `test_protocol.py`, `test_diagnostics.py`: production routing,
  callback delivery/lifecycle, membership and policy regressions. All earlier URL,
  workspace, handoff and recurrence tests remain.
- `README.txt`, this document, `docs/verification.md`, `docs/mac-setup.md` and
  `docs/operations.md`: current contracts, historical evidence and recovery limits.

### Offline verification

The full suite passes **237 tests** (focused subsets are not counted again).
The 23 new production-integration tests use fake dispatch, fake HTTP delivery
and a failing real-socket guard; no Things creation URL is opened. The additional
stdio test checks unsupported project fields through the actual MCP transport.
Tests cover Inbox compatibility, title-only routing, area/optional-field rejection,
read-only gates, URL encoding, multiple/missing IDs, error/cancel/timeout, wrong
correlation, duplicate delivery, dynamic binding/teardown, binding failure,
interruption before/after acknowledgment, separate content/placement failures,
recovery ID retention, and one dispatch without fallback or compensation.

Synthetic MCP and workspace integrations pass all thirteen tool contracts with
writes disabled. Python compilation, five AppleScript resource compilations,
shell syntax, documentation and Git diff checks pass. Mocks/compilation establish
construction and policy behavior, not new live placement acceptance.

### Live read-only observations

Fresh-process health detects Things and the required dictionary terms, reporting
schema `tranche12.4` and writes disabled. Production previews pass for omitted
Inbox and title-only project routing; notes, empty tags and deadline project
previews retain the requested fields and report the unverified-field blocker.
No URL transport is instantiated, no callback listener is bound and no creation
URL is dispatched. Explicit execute under the read-only policy returns READ_ONLY.
The actual console entry point imports this checkout and selects the packaged
URL opener. A separate CLI preview of the proposed integrated request matches its
normalized input and reports only READ_ONLY.

Bounded discovery returned two projects with more available. A project query
returned two summaries with notes excluded and more results available; this was
not a complete project inventory. A Today read returned one task. Area discovery
returned zero, so live area preview was not exercised; synthetic area coverage
passes without manufacturing data.

Read-only recovery against the SAME successful experimental URL task passes the
new verifier: exact-ID content/defaults verified, intended direct project parent,
one exact-ID project match and zero Inbox matches. This is a read-only recovery
result, not a new integrated creation acceptance.

All original receipt hashes remain unchanged. Four known disposable tasks were
read by exact ID. The successful URL task's exposed state is unchanged. The three
earlier AppleScript tasks now have completed status, versus open at the initial
fingerprint baseline; their other exposed fields match. No mutation command was
dispatched by this work. The status change is an observed concurrent state change;
its actor is not established. No task was cleaned up or corrected by this work.

At this historical checkpoint the registered connection reported `tranche11.0`,
writes disabled, the same identity across two calls, and disk drift; a reconnect
was then required. Current v0.1.0 evidence is in the [release-gate record](v0.1.0-release-gate.md).
Its source evidence explicitly means startup disk evidence, not proof of loaded
code equivalence. No registration edit or automatic reconnect was performed.

### Next approval boundary

A new exact title-only integrated project request and its production CLI preview
are stored privately under ignored `.local/tranche12-4/`. The target ID is copied
from the original approved destination, not resolved by name. The later route,
only after separate exact-request approval, is the existing CLI
`call things_create_task` with one invocation's `THINGS_ALLOW_WRITES=true` and
explicit execute. It uses the same production tool dispatcher/service as MCP;
it is distinct from the registered write-disabled connection. Fresh destination,
title-conflict and implementation checks must precede that one dispatch.

No new Things mutation occurred in this tranche. No receiver ran persistently.
The dynamic-port integrated creation path remains live untested. Project optional
fields, area placement, concurrent/interrupted live operations and callback loss
remain acceptance gaps. A native URL success is evidence for its precise request,
not general authorization or a guarantee for every request.


## Tranche 12.4 — integrated creation kind reconciliation

After implementation, the user separately approved exactly one title-only
creation through the integrated CLI. That invocation used the URL backend,
received a success callback with one stable ID and returned a `verified` CLI
receipt. The first independent read confirmed matching content and correct
placement, but its literal `class is to do` comparison returned false. The
experiment was therefore reported `accepted_unverified`. Both that independent
result/summary and the original CLI receipt remain unchanged. The earlier three
AppleScript placement failures also remain failed.

A subsequent **read-only** reconciliation used that SAME returned ID, never a
title search. The installed public dictionary defines `to do` as `tstk`,
`selected to do` as `tslt` inheriting `to do`, and `project` as `tspt` also inheriting
`to do`. Direct typed-ID lookup, application to-do membership and the intended
project's to-do collection all returned **selected to do (`tslt`)**. The literal
`tstk` comparison remained false. Exact task IDs agreed, the application to-do
collection contained one match, the same ID had zero project objects and
`exists project id` was false. The requested project contained one exact-ID match,
Inbox zero, and the task's direct project property matched.

The independent checker was too strict. The production guard was correct:
`handoffTasks` explicitly excludes project IDs, checks typed collection membership
and exact identity, then `requireHandoffKind` accepts only raw `tstk` or `tslt`
class identifiers. The normalized adapter value `kind="to do"` follows those
checks; accepting arbitrary raw strings in the Python parser is unnecessary.
Recognizing `tslt` alone would be insufficient because generic to-do references
can also wrap projects. No production guard, creation command, callback mechanism,
write gate, recurrence rule or backend was changed during this reconciliation.

The corrected independent checker is
[check_created_project_task.applescript](../scripts/check_created_project_task.applescript).
It is a read-only diagnostic for the title-only project contract, not an MCP tool
or a creation transport. Its input is JSON stdin containing only task ID, project
ID and expected title. It uses its own exact-ID queries, bypassing the production
lookup/membership helpers. It requires recognized raw classes for direct,
application and matching project references; exact ID agreement; unique typed
application membership; explicit exclusion of any project with the task's ID;
a unique typed destination project; matching direct parent; one project member;
and zero Inbox members. It compares expected title/open status and independently
observes empty notes, zero tags and absent deadline. Class names are diagnostic
output, not a name-based acceptance heuristic. Queries use the same supported
Things AppleScript backend, not an independent database or UI observation.

The corrected checker and the production read-only verifier both passed against
the SAME task. The production verification was run with fail-on-write adapter
methods; all mutation call counts were zero, and no URL transport was instantiated.
Original evidence hashes and every production source hash match the pre-diagnosis
snapshot. New private results were written separately. **Current task identity,
content, and placement independently verified after reconciliation.**

The baseline suite passed **237 tests**. The final suite passes **246 tests**,
including nine new regressions in
[test_creation_identity.py](../tests/test_creation_identity.py); focused subsets
are not counted again. These tests execute the independent checker's actual pure
AppleScript guards with synthetic class identifiers, without Things events. They
cover ordinary `tstk`, ordinary `tslt`, projects wrapped as either to-do class,
unsupported classes and class-name strings, mismatched/case-different IDs,
missing/duplicate typed task membership, incorrect project counts, wrong direct
parent and Inbox membership. A separate probe reproduces the original strict
comparison rejecting `tslt`. The preexisting production selected-to-do tests
already passed; they did not cover the original ad hoc private checker.

Python compilation, six AppleScript resource compilations, synthetic MCP and
workspace checks, documentation, shell syntax and diff checks pass. Changed files
for this reconciliation are the new checker/test and updates to this document,
`README.txt` and `docs/verification.md`. No private IDs, task contents or receipts
are added to tracked reports. Production diagnostics retain their conservative
pre-live acceptance marker because this correction changes only the independent
checker and evidence documentation.

Tranche 12.4's one approved integrated title-only project creation can now be
accepted after reconciliation on this installed runtime. This later read-only
result does not rewrite the original provisional assessment, establish atomicity,
prove future writes, or accept areas, optional supplied fields, interrupted or
concurrent execution. No new Things mutation, retry, reveal, compensation or
cleanup occurred. Diagnostic processes used `THINGS_ALLOW_WRITES=false`; no commit,
push or persistent MCP configuration change was made.


## Tranche 12.5 — complete project fields, live acceptance pending

Baseline: `main`, HEAD `4dabed2b715b6e135f9b31170b32237466454d71`, origin
`gongahkia/things3-everywhere`, **246 passing tests**. The existing dirty working
tree and reconciliation checker/tests were preserved, together with original
receipts and provisional results. The pinned Python environment, manifest and
frozen lockfile were retained; no pull, stage, commit, push, reset or clean was
performed. Historical creation experiments were not repeated.

The same public tool and destination routing remain. The existing URL builder
already encoded optional fields, and the service already compared their exact
read-back values. This tranche removes the project title-only execution gate and
centralizes backend-specific creation validation. Project URL notes are capped at
10,000 Unicode code points; Inbox keeps 20,000. Invalid dates, unknown fields and
unrepresentable/ambiguous tag names fail before dispatch. Oversized project notes
return the selected 10,000 limit even if they also exceed Inbox's limit. Previews
report `backend_limits`, preserve explicit empties versus omission, and create
neither a listener nor a URL request. Direct-area execution remains blocked.

Tag resolution now checks both unique supported lookup and the exact returned
name's UTF-8 bytes. Each requested name is revalidated before dispatch. No tag is
created, trimmed, substituted or silently discarded. The installed read dictionary
has no documented separate direct/inherited assignment property used by this
adapter. The complete observed native tag-name set must match; extra inherited
names remain a verification failure rather than an inferred exception.

The callback implementation, single-dispatch state, write gates and project/Inbox
placement checks are unchanged. Raw `tstk` and `tslt` guards, exact IDs, typed
membership and project exclusion remain intact. Content and placement stay
separate. The independent read-only checker accepts optional expected notes,
tags and date-only deadline, retaining its legacy three-key title-only input.
Text comparisons use UTF-8 bytes without normalization, tag comparisons use exact
unordered sets, and date comparison uses observed local calendar components.
It retains missing-field failures and the original class reconciliation safeguards.
Its optional expectations should come from the validated normalized request.

### Verification actually performed

The full suite passes **258 tests**, including twelve additional targeted tests;
focused runs are included in that total. Tests execute the production URL route
with fake dispatch/callbacks and separately supplied read-back fixtures. They
exercise notes/tags/deadline individually and together, explicit empties, omission,
9,999/10,000/10,001-character Unicode notes and larger requests, percent encoding,
missing/ambiguous/disappearing tags, exact returned-name checks, invalid dates,
altered fields, inherited-tag mismatches and wrong project placement. Existing
callback loss, timeout, interruption, read-only, one-dispatch/no-compensation,
Inbox, area rejection, class, handoff, recurrence and workspace tests still pass.
The independent expectation parser and content helpers are tested without Things
lookups. No execution test opens a real Things creation URL.

Synthetic MCP and workspace integrations, Python compilation, all six AppleScript
resource compilations, documentation, shell syntax and diff checks pass. The
capability schema is deliberately **`tranche12.5`**, keeping thirteen tools and
recording title-only live acceptance separately from optional-field live gaps.

Bounded live reads/previews used write-disabled processes. The registered
workspace connection returned five tags in one complete bounded page. One eligible
exact name passed production lookup; no tag was created. The requested original
project ID resolved uniquely, with supported kind, expected name and open status.
A new proposed synthetic title had zero exact matches in active tasks, Logbook
and Trash. Discovery returned two projects with more available; one project-task
page returned two summaries, notes excluded, with more available. A Today read
returned one task. These bounded pages are not full task/project inventories.

Six project preview variants passed through the current production adapter:
title-only, notes, deadline, tags, explicit empty notes/tags and combined fields.
Inbox preview accepted 20,000 notes characters. Oversized project notes and
read-only execution were rejected. Fail-on-write and fail-on-socket boundaries
recorded zero mutation calls/binds, and the URL transport remained uninstantiated.
The actual CLI combined preview matched the service result exactly. All selected
fields remain synthetic; the one existing tag and destination are candidates for
approval, not inferred mutation consent.

Original receipt hashes remain unchanged. At this historical Tranche 12.5
checkpoint the registered MCP reported `tranche11.0`, writes disabled and disk
drift; a reconnect was then required. Its hashes remain startup disk evidence, not proof of loaded-code
equivalence. Global registration and persistent write configuration were not
changed. No real Things item was created, edited, moved, completed or cleaned up.

Files changed in Tranche 12.5:

- Core validation/routing: `validation.py`, `tools.py`, `service.py`, `adapter.py`,
  `transport.py` and `url_creation.py` under `src/things3_everywhere/`.
- Native validation and capability reporting: `src/things3_everywhere/things.applescript`
  and `src/things3_everywhere/diagnostics.py`.
- Existing diagnostic scripts: `scripts/check_created_project_task.applescript`
  and `scripts/check_workspace.py`.
- Regressions: `tests/test_project_creation.py`, `test_creation_identity.py`,
  `test_protocol.py` and `test_diagnostics.py`.
- Existing documentation: `README.txt`, this file, `docs/mac-setup.md`,
  `docs/operations.md` and `docs/verification.md`.

### Exact next approval boundary

The exact combined request, full production preview and proposed execute input
are stored in ignored `.local/tranche12-5/`. The request uses the original verified
project ID, a new synthetic title, two short Unicode notes lines, one existing
verified tag and a future date-only deadline. Only open status is defaulted; notes,
tags and deadline are explicitly supplied. No scheduling, reminder or recurrence
parameter is emitted. The tag/project discovery itself supplies no approval.

After separate approval and fresh final checks, the proposed route is ONE existing
CLI `call things_create_task` invocation with process-local `THINGS_ALLOW_WRITES=true`
and explicit execute, using the integrated URL backend. This remains distinct
from execution through the registered write-disabled connection. Preserve its
receipt and use only its returned stable ID. Compare built-in verification with
`check_created_project_task.applescript`, supplying the same expected title, notes,
tag names and deadline. Require exact supported kind/ID/content, the direct
project ID, one project match and zero Inbox matches. Error, cancellation, timeout,
missing ID or mismatch retain uncertainty and never authorize another creation,
a title-based identity substitute, move or cleanup.

Project optional fields are implemented and offline/read-only tested, **not yet
live accepted**. The proposed combined test cannot establish every limit or
platform variation. Area creation, existing-task automatic editing/completion,
recurrence inspection, concurrent/interrupted live operations and exactly-once
behavior remain outside this acceptance. The previous title-only success and
class reconciliation remain valid, distinct historical evidence.


## Later Tranche 12.5 combined-field acceptance

The user separately approved exactly one combined-field project request after
implementation. The prepared process-local CLI route dispatched once through the
integrated URL backend. A success callback returned one valid stable task ID;
the production verifier returned `verified`. Independent supported reads against
that same ID confirmed `selected to do` (`tslt`), typed task membership, explicit
project exclusion, exact title/open status, exact two-line Unicode notes including
quotes/ampersand/percent, the one requested observed tag, exact date-only deadline,
the intended direct project parent, one project match and zero Inbox matches.
The receiver closed, the runner exited normally, and no retry, fallback or
corrective mutation occurred. That combined-request acceptance passed; it is
separate from the historical title-only reconciliation and earlier AppleScript
failures. Its original receipts remain unchanged and private. It does not prove
every length boundary, tag inheritance model, concurrent operation or future write.

## Tranche 12.6 — direct areas and connection validation

Baseline: `main` at `4dabed2b715b6e135f9b31170b32237466454d71`, origin
`gongahkia/things3-everywhere`, **258 passing tests**, with prior unpublished work
preserved. The accepted Tranche 12.5 CLI and independent receipts were inspected
and hashed without changing them. The environment, manifest and frozen lockfile
remain pinned. No pull, reset, clean, stage, commit or push was performed.

### Area discovery evidence

Registered workspace discovery returned zero areas in one bounded page with no
continuation or error. A separately written native AppleScript query of the
application's `areas` collection also succeeded and counted zero; project reads
were available. The current production bridge agreed. The installed dictionary
defines `area` as `tsaa` and exposes its to-do/tag collections. The supported
interface therefore exposes no areas in this installation; the empty result is
not a failed connection, scan-cap error or filtered-out recognized area. No area
was created or populated to test the feature.

The first private diagnostic probe had a compilation error from using a reserved
AppleScript identifier. A separate corrected probe succeeded; the failed source
was preserved. That diagnostic error is not evidence of a production discovery
bug. No production workspace-reader change was necessary.

Without an area object, typed area identity and direct-membership reads cannot
receive a live positive control. No eligible ID exists to select, so no area
creation proposal or executable request is prepared. Defer the live area test
until a naturally available area can be discovered and separately approved.

### Shared backend and direct placement

`things_create_task` remains the sole public creation tool. Inbox/omission retains
AppleScript. Projects retain all four URL fields and their accepted combined
request. Areas now use the SAME URL transport, callback receiver and verifier,
with supplied title only enabled for execution. Explicit empty notes or tags,
deadline and any other optional area fields remain execution blockers. Pure URL
construction/preview supports those documented values without silently omitting
them; shared URL validation applies the 10,000 notes limit. No alternate callback
server, Inbox fallback, create-then-move or backend retry was introduced.

Before dispatch, area identity must resolve uniquely in the typed public area
collection with exact stable ID. Project IDs cannot substitute for area IDs,
even with identical names. Existing reads are reused and revalidated before
binding/dispatch. Area status and recurrence information unavailable from the
supported interface remain unknown; no open-status or nonrecurrence inference
is added. Process-local write opt-in and separate exact-request approval remain
necessary. Current diagnostics report schema `tranche12.6`, project combined-field
acceptance and area title-only implementation/live-acceptance gaps separately.

Creation read-back adds an exact-ID area collection query. Its direct match count
includes only members whose area ID matches AND whose project parent is absent.
Verification requires that count to be one, the task's direct area ID to match,
no project parent, and zero Inbox matches. Merely inheriting an area's relationship
through a project fails. Missing/unfetched counts, duplicate counts, wrong parents,
unsupported kinds and Inbox disagreements remain unverified with the recovery ID
retained. Project verification is unchanged. The independent read-only checker
supports mutually exclusive `project_id`/`area_id` selectors, retains legacy
project inputs and accepts only guarded `tstk`/`tslt` task references with explicit
project exclusion. Its independently written area checks use the same public
AppleScript backend, not an independent database or UI observation.

### Tests and source changes

The full suite passes **268 tests**, including ten additional focused regressions;
focused subsets are not added again. New coverage includes title-only area URL
routing/encoding, every optional-field presence (including empties) failing before
dispatch, area note limits and read-only gates, missing/wrong-kind/ambiguous IDs,
duplicate container names, direct versus inherited membership, incorrect area,
Inbox/count disagreement, unfetched counts, project wrappers, both supported task
classes, lost/duplicate callbacks, one dispatch per request and no fallback.
Existing project full-field, Inbox, handoff, recurrence and workspace coverage
continues to pass. Execution tests use synthetic adapters/transports. Shared URL-route tests also
replace dispatch/callback delivery and forbid actual socket creation. No test
opens a real Things creation URL.

Python compilation, all six AppleScript resource compilations, synthetic MCP and
workspace checks, documentation, shell and diff checks pass. Changed files for
this tranche are:

- `src/things3_everywhere/validation.py`, `url_creation.py`, `adapter.py`,
  `things.applescript`, `tools.py`, `diagnostics.py`.
- `scripts/check_created_project_task.applescript`, `scripts/check_workspace.py`.
- `tests/test_project_creation.py`, `test_creation.py`, `test_creation_identity.py`,
  `test_protocol.py`, `test_service.py`, `test_diagnostics.py`.
- `README.txt`, this document, `docs/mac-setup.md`, `docs/operations.md` and
  `docs/verification.md`.

### Fresh process versus registered Codex session

This session exposes no MCP reconnect/restart action. The installed CLI help
lists no `codex mcp reconnect` command. No registration change, server termination,
additional Codex chat session or persistent service was used to force a refresh.
A fresh standalone SDK client instead launched the EXACT configured registration
command/arguments and write-disabled environment. It discovered thirteen current
tools and their schemas, confirmed `tranche12.6`, matching instance identity on
two info calls, Things detection and writes disabled. A project preview containing
all four fields preserved its normalized request and reported only READ_ONLY,
with `mutated=false`. Bounded area discovery returned zero. A project page returned
two summaries with more available and notes excluded. The client/server closed
when the bounded check finished.

That result verifies fresh production STDIO behavior, NOT refreshed tool discovery
inside this still-running registered Codex session. The actual registered
connection remains `tranche11.0`, writes disabled and source drift reported. Its
disk hashes are startup evidence, never a loaded-code equivalence proof. A user-side
restart and actual registered-client checks remain required. The exact no-setting-
change steps are in [operations](operations.md#reconnect-a-stale-registered-cli-connection):
finish handoffs, `/quit`, launch `THINGS_ALLOW_WRITES=false codex --no-daemon` from
the checkout, inspect `/mcp`, then call info twice and preview through the actual
registered tools. Private copyable read-only requests are in `.local/tranche12-6/`.
Do not use a standalone result or changed source files to declare that connection
updated. Area preview remains unexercised because no area ID was returned.

No Things data was created, edited, revealed, moved, completed or deleted in this
tranche. Receipts and historical tasks were left untouched; persistent MCP
configuration/writes remain unchanged and disabled. No live area test is proposed.
After registered-client acceptance, the next practical tranche is a bounded
supported-interface feasibility assessment for existing-task editing/completion,
with the unknown-recurrence guard resolved by evidence before proposing automatic
execution. If that eligibility cannot be established, retain verified manual
handoffs rather than weakening policy. Areas and their optional fields remain
live unverified; nothing here establishes atomicity or future write correctness.


## Native area containers and direct membership — Tranche 32

An area is a top-level organizational container, not an ordinary task or project.
`things_create_area` adds title-only native area creation; it does not expand the
fields supported by task creation in an area. See [Tranche 32](tranche-32-report.md).

Direct-area task execution still uses `things:///add` with the exact typed area
ID as `list-id`. It accepts supplied title only. Notes, tags and deadline retain
`AREA_FIELDS_UNVERIFIED`, and scheduling retains `SCHEDULING_UNVERIFIED`.
Verification requires the callback-returned ordinary-task ID, exact content,
matching direct area parent, no project parent, one raw area collection match,
one direct-area match and zero Inbox membership. Missing, duplicate or malformed
raw counts now fail alongside the existing direct-parent checks. Project children
inside an area cannot satisfy direct-area placement. No create-then-move fallback
or automatic retry is introduced.

Zero areas is successful empty discovery, not broken setup. Exact unknown area
IDs fail details and destination previews; nothing is created or routed to Inbox
instead. Inbox and project workflows remain independent of area availability.
Project-to-Area creation now supports supplied title only with exact `area_id`
in source `tranche32.1`. Every supplied optional Area-project field remains
preview-only under `PROJECT_AREA_UNVERIFIED`. It uses one `add-project` URL with
`area-id`, exact typed project/Area identity and a second bounded reverse
project-membership scan; no later assignment or fallback. Live project placement
acceptance remains pending. See [Stage 3](tranche-32-stage3-report.md).
All three new-object live controls are separately approval-gated.
