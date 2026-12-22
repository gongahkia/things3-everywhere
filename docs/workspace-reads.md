# Workspace reads

Use opt-in project counts through
`things_list_collections(kind="project", include_open_counts=true)`. Counts
require no task notes, titles or tags, and fail without partial results above
500 projects or 500 aggregate child candidates. Existing default discovery and
scoped-query contracts remain. See [project summaries](project-summaries.md)
for active membership, coverage, pagination and non-atomic consistency.

The local Codex CLI can browse Things through discovery, scoped queries and typed
collection details. See the [current contract](operations.md) and
[UI context](ui-context.md). Known-ID retrieval supports [bounded batches](batch-reads.md) independently
of workspace discovery/pagination. Historical tranche sections below retain their
original release evidence.

## Discovery and scopes

An exact `filters.project_id` on Logbook narrows the native candidate set before
the 500-entry cap. Date windows can be combined with this filter. The bridge
checks every returned task's actual project ID again before returning rows.

```json
{"kind":"project","page_size":25}
```

Pass this to `things_list_collections`. `kind` is exactly one of `builtin`,
`project`, `area`, or `tag`. Records carry a distinguishable kind, real stable ID
and name. Duplicate names remain distinct. Project records include nullable
`area_id` and status, and explicitly label `membership=application_projects`.
They represent the application `projects` collection, not logged-only projects;
a completed project awaiting logging may still appear. Logged-project discovery
is unsupported. Area records have no invented parent. Tag records include a
nullable `parent_tag_id`, the direct tag parent, without flattening descendants.
Built-in records include their real AppleScript ID and a canonical query `scope`;
query using that scope, not undocumented interpretation of the ID.

```json
{"scope":{"kind":"project","id":"DISCOVERED_ID"},"page_size":25}
```

Pass this to `things_query_tasks`. A scope contains exactly `kind` and `id`:

- `builtin`: ID is one of Inbox, Today, Anytime, Upcoming, Someday, Logbook.
- `project`: ID is a discovered stable project ID in the application collection.
- `area`: ID is a discovered stable area ID. Only direct tasks are included;
  tasks with a project reference are excluded. Discover/query projects separately.
  Project/area children must also have exact-ID application-level to-do membership;
  logged-only or trashed children are excluded before reading their fields.

For project and Area queries with multiple candidates, the reader checks the
active ID, task class and project exclusion of every candidate before requesting
bulk properties. It uses the individual reader if a candidate is ineligible.
A changed ordered ID list, count or conflicting parent fails the query. These
checks sample separate Apple Events and cannot provide an atomic snapshot.
Notes projection and candidate limits are unchanged.

To measure on a Mac with permission to read every discovered project, run
`scripts/benchmark_projects.py` with the checkout Python and
`--live-read-only --compare --profile --output <private-json-path>`.
The benchmark accepts up to 100 discovered projects. It reads each scoped
query's full match count, releases the unused cursor, and checks project IDs
and counts against a single count discovery. It records timings for eligibility
and property reads without writing project IDs. To measure a speed change, compare
the same workload and library across revisions. Offline tests measure no
native latency.

Task collections are used as supported by Things. Built-in membership is not a
computed start/deadline date. No global/history fallback is performed. Logbook
requires explicitly choosing that built-in scope; a completed status filter does
not open history. Trash and logged-only container scopes are unsupported.
Wrong item kinds, conflicting IDs and missing containers fail explicitly. A
`to do id` wrapper alone never establishes task kind. Native typed membership,
accepted task classes and explicit project exclusion guard task results.

Task summaries include kind, ID, title, status, native tag names, nullable deadline,
nullable project ID and nullable area ID. Project reference is the direct parent
when present; an area reference reported alongside it is not asserted to be a
second direct parent. A project record's area is its direct parent. Area scope
also checks parent consistency. Unknown properties cause errors rather than
fabricated nulls. Null means the backend returned missing value, not unfetched.

## Filters and projection

```json
{"scope":{"kind":"builtin","id":"Anytime"},"filters":{"title_contains":"Synthetic","status":"open","tags_all":["Example"],"deadline_from":"2032-02-01","deadline_through":"2032-02-29"}}
```

