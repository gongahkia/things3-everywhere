# New project containers — Tranches 26, 31 and 32 Stage 3

`things_create_project` creates a project container. `things_create_task` and
`things_create_tasks` continue to create ordinary tasks, including tasks inside
an existing project. Historical registered Tranche 26 and a title-only project
live control passed after the original source-only report. Those receipts remain
private and unchanged. Tranche 31's separately approved combined-field creation
passed production verification and later independent read-only recovery. Its
original independent failure remains preserved; the later read is not an atomic
creation-time snapshot. No further live creation approval is implied.

Tranche 32 Stage 3 (`tranche32.1`) enables **supplied title only** with an exact
existing `area_id`. Every unfiled optional-field subset remains supported. Area
requests with any supplied notes, tags or deadline, including empty notes/tags,
remain preview-only under `PROJECT_AREA_UNVERIFIED`. Native Area creation and
ordinary direct-Area task creation already passed their own live controls; those
approvals do not authorize creating a project. The separately approved project-in-Area control subsequently passed registered,
production and independent live acceptance; its exact project ID is preserved in
the private receipt. Repeated creation was blocked by duplicate-title preflight.
See the [Stage 3 source report](tranche-32-stage3-report.md).

## Public contract

```json
{"fields":{"title":"Backend Engineering","notes":"Architecture, implementation and testing.","tags":["Pending"],"deadline":"2026-12-10"},"execution":"preview"}
```

`fields.title` is required: nonblank valid Unicode, maximum 500 characters.
Optional notes allow 10,000 Unicode characters, including explicitly empty text.
Tags accept at most 25 distinct existing exact names, each 1–80 characters;
commas, line breaks and surrounding whitespace are rejected. Tags must resolve
uniquely; nothing creates missing tags. Deadline accepts an exact valid local
`YYYY-MM-DD`, without clearing, natural language or time components. Optional
`area_id` is a stable exact existing area ID, never a name or task destination.
Omit it for the unfiled candidate. Explicit null is rejected by the public schema.
Unknown top-level and field arguments are rejected. There are no raw URL, child
task, checklist, heading, status, completion, cancellation, recurrence, scheduling,
reminder or token parameters. Supplied fields are never dropped or truncated.

| Combination | Preview | Execution implementation |
| --- | --- | --- |
| Supplied title only, no area | Supported | Historical exact-request title-only live acceptance preserved |
| Title + notes, no area | Supported | Offline tested |
| Title + existing tags, no area | Supported | Offline tested |
| Title + deadline, no area | Supported | Offline tested |
| Title + notes + existing tags, no area | Supported | Offline tested |
| Title + notes + deadline, no area | Supported | Offline tested |
| Title + existing tags + deadline, no area | Supported | Offline tested |
| Title + notes + existing tags + deadline, no area | Supported | Offline tested |
| Exact existing `area_id`, supplied title only | Supported | One separately approved live control passed |
| Exact existing `area_id`, any supplied optional field | Supported | `PROJECT_AREA_UNVERIFIED`, even explicit empty notes/tags |
| Unsupported scheduling, child or status fields | Rejected | Rejected |

Explicit empty notes/tags are supported. The normalized request retains presence:
omitted fields produce no URL parameter; supplied empty values produce `notes=`
or `tags=`. Both must read back as empty for a newly created project. Omitted
deadline must read back as absent; an empty or null deadline is rejected.

Every real execution additionally requires separate approval of the exact request,
`execution="execute"` and a process-local `THINGS_ALLOW_WRITES=true` opt-in.
Persistent registered MCP writes remain false. Prior task/batch approvals do not
authorize a project. Neither preview nor capability metadata grants approval.

## Backend research and decision

