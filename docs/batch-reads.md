# Bounded exact-ID task batches (Tranche 21)

Introduced in `tranche21.0`. Registered Tranche 21 acceptance passed on 2026-11-17;
see the [Tranche 22 acceptance report](tranche-22-report.md). The batch contract is
unchanged by query sorting.
`things_get_tasks` retrieves existing ordinary tasks in one read-only request.
It retains `things_get_task`; singular details still fetch notes by default.
Projects and areas belong to `things_get_collection`.

```json
{"ids":["TASK_ID_1","TASK_ID_2"],"include_notes":false,"include_parent":false}
```

The required argument is `ids`. The optional boolean projections
`include_notes`, `include_parent`, `include_activation_date` and
`include_membership` default to false. IDs require the established
1–128 ASCII letter/digit/period/underscore/hyphen form. Supply 1–25 distinct IDs
discovered through public reads; duplicates and unknown arguments are rejected.
There is no title lookup, arbitrary expression, SQL, script or property language.
A string resembling a title but satisfying the ID grammar is treated solely as
an exact ID and does not trigger search.

## Ordered complete outcomes

```json
{
  "results":[
    {"id":"TASK_ID_1","outcome":"found","task":{"id":"TASK_ID_1"}},
    {"id":"TASK_ID_2","outcome":"not_found","error":{"code":"NOT_FOUND"}}
  ],
  "requested_count":2,
  "found_count":1,
  "consistency":"bounded_non_atomic"
}
```

This illustration abbreviates task and error fields. Found tasks use the existing
task model: exact ID, title, observed tags, nullable deadline, status and unknown
recurrence; requested notes are added. Errors use the existing fixed `BridgeError`
shape (`code`, `message`, `outcome`, `retry_safe`, applicable recovery guidance).
An error's `outcome=not_attempted` concerns mutation; the containing result's
`outcome` describes the read. No mutation is attempted by this tool.

Successful batch envelopes contain exactly one entry per requested ID, in caller
order, including explicit errors. `found_count` counts only found entries; it does
not mean every requested task was found. A partial or reordered internal envelope,
unrequested ID, mismatched row ID, duplicate extra entry, unsupported row shape or
conflicting identity rejects the entire response. There is no title-based recovery.

| Boundary | Result |
| --- | --- |
| ID absent at the initial exact lookup | Item `outcome=not_found`, `error.code=NOT_FOUND`; other entries can succeed. |
| Verified project/area or unsupported task kind | Item `outcome=unsupported_kind`, `error.code=ITEM_KIND_UNSUPPORTED`. |
| Permission denied, app unavailable/missing, timeout, process failure, unsupported interface | Batch-level existing structured error; no `results`. |
| Property failure or disappearance after lookup | Batch-level `PROPERTY_UNAVAILABLE`; a failed property read cannot establish absence. |
| Returned ID mismatch or malformed/incomplete transport record | Batch-level `INVALID_RESPONSE`. |
| Duplicate typed matches or conflicting active/Logbook observations | Batch-level `TASK_LOOKUP_AMBIGUOUS`; no partial results. |
| Conflicting container identity or an explicitly reported scope change | Batch-level `IDENTITY_CONFLICT` or `COLLECTION_CHANGED`. |
| Native property-size or aggregate notes/encoded record/data/result budget overrun | Batch-level `BATCH_LIMIT`; request fewer IDs or omit notes. Malformed transport properties instead produce `INVALID_RESPONSE`. |

All failures except the two item-local categories invalidate the batch. The native
reader catches only initial lookup absence and verified kind rejection. Property
reads and parent resolution happen outside that catch. Missing notes, malformed
notes and unavailable parents are errors, rather than empty or omitted substitutes.
No successful partial data is attached to a batch-level error.

## Identity and supported interfaces

One `get_tasks` transport call launches the existing fixed `things.applescript`
once. A bounded sequential loop uses public exact-ID references, typed active
`to dos` and Logbook membership, project exclusion and the existing ordinary-task
class guard (`tstk` and `tslt`). A project wrapped as a selected to-do remains
unsupported. Each row must return exactly its requested stable ID; Python checks
the same ID again. No private database, private API, index or cache is involved.

Active/Logbook behavior matches singular details: at most one typed match per
collection, at most two records per ID. A projected duplicate fails closed because
unfetched notes cannot establish full equality. Explicit full-note duplicates
require equal complete rows, and equal parents when requested. Actual note reads
for both records count toward the native aggregate notes budget, even though only
one task is returned. All other conflicting/ambiguous records invalidate the batch.

## Notes and direct parents

With default `include_notes=false`, `projectedTaskRow` does not evaluate the task's
`notes` property. The row has no notes slot and public output has no `notes` key.
Internal `Task.notes=None` means unfetched; it is never substituted with `""`.
With `include_notes=true`, actual notes are read, including genuinely empty strings,
Unicode and multiline content. Notes are not truncated. A failing read invalidates
the batch. Per-task and aggregate byte limits can be stricter than the character
limit, especially for escaped Unicode/control characters.