Filters are optional and combine with AND. Title matching uses a case-sensitive
Python Unicode substring, without normalization. This intentionally differs from
the existing `things_search` AppleScript contains contract, which is unchanged.
Status is exactly open, completed or canceled. `tags_all` requires every supplied
name to match exactly among the native AppleScript `tags` collection names;
empty tags_all imposes no restriction. No hierarchy/ancestor/inherited-tag
expansion is performed by the bridge. Native tag directness versus inheritance
is not independently established by the installed read-only test; this API
promises exact matching of the returned collection, not Shortcuts' separate
“All Matching Tags” behavior. Duplicate tag names cannot be selected by identity
through this filter; discovery retains their distinct IDs.

Deadline endpoints are inclusive local calendar dates (`YYYY-MM-DD`). Invalid
or reversed ranges fail before app access. A task with no deadline does not match
a deadline range. Deadline is Things' due date, not activation/start or reminder
time. No dates are inferred from list membership.

Notes are omitted and not fetched/serialized in the summary AppleScript path.
Without a notes filter, `notes_state=not_requested` means unfetched, not empty. Explicit
`include_notes=true` fetches notes only for the returned page, at most 100 tasks,
with a 20,000-character limit per task. Over-limit notes return PROPERTY_LIMIT;
no partial result is labeled successful. Notes may legitimately be empty strings.
A second summary scan checks for observable concurrent changes. Existing
get-by-ID and handoff reads retain complete notes and their previous model.

### Bounded notes-content search

```json
{"scope":{"kind":"project","id":"DISCOVERED_ID"},"filters":{"notes_contains":"PostgreSQL","status":"open"},"page_size":25,"include_notes":false}
```

`filters.notes_contains` accepts 1–500 Unicode characters, excluding blank-only
strings, NUL and invalid Unicode. Matching is a case-sensitive substring without
normalization, regex or fuzzy matching. It combines with all summary filters using
AND. The scope remains explicit: the six built-in lists, a project ID or direct
area ID. It never expands into Logbook, Trash, other projects or area descendants.
Legacy `things_search` remains title-only with its existing native semantics.

The reader scans the bounded scope, applies title/status/tags/deadline filters,
then searches **every remaining candidate's notes before pagination**. Limits are:

- 500 native scope candidates (after an explicit Tranche 18 lifecycle window), before other filters.
- 100 candidate notes after summary filtering, checked before any notes read.
- 20,000 Unicode code points per candidate note.
- 512 KiB (524,288 bytes) of aggregate candidate notes encoded as UTF-8.

Exceeding the scope bound returns `SNAPSHOT_LIMIT`; exceeding the notes candidate,
aggregate text or response budget returns `NOTES_SEARCH_LIMIT`; an oversized note
returns `PROPERTY_LIMIT`. Narrow the scope or summary filters. Records are never
truncated or skipped to obtain a successful result. Missing, duplicate, unexpected
or unreadable note records produce an error, not a negative match or partial page.
Timeout and denied-permission errors remain explicit and sanitized.

Notes search reads candidate notes internally even with `include_notes=false`.
That default returns matching summaries only: no notes, excerpts or candidate
text. `notes_state` describes the **response projection**, while `notes_search`
describes internal coverage. With `include_notes=true`, only the selected matching
page includes notes; the same transient read is reused without fetching them again.
Candidate notes are not logged, persisted or placed in cursor state.

Successful search responses retain the usual fields and add:

```json
{"notes_search":{"summary_candidates":3,"searched_count":3,"utf8_bytes":126,"complete":true,"limits":{"candidates":100,"characters":20000,"utf8_bytes":524288}}}
```

`scanned_count` counts accepted task summaries in this scope, `summary_candidates`
counts those passing summary filters, `searched_count` counts their searched
notes, `matched_count` counts all final matches, and `count` counts the returned
page. `complete=true` means the bounded candidate search finished, not global or
atomic coverage. Rejected/incomplete searches return structured errors without a
successful page or a misleading zero match count.

Start dates, reminders, headings, checklists, recurrence, logging flags and Cloud
sync are not returned or inferred. The installed activation-date term alone is
not used as a comprehensive start-date contract. Unsupported fields are stated
in page limitations and diagnostics; a required inaccessible property instead
returns PROPERTY_UNAVAILABLE. Operational failures remain structured and
sanitized; an empty result is a successful zero-count page, never an error mask.

