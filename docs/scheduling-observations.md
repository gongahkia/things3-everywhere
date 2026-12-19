# Scheduling observations and creation contract (Tranches 24A–24B)

> Current source: `tranche37d.0`, 33 tools / 73 descriptors. Since the accepted `tranche34.0` candidate, the source added approved task creation, delete and Put Back through Things' Trash, project edits, checklist reads, and Touch ID approval; fresh registered acceptance is pending. Historical evidence below does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

`activation_date` means the observed value of Things' public AppleScript
`activation date` property. It is **not an authoritative UI Start/When date**.
`deadline` continues to mean the local calendar deadline returned by `due date`.
Neither field substitutes for the other, and neither establishes list membership.
Use an explicit Today or Upcoming `things_query_tasks` scope to observe membership.
The public lists can overlap: the live Today controls also appeared in Anytime.

## Optional projection

Introduced in `tranche24a.0` and preserved in `tranche24b.0`, seventeen tools expose
`include_activation_date` (boolean, default **false**) on:

- `things_get_task`: independent of `include_notes` (still true by default) and
  `include_parent` (still false).
- `things_get_tasks`: independent of notes and direct parents (both still false).
- `things_query_tasks`: available on supported builtin, project and direct-area
  scopes, independently of notes, lifecycle dates, filters and sorting.

```json
{"id":"TASK_ID","include_notes":false,"include_activation_date":true}
```

```json
{"ids":["TASK_ID_1","TASK_ID_2"],"include_activation_date":true}
```

```json
{"scope":{"kind":"builtin","id":"Upcoming"},"include_activation_date":true}
```

| Observation | Public representation |
| --- | --- |
| Unrequested | Neither `activation_date` nor `activation_date_state`; no activation property read. |
| Readable date | `activation_date` is `YYYY-MM-DDTHH:MM:SS±HH:MM`; state is `available`. |
| AppleScript `missing value` | `activation_date: null`, state `missing`. This does not establish an absent UI schedule. |
| Unsupported dictionary/property | Sanitized `UNSUPPORTED_INTERFACE` error; never a null-date success. |
| Property unavailable/disappeared | Sanitized `PROPERTY_UNAVAILABLE` error; no partial results. |
| Malformed/non-date value | `INVALID_RESPONSE`; no date inference or empty-string substitution. |

Batch missing IDs and wrong kinds retain their existing per-item outcomes. A
failure reading a requested activation property rejects the entire batch, as for
other systemic property failures. A successfully read null on one task can coexist
with an available date on another. Unknown recurrence never blocks this read.

## Verified property and semantic limits

Installed Things **3.24.1 (32401504)** declares `activation date` (`actd`) as a
read-only `date` on ordinary `to do` (`tstk`), inherited by selected to-do (`tslt`).
Projects also inherit task properties but remain excluded by typed task readers.
The fixed optional getter uses this public dictionary property code, so default
script compilation does not require the optional property vocabulary. Dictionary
preflight still rejects requested observations if the public property is absent.
The dictionary describes it as the activation date of a scheduled to-do. Its
`schedule` command accepts a date and names the same Cocoa activation key. The
command was inspected and compiled as dictionary context only; it was not executed.