`include_parent=true` adds `parent_context={project_id,area_id}` to each found
entry, using the same direct-parent helper as singular details in the same script
invocation. A task in a project has its direct project ID and null direct area;
the project's area is not represented as the task's direct area. A direct area
task has null project ID and its direct area ID. No parent has both IDs, and
absence has both null. Unknown/conflicting/malformed parent information is a
batch-level error. Parent notes are never fetched. These are current observations,
not reconstructed historical relationships.

## Explicit resource budgets

| Resource | Bound |
| --- | --- |
| Request | 1–25 unique IDs, 128 ASCII characters each; normalized internal JSON at most 8,192 bytes. |
| Returned entries | Exactly the requested count, at most 25. |
| Underlying typed task records | At most 50: two active/Logbook observations per ID; no global task scan. |
| Task properties | Title 500 characters, at most 100 observed tags, each at most 500 characters. |
| Explicit notes | 20,000 characters per underlying note; 512 KiB aggregate UTF-8 text including duplicate reads. |
| Encoded record | 200,000 bytes; enforced natively and again using ASCII-escaped JSON in Python. |
| Aggregate data | 2,000,000 bytes; native accumulation reserves 100 bytes for the envelope, Python checks the public body again. |
| MCP result | 4,000,000 UTF-8 bytes for serialized `CallToolResult`, including text and structured copies; JSON-RPC framing adds its small envelope. |
| Parent-context reads | Zero by default, at most 50 helper calls when requested, one per underlying typed record. |
| Time | Existing 15-second Apple Event timeout and 20-second overall subprocess timeout per batch; MCP framing/preflight add overhead. |

Global transport limits were not increased. Native checks bound retained task
records and abort on overrun, although a single property must arrive from Things
before its size is known. Python's established subprocess transport captures one
bounded script response; it does not introduce a streaming or background reader.
Bounds fail explicitly without truncation, hidden failures or an automatic retry.
The limits apply independently: a record can fail its encoded budget while its
note is still below the character/UTF-8 aggregate budgets. Singular legacy task
notes retain their established behavior and do not acquire batch-specific limits.

## Consistency, privacy and measurements

`bounded_non_atomic` is explicit. Property reads, parent reads and separate IDs
are sequential. A user/device can change data between events or comparison calls.
Exact identity/conflicting-duplicate checks reject detected inconsistencies;
successful completion is not proof that every field came from one instant. No
lock, mutation, compensation, historical-parent invention or authoritative stale
cache is used. An initial missing item differs from a later property disappearance
and from an identity conflict.

Notes remain request-local memory. The reader stores no note cache, cursor,
persistent index or logs. Fixed errors contain no task text or raw subprocess
output. The CLI `--summary` prints only requested/found counts and consistency.
Synthetic source instrumentation replaces actual production notes expressions with
a counting/failing spy: omitted notes cause zero accesses, requested notes are
read, and parent helpers introduce no note reads. Live output omission alone is
not evidence of backend non-access. Apple Event counts were not independently traced.

`THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_batch.py --fake` checks
SDK ordering, projections, individual outcomes and a 25-ID synthetic batch.
Explicit `--live` discovers bounded existing workspace controls and compares
individual and batch reads with and without parent context. Notes stay off.
Use `--live --include-notes` to compare all four combinations. The checker
omits IDs, titles and notes from its output. Unavailable positive controls
are marked `INCOMPLETE`.

For three existing live controls, agent round trips fell from three singular MCP
calls to one batch. The production transport seam verifies three script launches
versus one; one batch still sends multiple Apple Events per task. Initial live
observations were 1.66–1.75 seconds for singular groups versus 1.07–1.25 seconds
for batches; the final run was 1.43–1.62 versus 1.02–1.15 seconds. Batch metadata
increased body sizes by 251 bytes and serialized MCP results by 363 bytes in these
controls (result bytes include text and structured copies, excluding JSON-RPC framing).
These single-run observations are not a scaling or 25-fold speed promise. Detailed
measurements and acceptance limits are in the [Tranche 21 report](tranche-21-report.md).

Registered Tranche 21 acceptance passed before Tranche 22 development: fifteen
tools, exact `tranche21.0`, disabled writes, stable identity and ordered batch
comparisons. Registered Tranche 22 acceptance subsequently passed; Tranche 23 requires a fresh
client for its two added UI tools. The fifteen previous definitions remain intact. Standalone
SDK checks and disk hashes do not establish registered-client acceptance. No
persistent MCP registration or write-setting change is needed.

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

## Exact-ID scope observations

Set `include_membership=true` to add `membership` to each result, including
item-local errors. The keys `application`, `logbook` and `trash` report
`present` or `not_observed` for the exact ID in each AppleScript to-do
collection. The corresponding collections can overlap. A top-level Trash
match carries no task contents by itself. The Trash collection does not expose
children nested under a trashed project, and a miss in any scope is insufficient
evidence of deletion, ordinary type or recurrence eligibility. Existing task
lookup outcomes and default projections are preserved.