## Deterministic sorting (Tranche 22)

`things_query_tasks` adds one optional string argument, `sort`. No other public
tool changes. The exact enum and output `ordering` values are:

| `sort` | Primary comparison | `ordering` |
| --- | --- | --- |
| `stable_id_asc` (default) | Stable ID ascending | `stable_id_ascending` (unchanged) |
| `title_asc`, `title_desc` | Title ascending/descending | Same as selected `sort` |
| `deadline_asc`, `deadline_desc` | Validated date-only deadline | Same as selected `sort` |
| `completed_asc`, `completed_desc` | Observed local completion date | Same as selected `sort` |
| `canceled_asc`, `canceled_desc` | Observed local cancellation date | Same as selected `sort` |

Every equal primary value uses stable ID **ascending**, including descending
modes. Title comparison is case-sensitive Python Unicode code point ordering,
without normalization, case folding, locale collation or fuzzy matching. For
example, `A` precedes `a`, and composed/decomposed strings remain distinct.
Original title values are returned unchanged. This is not Things' native visual
order, priority order or a claim of locale-aware alphabetical order.

All date sorts put known dates first and missing dates **last in both directions**.
Missing dates tie by ascending ID. Deadline sorting never substitutes activation,
creation, modification or lifecycle dates. Lifecycle sorting uses the applicable
local `YYYY-MM-DD` value from Tranche 18: same-day tasks tie by ID, ignoring time
of day for ordering. Failed property reads are errors, not missing dates.

`completed_*` requires explicit `scope={"kind":"builtin","id":"Logbook"}`
and `filters.status="completed"`; `canceled_*` requires the same scope and
`filters.status="canceled"`. Missing/mismatched status, other scopes and unknown
sorts return `INVALID_INPUT` before scope access. History never broadens implicitly.
Completion and cancellation properties are not interchangeable, even if Things
returns both for an item. Sorting alone internally requests only its one lifecycle
property. It exposes no lifecycle date keys or availability map unless
`include_lifecycle_dates` or a date-window filter already requests that output.
The required internal projection is validated at the transport and response
boundaries. Existing status applicability and historical parent rules remain.

```json
{"scope":{"kind":"builtin","id":"Today"},"filters":{"status":"open"},"sort":"deadline_asc","page_size":25}
```

```json
{"scope":{"kind":"builtin","id":"Logbook"},"filters":{"status":"completed"},"sort":"completed_desc","page_size":25}
```

A Logbook with more than 500 completed items returns `SNAPSHOT_LIMIT` for the
unwindowed form above. Add `completed_from`/`completed_before` (or an exact
`project_id`) to bound the native scan before the cap.

Processing validates scope/filters/sort, performs the existing bounded native
scan (including native lifecycle-window selection before the candidate cap),
applies summary filters, searches all eligible notes if requested, sorts the
**complete eligible matching set**, then slices offset/page size. Optional output
notes are fetched only for that selected page, or reused from notes search.
Sorting cannot bypass scope/search/response limits or make an incomplete scan a
successful result. An earliest-deadline task beyond the old first 25 IDs can
therefore appear on the first sorted page. All filters still combine with AND.

## Pagination and consistency

Use `call things_query_tasks --all-pages` or `call things_list_collections --all-pages`
to collect every page in one CLI invocation. The same flag works with
`things_tag_usage` when you explicitly set `include_items=true`. For example,

```sh
printf '%s\n' '{"scope":{"kind":"builtin","id":"Inbox"},"sort":"deadline_asc"}' |
  .venv/bin/things3-everywhere call things_query_tasks --all-pages
```

The CLI starts one read-only service, rejects a starting `cursor` and defaults
to 100 rows per page to reduce rescans. A supplied `page_size` takes precedence.
It prints one JSON object with ordered rows, a combined `count`, `pages_read`,
`has_more=false` and `next_cursor=null`. Scoped totals such as `matched_count`
and `scanned_count` are reported once. Even an empty result takes one page.
The collected row array is limited to 2,000,000 bytes of ASCII-escaped JSON
before pretty-printing. With `--summary`, the CLI checks every page without
buffering the row array, so this aggregate byte cap does not apply. Per-page
limits remain in effect. Requested note reads and searches still occur.