The official [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
shows `make new project` with name/notes and subsequent tags/deadline changes.
The installed dictionary has project `tspt` inheriting to-do `tstk`, read-only ID,
writable notes/tags/deadline/area, and child to-dos. An assigned `make` result can
be read by its ID [Inference]; this was not executed. Unfiled insertion defaults,
combined creation properties and creation-time area assignment remain unverified.
We implement no native creation fallback or follow-up assignment.

The official [URL contract](https://culturedcode.com/things/support/articles/2803573/)
documents `add-project`, notes up to 10,000 characters, existing comma-separated
tags, deadline, `area-id`, optional scheduling, child `to-dos`, and a single project
ID in the `x-success` callback's `x-things-id`. Authorization tokens apply to
existing-data changes; none is required/retrieved for this add command. Unknown
tag names can be ignored by Things, so preflight and readback are mandatory.
Scheduling and child parameters are excluded from our builder. `reveal` defaults
false and is omitted. Creation-specific behavior is tested offline, not assumed
from the existing task add route.

Chosen backend: `things_url_add_project`, one `things:///add-project` URL. A
separate fixed `open_add_project_url.applescript` accepts only that command prefix
and independently checks opt-in/execute. It receives JSON on stdin; content,
callbacks and IDs are never placed in shell arguments or diagnostics. The existing
callback parser, bounded HTTP receiver, one-attempt state and timeout machinery
are reused. Project-specific construction/dispatch guards cannot accept task add
requests, arbitrary URL parameters or weaker verification.

The builder encodes the validated request with UTF-8 percent encoding. Unicode,
multiline notes and reserved characters round-trip without normalization or
truncation. Exact validated tag names are joined with commas before encoding;
commas inside tag names are rejected instead of being split silently. Deadline
has its own parameter and is never converted into `when`. Every supported execution subset uses the
same single-dispatch route; there is no property-assignment repair afterward.

## Preflight and preview

The service validates all input, acquires one process-local attempt slot and the
shared service write lock, then checks local dispatcher prerequisites, exact tag
eligibility, optional typed area identity and exact project-name duplicates.
Duplicate coverage is application projects plus typed project identities among
Logbook entries. Native title predicates narrow both collections before the
combined cap of 500 candidates and 2,000,000 UTF-8 name bytes. The bridge compares
candidate names byte-for-byte before classifying exact duplicates.
Trash and unobserved device history are excluded. No title is treated as a global
identity, and the scan is not an atomic reservation against another device.

An exact name match returns `PROJECT_NAME_EXISTS` in preview and rejects execution;
no override is exposed. In this installed dictionary `projects of Logbook` is
unavailable even though the general guide describes built-in project collections.
The reader uses Logbook to-dos only as duplicate candidates, then requires the
exact typed `project id`, real project class and unique Logbook ID membership.
A genuine ordinary class (`tstk`) with the same title does not establish a
project duplicate. An exact historical match represented only by an ambiguous
wrapper blocks with `PROJECT_HISTORY_NAME_UNVERIFIED` pending independent review;
missing typed lookup does not prove it is an ordinary task. This
historical candidate path is never used as proof of a newly created project.

Preview includes normalized fields/optional area, selected backend and limits,
expected content/defaults, duplicate/tag/area evidence, execution blockers,
verification requirements, authorization/recovery text, non-atomic semantics,
`retry_safe=false` and `mutated=false`. It enters no creation method and binds no
receiver. Tags and duplicate eligibility are rechecked before the one dispatch;
preflight can become stale afterward. An unavailable property fails explicitly,
not as empty notes, absent area or zero children.

## Typed verification and uncertain outcomes

A successful callback must contain exactly one valid stable ID. Readback resolves
that exact ID through application `projects`, requiring exactly one typed match
and actual `tspt` class. Generic `to do` / `tslt` wrappers are rejected. The typed
reader reuses Tranche 17 collection identity and field validation, adding observed
class/membership evidence and the public project's child-to-do count.

Verification compares exact title, notes/default empty text, observed tag set/default
empty set, deadline/default absence and open status. It separately compares the
public direct `area` relationship and requires zero child tasks. The unfiled
candidate's expected area is null, but success requires an explicit fetched
missing area relationship. A missing JSON key or failed native property read
cannot satisfy it. Omission of `area-id` alone proves nothing about placement;
the URL documentation does not establish that postcondition. An unexpected area
or child produces acknowledged-unverified recovery, never a corrective move/delete.
Reads are sequential observations, not immutable event history.

For an Area-targeted project, preflight must return one exact genuine `tsaa`
application-Area identity; project/task IDs, missing or duplicate identities and
malformed evidence fail. This typed lookup is repeated immediately before the
single URL dispatch. The URL contains `area-id=EXACT_ID`, never an Area name,
`list-id`, scheduling, children or `reveal`. No `update-project` or later assignment
runs. The same exact callback ID must resolve to one genuine `tspt` project.

Area placement requires both its fetched direct `area_id` and a second bounded
application-project scan. Every scanned project must be `tspt` with a unique ID;
its direct Area parent, when present, must be `tsaa`. Exactly one matching project
ID must belong to the requested Area. The Area itself is resolved before and
after that scan. Missing properties, unavailable/oversized scans, wrong parents,
zero/duplicate membership and conflicting reads fail, retaining the acknowledged
ID as `accepted_unverified`. The project remains distinct from ordinary direct
Area tasks and tasks inside a project.

The installed dictionary does not declare `projects` on Area; a native
`projects whose area is targetArea` query failed with coercion error -1700.
The supported equivalent enumerates at most 500 application projects and their
direct public Area relationships, as the existing Area counter does. This is a
second sequential observation of the same public relationship, **not an independent
data source or atomic snapshot**. It does not cover Trash or arbitrary history;
changes after the last observation can escape detection. The separately approved project-in-Area control passed production and independent
readback on 2026-11-18; historical source-only reports remain unchanged.

Tag equality compares the observed unordered set. The public tag collection does
not establish direct-versus-inherited provenance. Unexpected observed tags fail
verification, including tags that appear inherited; no compensating tag edit runs.

Outcomes: `preview`; `verified` only after all postconditions; `unknown` for a
failed/missing callback or uncertain dispatch; `accepted_unverified` after an
acknowledgment with malformed/conflicting ID or failed readback; and
`not_attempted` in sanitized pre-dispatch errors. Errors use established
`BridgeError` conventions and MCP `isError=true`. Any valid acknowledged ID is
retained privately. Content and organization verification states remain separate.
No retry, compensation, fallback, title-search substitution or duplicate repair
runs automatically. A callback is evidence of acknowledgment, not full success.

Conflicting valid IDs received while the correlated receiver remains open make
its result acknowledged-unverified and retain the first ID. Duplicate identical
callbacks are rejected without another dispatch. Late callbacks after receiver
closure cannot be observed; no global exactly-once guarantee is claimed.

## Bounds, receipts and independent inspection

| Resource | Limit |
| --- | --- |
| Title / notes / tags | 500 / 10,000 Unicode characters / 25 × 80 characters |
| Compact ASCII-escaped request | 100,000 bytes; Unicode may reach the byte bound first |
| Duplicate candidates / name bytes | 500 / 2,000,000 UTF-8 bytes |
| Native observation response | 200,000 bytes; unavailable/oversized properties reject |
| Preview or successful private receipt | 350,000 bytes |
| Public response body | At most 500,000 bytes; admitted preview/receipt bound is stricter |
| Receiver / callback request | 60 seconds / 8,192 bytes; existing parser target bound 4,096 characters |
| Dictionary / native subprocess / Apple Event | 10 / 20 / 15 seconds |
| Cooperative attempt / admission reserve | 300 / 180 seconds before invoking the creation path |
| Concurrent attempts | One project attempt per process, including preview; no queue |

The service lock covers preflight, callback and verification and is shared with
single-task and batch writes in that service. There is no cross-process lock,
durable journal, background worker, persistent queue or task database. Timers do
not promise a hard real-time bound during OS suspension. Receipts are private
response data: the caller must retain them. Oversized acknowledged receipts become
accepted-unverified with the valid recovery ID retained.

Independent read-only inspection can combine `things_get_collection` with a typed
project query. The separate `scripts/check_created_project_container.applescript`
also accepts `{"project_id":"RETURNED_ID","fields":{"title":"EXACT_TITLE"}}`
on stdin, plus supplied optional fields/area when applicable. It reads exact typed
project membership, content, direct area and child count without the production
verification handler. With `area_id`, it independently resolves genuine unique
`tsaa` identity and performs its own bounded reverse project-membership scan.
The Tranche 31 Foundation date comparison correction is retained. Omitted fields
require empty notes/tags, absent deadline and open status; children must be zero. It never creates, edits or reveals anything. A project with
existing children deliberately fails this new-object zero-child postcondition.

## Historical Tranche 31 proposal — subsequently accepted

The following preserves the original proposal. Its separately approved execution
and later independent read-only recovery subsequently passed; the initial
independent failure remains preserved. This historical request grants no further
creation authority. The original prerequisites were to accept source `tranche31.0` on a fresh registered
connection, with nineteen tools, 59 descriptors, stable identity and writes false.
Then obtain separate explicit approval of this exact request. Normal registration
remains read-only; future execution additionally requires process-local opt-in.

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 31 acceptance — 20261118T063128Z — 0529e7",
    "notes": "Tranche 31 native project creation acceptance.",
    "tags": [
      "Pending"
    ],
    "deadline": "2026-12-10"
  },
  "execution": "execute"
}
```

Use the identical fields with `execution="preview"` to recheck immediately before
any authorized dispatch. The existing `Pending` tag was independently discovered
as `BULfa35PCAn1LtsmBA6A2u`; preflight must establish that it still resolves uniquely.
The final read-only source preview retained every supplied field, found zero exact
or ambiguous historical name matches, reported only `READ_ONLY`, and entered no
creation method, callback receiver or socket. All eight optional-field subsets
passed the same guarded live preview checks.

A future acknowledged ID must identify one actual `tspt` project with exact title,
notes, observed tag set `["Pending"]`, deadline `2026-12-10`, open status, explicitly
observed direct area absence and zero child tasks. Retain the integrated receipt.
Independently run `scripts/check_created_project_container.applescript` read-only,
passing that returned ID as `project_id` and exactly the same `fields` on stdin.
Both verifiers must agree. The callback alone is insufficient.

On unknown or `accepted_unverified`, stop and preserve the private receipt/valid
ID. Read only that exact ID if available; missing IDs require human inspection.
Do not reconstruct identity by title, replay, retry, repair, compensate or delete.
A new attempt needs new approval. No movement session is used or revealed.

The original preview, all-subset evidence, request and limitations are preserved
in [Tranche 31](tranche-31-report.md). The later production receipt and dated
read-only recovery are preserved privately. No further creation is authorized;
the independently gated area proposal is in [Tranche 32](tranche-32-report.md).