The [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
distinguishes deadlines from start dates and documents native list reads and
scheduling into Upcoming. It does not establish complete activation-property
behavior. [Scheduling documentation](https://culturedcode.com/things/support/articles/2803579/)
describes When/Start as the intended day to begin work, Upcoming's transition to
Today, and deadlines as finish-by dates. The
[URL scheme](https://culturedcode.com/things/support/articles/2803573/)
separately exposes `when` and `deadline`; a time on `when` adds a reminder. None of
these facts makes a returned activation time a reminder or proves UI equivalence.
No reminder projection or scheduling mutation is implemented.

| Question | Evidence and limit |
| --- | --- |
| Is it exposed/readable? | Yes: installed dictionary, exact-ID reads, and bounded native collection reads. |
| Date and time? | Native date; response preserves seconds and system-local numeric UTC offset. Observed positive controls were midnight. Arbitrary times have synthetic preservation tests only. |
| Same as UI Start/When? | **Unverified.** [Inference] Dictionary scheduling terminology suggests a relationship, but it does not establish the complete UI model. |
| No explicit start? | `missing value` is observable. Without an independently known UI control, missing does not prove no Start/When assignment. |
| Today? | Two existing ordinary tasks had current-day local-midnight activation values and exact Today membership. |
| Upcoming? | Existing ordinary members included both future timestamps and missing values. Membership alone cannot supply a date. |
| Anytime? | Existing sampled tasks included missing values; the two Today controls also belonged to native Anytime and retained their activation dates. No exclusive-list classification is inferred. |
| Someday? | Empty live collection: no positive control; synthetic projection coverage only. |
| Automatic day rollover? | **Unverified.** The documented UI transition does not prove how the property changes. No clock, date or task was changed to test it. |
| Difference from due date? | Separate supported properties and projections; activation is a timestamp observation, deadline remains date-only. Positive both-date separation is synthetic; existing positive deadline scheduling controls were unavailable. |
| Completed tasks? | Existing completed Logbook items retained dated activation observations; status/completion date remained distinct. No original schedule is reconstructed. |
| Repeating templates/generated copies? | **Unverified.** Recurrence remains `unknown`; no identification by title or missing date. |
| Bounded collection query? | Yes: native property selection on bounded references works. Reading a property from a materialized AppleScript list failed; the implementation uses native references or explicit guarded items. |
| Reliable filtering? | No activation filter is exposed. A native predicate comparing this property with `missing value` failed with a date-coercion error; no general filtering claim follows from projection success. |

## Timezone and consistency

Timestamps are formatted in the Mac's system-local timezone with an explicit
numeric offset and seconds. They are validated calendar date-times and are not
converted to UTC or truncated to a local date. Offsets from DST boundaries are
preserved; no timezone name, reminder semantics or original user-selected timezone
is reconstructed. Calendar boundary/DST tests concern timestamp preservation,
not activation-date filter support. Deadlines and lifecycle dates retain their
existing local-calendar-date contracts.

There are **no** `activation_from`, `activation_before`, `start_date` filters or
activation sort modes. Existing filter-before-sort-before-pagination semantics
remain. Scope and filters are validated before bounded reads. The candidate cap
is still 500, with existing page, notes-search, byte and timeout budgets.

Builtin queries add two bounded property events when requested: an activation
column read and its consistency check. Project/direct-area queries add one guarded
activation read per admitted task. Exact-ID/batch operations read only admitted
ordinary task references, including Logbook. They do not fetch notes to establish
activation. Existing `tstk`/`tslt`, project-wrapper exclusion, direct parents and
active/Logbook guards remain.

Requested activation values, including nulls and full timestamps, participate in
the existing summary digest. Continuation binds the projection and rejects detected
activation changes, including same-day time changes without a modification-stamp
change. Cursors hold requests, digests, offsets and expiry only, never raw task
contents. Five-minute expiry, eight walks, single-use cursors and non-atomic
consistency warnings remain. There is no persistent scheduling index, observation
cache, private database or private JSON read.

## Acceptance boundary

**REGISTERED TRANCHE 24A ACCEPTED** on 2026-11-17 in the actual client:
exact `tranche24a.0`, seventeen tools, 54 descriptors, disabled writes and stable
instance identity. Bounded replacement discovery was needed because historical
receipts retain counts rather than fixture IDs. Six original-existing tasks
provided four local-offset date observations and two explicit missing values.
Default, notes and parent projections and detail/batch identities agreed.
The separately created control was excluded from this acceptance sample.

At the Tranche 24B checkpoint, source was `tranche24b.0` (seventeen tools, 55
descriptors), with preview-only creation `fields.when`, and was not yet
registered-accepted. That older Tranche 24A instance reported source drift.
Current v0.1.0 uses `tranche34.0`, 22 tools / 60 descriptors, and the owner-approved
[Classification B policy](v0.1.0-release-gate.md); scheduled execution remains blocked. See the
[Tranche 24B report](tranche-24b-report.md) for evidence and checks;
[Tranche 24A](tranche-24a-report.md) remains the preserved historical report.

## Public scheduling interfaces reviewed for Tranche 24B

The [official URL add contract](https://culturedcode.com/things/support/articles/2803573/)
documents `when` separately from `deadline`. Vendor syntax includes `today`,
`tomorrow`, `evening`, `anytime`, `someday`, dates and date-times; a time requests
a reminder. This bridge accepts only `today` and exact date-only values in previews.
Project or area `list-id`, notes and existing tags can accompany them. Unknown
tag names may be ignored by Things, so existing unique-tag preflight remains.
No `when` and no container defaults to Inbox; supplying `when` without a container
does not carry that Inbox promise. Notes retain the 10,000-character URL limit.

The [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents `make` insertion into Today, distinguishes `due date` from start, and
uses a separate scheduling command for Upcoming. The earlier control used only
that creation/insertion form; no URL `when` or native scheduling command ran.
Its observed result does not demonstrate failure of a URL scheduling parameter.

The [date-based views guide](https://culturedcode.com/things/support/articles/4001304/)
separates organizational context from date views. Today can reflect Start,
deadline or recurrence. Its presence cannot establish which caused membership.
A project or direct area remains an organizational parent while a date view is
an independently observed view of the same ID.

The Tranche 27/27B Shortcuts verifier approach has been abandoned. No manually
constructed Apple Shortcut is required or supported as a prerequisite for this
MCP. Authoritative Start/When, Evening and Reminder Date reads remain unsupported.
A future verifier must use a supported native interface within the existing
installation, with exact-ID/type and date/time evidence. Until demonstrated,
`SCHEDULING_UNVERIFIED` remains in force. AppleScript activation_date, deadline
and Today/Upcoming membership remain distinct observations and cannot substitute
for Start/When readback.

## Required verification dimensions

| Dimension | Required independent evidence |
| --- | --- |
| Creation identity | Correlated callback with one valid ID; supported ordinary kind and exact same read-back ID. Native acknowledgment or callback alone is insufficient. |
| Contents | Exact title, notes, complete observed tag set and open status, including omitted defaults. Unfetched notes remain unknown. |
| Organization | Exact requested project/direct-area parent and guarded membership; no Inbox match for those destinations. With omitted destination, independently absent project/area parents; Inbox is observed separately. Explicit Inbox plus scheduling remains unsupported. |
| Requested Start/When | Exact-ID supported Start=On Date and requested local Start Date, no Evening or reminder. For `today`, capture the local request day and reject unresolved rollover. No production reader currently supplies this evidence. |
| Deadline | Exact separate requested date, or independently observed missing default. It never satisfies Start. |

All five dimensions must pass for full verification. The pure offline comparator
reports each as verified, mismatch or unknown. Callback loss yields unknown;
acknowledgment with incomplete identity or failed comparisons yields
accepted-unverified. Every result forbids automatic retry. Recovery ID stays in
the private callback receipt, outside the comparison summary.

Positive Today/Upcoming membership and activation values are supporting
observations only. Missing activation is distinct from unrequested activation;
neither supplies Start. Extra view membership may have another cause. Missing
expected membership or a differing positive activation date is retained as an
unresolved discrepancy and blocks full verification; this conservative response
does not establish activation/Start equivalence or attribute a vendor defect.
The synthetic Start input seam can test all dimensions passing; it is not an
available live verifier and cannot remove execution blockers.

## Readiness

**B — partially ready.** Validated requests, percent-encoded URL construction,
omission-aware routing, previews and synthetic evidence comparison are implemented.
All selected scheduling values remain blocked from execution, including project
and direct-area combinations, pending a validated supported Start reader.
`RECURRENCE_UNSAFE`, all existing-task scheduling restrictions, write opt-in,
callback bounds, one dispatch, and existing creation verification remain.
No new live creation test is proposed. The next recommendation is a separately
scoped read-only verifier investigation, with explicit approval before any new
Shortcut installation or execution. No later tranche is implemented here.