An expired or changed scope, limit violation or failed continuation returns
an error and no partial list. A later CLI invocation cannot reuse the cursor.
For manual paging, keep the same MCP connection. The original `things_today`,
`things_inbox` and `things_search` calls have limits without cursors. Query
the corresponding built-in scope for a pageable list.

Ordinary calls accept `page_size` (default 25, maximum 100). Repeat **all original
arguments**, adding `cursor` equal to the returned `next_cursor`. Page size,
projection, scope, filters, notes-search budgets and selected sort are bound
to the walk. Optional defaults may be omitted consistently; tags_all ordering is
normalized. Omitting sort and explicitly passing `stable_id_asc` are equivalent,
including on continuation. Changing sort returns `CURSOR_INCOMPATIBLE` before a
rescan. Final pages return has_more=false and next_cursor=null.

Each request scans at most 500 candidates of its selected scope or collection;
filters operate on the full bounded summary scan before paging. More candidates
return SNAPSHOT_LIMIT, even if a filter would match only one. No prefix is
presented as a complete result. Responses expose scan_cap, scanned_count (accepted
summaries), matched_count and truncated=false. Summary records are limited to two
megabytes after validation; AppleScript/protocol output has a four-megabyte cap.
At most eight walks live for 300 monotonic seconds from their first request.
Pagination state holds only the bounded request, digest, offset and expiry, not
task records/notes. Search cursors add a digest of all candidate notes, including
nonmatches, alongside the summary digest. There is no database, export, index or
persistent cache.

The next page rescans and compares the entire scope digest, including supported
summary fields and present modification dates. A detected insertion, deletion,
parent/content/stamp change invalidates the cursor with COLLECTION_CHANGED.
Lifecycle observations needed for sorting participate in the digest even when
hidden from public output; a detected same-day timestamp edit also invalidates
the walk, though ordering itself uses dates only. Searched-note digests still
include nonmatching candidates. No records, raw notes or observed lifecycle
values are stored in cursor state.
Collections compare their exposed metadata. The snapshot fixes scope, filters,
ordering and the initial digest; records are read again, not frozen in memory.
A changed scope must be queried afresh and earlier pages discarded.

These reads are sequential, **not atomic database snapshots**. Bulk property
reads check identity/order and modification dates again before returning.
Transient edits, modification-date granularity, missing modification dates,
changes after the final observation, and properties outside the projection remain
limits. Without notes search, unfetched notes changes can be detected only when a
modification stamp reflects them. Notes-search continuations re-read all
summary-filtered candidate notes and compare their content digest even when
modification stamps are absent. Any detected candidate note change invalidates
the walk, including an edit that keeps the same matches. Summary membership is
also rechecked after notes reads. This still cannot detect a transient edit
reverted between reads or an edit after the final read.
A known absent stamp is retained privately as null; no date is
invented. Concurrent app edits are not locked or prevented.

Every successful continuation returns a fresh single-use position; replay of the
previous cursor fails, rather than silently advancing again. A lost response
therefore requires starting a new walk. Expiry, exhaustion and consumed positions
return CURSOR_UNAVAILABLE; malformed, wrong-instance and argument-incompatible
cursors have distinct errors. Process replacement loses every cursor and yields
CURSOR_INSTANCE_MISMATCH for another namespace. Pagination is separate from
manual-edit approval sessions and never reveals a task or transfers an approval.

Runtime work is bounded by scope size and subprocess timeouts (15-second Apple
Event block, 20-second subprocess). Page notes may require three transport calls
(summary, page notes, summary). Notes search uses the same three-call bound
(summary, all eligible notes, summary), repeated on continuation. With no eligible
candidates it makes no notes call. UTF-8 limits are enforced inside AppleScript
before serialization and checked again in Python. Even worst-case JSON escaping
of the 512 KiB budget fits the existing four-megabyte response limit; no chunking
or increased global limit is needed. A slow but below-cap scope can time out; it is not
reported as partial success. No automatic retry is performed.

