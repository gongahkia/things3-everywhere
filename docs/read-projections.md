# Source-level notes projections (Tranches 20–21)

Source schema `tranche24a.0`, package 0.1.0; seventeen public tools.
Selected-task inspection also defaults to no source notes; see [UI context](ui-context.md).
The read-only `include_notes` flag controls retrieval from Things as well as
response fields. It is not a write permission or a general property language.

| Tool / workflow | Default notes retrieval and output | Explicit request |
| --- | --- | --- |
| `things_today`, `things_inbox`, `things_search` | No notes fetched or returned | `include_notes=true` fetches and returns complete notes for returned tasks. |
| `things_get_tasks` | No task notes fetched or returned; 1–25 exact IDs | `include_notes=true` fetches bounded notes; optional direct parents in the same batch. See [batch reads](batch-reads.md). |
| `things_get_task` | Complete notes fetched and returned, preserving legacy details | `include_notes=false` fetches only ID, title, status, observed tags and deadline; recurrence stays unknown. |
| `things_get_task(include_parent=true)` | Same task default, plus direct project/area IDs | Combine with `include_notes=false`; one task-reader invocation, no parent notes. |
| `things_get_collection(kind="project")` | No project notes | `include_notes=true` fetches project notes within existing detail bounds. |
| `things_get_collection(kind="area")` | Notes unsupported, never fetched | Existing flags do not add unsupported area properties. |
| `things_query_tasks` without `notes_contains` | Summary only | `include_notes=true` fetches matched-page notes through the existing bounded reader. |
| `things_query_tasks` with `notes_contains` | Eligible candidate notes fetched internally; omitted from output | `include_notes=true` reuses searched notes for the matching page, without another notes read. |
| Manual preparation / reveal preflight / verification | Full internal notes snapshots | Required for conflict and unchanged-field checks; existing public handoff projections are unchanged. |
| Creation read-back verification | Full internal notes snapshot | Required to compare exact requested notes or the empty default. |
| Existing-update/completion previews | No original notes fetched; output remains supplied proposal and blockers | Stable-ID/type checks and recurrence unknown remain. |
| Existing-update/completion execute-mode baseline and verification | Full internal task baseline | Unchanged comparison and eligibility; automatic execution remains `RECURRENCE_UNSAFE`. |
| Collection discovery / workspace summaries / lifecycle projection | No task notes | Existing independent workspace contracts are unchanged. |

Examples:

```json
{"id":"TASK_ID","include_notes":false}
```

```json
{"id":"TASK_ID","include_parent":true,"include_notes":false}
```

Use `things_get_task({"id":"TASK_ID"})` for full legacy task details, or
`include_notes=true` on a supported list/query/detail tool when notes are needed.
Legacy `things_search` still searches open titles using native AppleScript
`contains`, regardless of its output projection; scoped notes search belongs to
`things_query_tasks`.

## Representation and failure behavior

An excluded task row contains five fields, rather than a fabricated empty notes
slot. The parser requires exactly the row shape corresponding to the validated
boolean. Internally `Task.notes=None` means **not fetched**. A string means
**fetched**, with `""` meaning fetched-and-empty and other strings preserving
complete content. Full six-field parsing still rejects null/missing/non-string
notes. A failed property read returns a sanitized error, never a successful empty
or partial task. Serializing a not-fetched task as a full task raises an error;
the internal null is never returned as task notes or silently converted to `""`.
The absence of the public `notes` key means omitted, not empty.

The fixed `projectedTaskRow` AppleScript handler conditionally evaluates the one
`notes of t` expression. Python validates flags at service, adapter and transport
boundaries. MCP schemas reject arbitrary properties/expressions. Internal handoff/creation snapshot
operations do not accept projection flags, and their `taskRow` wrapper explicitly
selects full notes. Parent resolution reads only direct IDs. The first task and
parent are no longer re-read merely to compare them with themselves.

Exact stable IDs, both supported to-do classes, typed membership and project-wrapper
exclusion remain mandatory. A notes-free detail with duplicate active/Logbook
records fails closed with `TASK_LOOKUP_AMBIGUOUS`: projected fields cannot establish
full duplicate equality. Full reads retain comparison of complete records and
parent IDs. There is no hidden fallback that fetches excluded notes.

## Compatibility, privacy and bounds

Today, Inbox and legacy search preserve all arguments/defaults, native selection,
50-result default, 100-result maximum and `has_more`. They do not go through the
workspace's separate 500-candidate scan cap. Task details preserve full notes by
default; only the optional detail argument is new. Typed collection fields and
identities are unchanged. Notes search preserves pre-pagination matching, case
sensitivity, digests, UTF-8/candidate budgets, cursor invalidation and no raw notes
in cursors. Manual handoff sessions, creation checks, disabled writes and recurrence
eligibility are unchanged.

Excluding notes reduces private data read across the Things boundary, beyond
removing it from JSON. There is no persistent cache/index, additional service,
permission requirement or logging of note content. The existing 4 MB transport
response cap, 15-second Apple Event and 20-second subprocess timeouts remain;
legacy full notes have no new truncation or per-note limit. Workspace and typed
collection property/byte limits remain separate. Collection discovery and
sequential property reads remain non-atomic; tasks may change between compared
calls, and projection is not a snapshot lock.

Instrumented synthetic tests execute extracted production AppleScript row,
convenience-loop, detail and parent branches with the actual notes expression
replaced by a counting/failing spy. They prove zero notes access when excluded
and expected access when required, including 601 candidates with 100 returned.
Unmodified identity guards and existing workflow regressions run separately.
Live output comparisons alone do not establish source-level non-access.

Run `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_projections.py --fake`
for SDK integration. With `--live`, list, detail, parent and project checks run
without notes and note comparisons are marked `SKIPPED`. Only
`--live --include-notes` compares both projections on existing data.
The checker prints only counts, sizes, timings and status. A missing live positive
control is `INCOMPLETE`; it never creates one. See the [Tranche 20 report](tranche-20-report.md)
for actual evidence and limitations. Single-run timings are observations, not a
statistically significant speed claim.

## Registered-client boundary

Registered Tranche 20 and 21 acceptance subsequently passed, retaining the
notes-projection contracts. Registered Tranche 22 acceptance passed before
Tranche 23 development. Registered Tranche 23 acceptance subsequently passed.
Current source `tranche24a.0` retains seventeen tools and adds optional activation
observations; a fresh Codex client is required for registered Tranche 24A acceptance. Fresh source SDK checks and disk hashes are separate evidence.
No persistent registration or write-setting change is needed. See the
[Tranche 23 report](tranche-23-report.md).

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