## Localization and reconnect

The vendor requires localized AppleScript list names. This tranche implements
only the six documented English names. Resolution requires each name exactly
once among at most 32 native lists; otherwise SCOPE_UNAVAILABLE gives actionable
English-language guidance. It does not try URL IDs or guess translations.
Project/area/tag discovery and stable-ID container queries do not require English
built-in names. Non-English app behavior is covered synthetically by rejection;
no installation language was changed for testing. A locale mapping is later work.

Finish handoffs before reconnecting the existing MCP. Require fourteen tools,
`tranche18.0`, repeated instance identity and writes disabled. Inspect the actual
`things_query_tasks` schema for `filters.notes_contains`, plus `things_get_collection`
and optional task `include_parent`. The old connection
cannot acquire new Python or schemas just because source files changed.

Automatic existing-task mutations remain blocked by RECURRENCE_UNSAFE. Creation
and manual handoff contracts are unchanged. Approval is not recurrence evidence.

## Typed details and direct task parents (Tranche 17)

Call `things_get_collection({"kind":"project","id":"DISCOVERED_ID"})` or use
`kind="area"`. Stable IDs are required. The result is `{"collection": {...}}`.
Projects resolve through application `projects`, areas through `areas`, with
unique typed membership, exact returned ID and class checks. Logged-only
collections are excluded, including logged-only projects; a completed project
still in application projects is eligible. Names never substitute for IDs.
No child tasks are fetched or counted; use `things_query_tasks` for those.

Project fields: `kind`, `id`, `name`, `status`, `area_id`, `deadline`, `tags`.
`deadline` is the documented due date formatted as a local calendar date, not
Start. `area_id` is the direct public area relationship. Only
`include_notes=true` reads and returns project `notes`. Area fields are only
`kind`, `id`, `name`, `tags`; areas inherit list properties, not task properties.
Their notes, status, deadline and area parent are unsupported, even when notes
are requested. The installed dictionary documents area `collapsed`, but it is
UI state and is intentionally excluded. Project lifecycle/scheduling properties
are also deferred; no timestamps, headings or recurrence are inferred.

Values present as `""`, `[]` or `null` mean successfully fetched and empty.
`field_availability.notes` is `available`, `not_requested` or `unsupported`.
For areas the same map marks `status`, `deadline`, `area_id` unsupported.
A temporarily unreadable requested supported property returns a sanitized
`PROPERTY_UNAVAILABLE` error for the whole call, not a partial collection or
empty value. Permission/timeout failures retain their own codes. There is no
silent empty fallback. Missing identity and wrong kind remain separate errors.

Metadata includes `membership`, `tags_semantics` and
`consistency="sequential_non_atomic"`. Tags are observed names from the public
AppleScript tags collection; direct versus inherited origin is unestablished.
No inheritance expansion is performed.

Bounds: name 500 characters, at most 100 observed tags of 500 characters each,
notes 20,000 characters, native serialized detail UTF-8 at most 200,000 bytes and
Python ASCII-escaped detail at most 200,000 bytes. Native string-length checks
are conservative for non-BMP characters. Oversize native properties return
`PROPERTY_LIMIT`; malformed or oversized adapter records return `INVALID_RESPONSE`.
The transport retains its 4 MB cap and 15-second event/20-second process limits.
No background indexing, persistent caching, private database access or UI reveal.

`things_get_task({"id":"TASK_ID"})` keeps its default output, including notes.
Opt in with `include_parent=true` to add a sibling `parent_context` object:
`{"project_id":"PROJECT_ID","area_id":null}`, or direct area ID with null
project ID, or both null for no parent. Project membership takes precedence;
no area relationship is read for a task already in a project. Retrieve the
project's own details separately to find its area. Parent names and notes are
never fetched. Unavailable parents are errors, never fabricated nulls.

Task detail lookup now applies the existing ordinary-task identity guards:
`tstk`/`tslt`, explicit project-wrapper exclusion, exact ID and unique active or
Logbook membership. Active/Logbook overlap must agree in fetched content and,
when requested, direct parents. Task detail reads support logged tasks; collection
detail lookup does not add logged-project discovery. No write eligibility changes.
Sequential reads are bounded observations, not an atomic snapshot or lock.

## Logbook lifecycle reviews (Tranche 18)

```json
{"scope":{"kind":"builtin","id":"Logbook"},"filters":{"status":"completed","completed_from":"2026-11-09","completed_before":"2026-11-17"},"page_size":25}
```

This extends `things_query_tasks`; no public tool was added. The exact new
arguments are:

| Argument | Contract |
| --- | --- |
| `filters.completed_from`, `filters.completed_before` | Both required together, valid `YYYY-MM-DD`, `from < before`, explicit `status="completed"`. |
| `filters.canceled_from`, `filters.canceled_before` | Both required together, valid `YYYY-MM-DD`, `from < before`, explicit `status="canceled"`. |
| `include_lifecycle_dates` | Optional boolean, default false. Project applicable lifecycle dates even without a date window. |
| `filters.project_id` | Optional exact observed parent project ID; never title matching. |
| `filters.direct_area_id` | Optional exact observed direct area ID; tasks with any project parent are excluded. |

Every new historical argument requires exactly `scope={"kind":"builtin",
"id":"Logbook"}`. Completion and cancellation windows cannot be combined;
`project_id` and `direct_area_id` cannot be combined. Missing status/bounds,
nulls, timestamps instead of date-only bounds, invalid dates (including invalid
leap days), equal/reversed bounds and other scopes return `INVALID_INPUT` before
app access. Existing title, notes, tags, status and inclusive deadline filters
still combine with AND. Parent filters and lifecycle projection can be used
without a date window, subject to the original whole-scope cap.

Ranges are **half-open**: `from <= observed lifecycle date < before`, in the
Mac's local timezone. Each boundary is constructed independently using a local
Gregorian calendar. No fixed 24-hour addition defines a day; synthetic Foundation
checks cover 23-hour and 25-hour days in America/New_York. One day is expressed
using adjacent calendar dates. The caller resolves relative phrases such as
“this week” to explicit dates; no week-start convention is silently invented.

The installed public dictionary declares `completion date` (`cmpd`),
`cancellation date` (`cncd`), `creation date`, `modification date` and status.
The [official guide](https://culturedcode.com/things/support/articles/4562654/)
documents these properties and built-in collection access. Apple's
[filter reference form](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_reference_forms.html)
defines `whose` predicates. Native count, bulk properties and date-window
predicates were verified against existing Logbook data.

A live completed item retained a time-of-day component. Its completion and
cancellation properties returned **the same date**, despite its completed status.
Therefore the bridge never classifies an item from the presence of a date alone.
Only a completed item can expose/match `completion_date`; only a canceled item
can expose/match `cancellation_date`. A reopened open item cannot match either
window, even if a stale date remains. These are currently observed lifecycle
properties, potentially editable in Things, not an immutable event history.
Creation, modification, deadline, activation date and Logbook position never
substitute for them. An open live control returned `missing value` for both dates;
a canceled live control was unavailable. Other status-transition retention
behavior is unknown and is not inferred from these observations.

Output dates are local `YYYY-MM-DD`. The filtered property's date is returned
automatically; `include_lifecycle_dates=true` requests both properties and exposes
only the status-applicable date. `field_availability` distinguishes `available`,
`missing`, `not_requested` and `not_applicable`. Applicable missing values are
returned as null and do not match date windows. Nonapplicable/unrequested date
keys are omitted. Unsupported dictionary properties fail with
`UNSUPPORTED_INTERFACE`; supported but unreadable properties fail with
`PROPERTY_UNAVAILABLE`. Permission and timeout failures retain their own errors.
Malformed observations produce `INVALID_RESPONSE`. No failed read becomes an
empty result or a fabricated missing date. Without a window or projection,
legacy records have no new lifecycle fields or availability map.

Coverage is **Logbook only**. Completed items can await logging (the official
`log completed now` documentation describes manual logging). The documented
application `to dos` collection can be inspected separately for completed items,
but this tool does not union it into an explicitly requested Logbook scope.
The live inspection found zero such active completed items. The bridge neither
logs them nor claims that this response covers every completion across all lists.
Response `history` metadata states coverage, local-date precision, native
selection, candidate-cap stage and the exclusion of unlogged completed items.

Parent filtering uses observed public relationships only. A project reference
and an area reported alongside it do not mean direct area membership. No
project-to-area expansion or original-assignment reconstruction occurs. Missing
parent data means no observed relationship, **not proof that an item was
originally unassigned**. All 347 live Logbook candidates had missing project/area
references, so historical positive-parent retention and direct-area live controls
remain incomplete. Synthetic exact-ID, inherited-versus-direct-area and missing
parent tests pass. Original historical project/area assignment is unsupported.

Native status/date predicates narrow Logbook **before** the unchanged
500-candidate cap and before summary materialization. The cap counts native
candidates, including any subsequently excluded project wrappers. Other filters
(including parent/title/tags/deadline/notes) do not bypass this cap. Without a date
window the entire scope must fit. More than 500 candidates returns
`SNAPSHOT_LIMIT`, never a partial page or zero-match success. The 2 MB summary,
4 MB transport, 15-second Apple Event block and 20-second process bounds remain;
under-cap reads can still time out. No persistent history index/cache exists.
Notes are resolved by exact requested IDs inside the original scope, avoiding
materialization of a large unrelated Logbook during page/notes-search reads.
The existing 100-note, 20,000-character and 512 KiB UTF-8 search budgets all apply
after lifecycle/summary filtering and before pagination.

Ordering defaults to ascending stable ID; Tranche 22 adds the explicit sort modes
above without changing date-window semantics. Cursor requests bind sort, filters and projection;
digests include observed lifecycle timestamps with UTC offsets, retaining
within-day and repeated-DST-hour distinctions even though output is date-only.
Native sequential reads recheck selected IDs, modification dates and requested
lifecycle dates. Insertions, removals, status/parent changes or changed observed
dates invalidate continuation when detected. Notes-search content digests still
apply independently, including nonmatching note candidates. Cursors remain
single-use, process-local, five-minute walks, at most eight active walks. No task
records or notes are stored in cursor state. Reads remain non-atomic: transient
edits reverted between observations and edits after the final read can escape
detection. No atomicity or immutable-history guarantee is made.

Default queries do not retrieve notes or lifecycle dates. A date window authorizes
its lifecycle property, not notes. `notes_contains` authorizes bounded note reads;
`include_notes` separately controls matched-page note output. Today, Inbox,
legacy search, creation, handoffs and recurrence policy retain their contracts.
No Things mutation or navigation is part of this feature.

Source schema: `tranche18.0`, fourteen tools, package 0.1.0. Registered Tranche 17
acceptance passed before development. A fresh Codex client/process must load the
new query schema before registered Tranche 18 acceptance can be claimed. Fresh
standalone SDK checks do not establish that acceptance. Do not change persistent
registration or write settings to load this release.

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --fake
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --live
```

The opt-in live checker reads an existing completion independently, checks its
containing and adjacent periods, traverses pages and reports aggregates only.
Missing canceled controls are explicitly `INCOMPLETE`; it never manufactures one.

## Task notes projections (Tranche 20)

The independent convenience and task-detail interfaces now avoid source notes
reads when excluded. `things_get_task` retains full notes by default and supports
`include_notes=false`, including with `include_parent=true`. Today, Inbox and
legacy title search retain their output defaults and 100-result behavior, with
`include_notes` now controlling actual retrieval. Typed collection and workspace
contracts above are unchanged. See [read projections](read-projections.md) for
not-fetched versus empty semantics, full-snapshot workflows, privacy, bounds and
non-atomic read limitations.

## Activation-date observation (Tranche 24A)

`include_activation_date` defaults to false on task details, exact-ID batches and
scoped queries. It independently projects the supported AppleScript property as a
local ISO date-time with offset and `activation_date_state` (`available`/`missing`).
Default reads omit the field at source and output. Failed or unsupported property
reads are errors, never missing dates. It does not establish UI Start/When or a
reminder. No activation filtering/sorting is added. Requested values participate
in cursor change detection without raw contents in cursor state. Existing notes,
identity, lifecycle, parent, sorting and budget contracts remain. See
[scheduling observations](scheduling-observations.md) and the
[Tranche 24A report](tranche-24a-report.md) for evidence and acceptance gaps.
