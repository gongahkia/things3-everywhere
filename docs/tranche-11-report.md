# Tranche 11 — workspace browsing and scoped pagination

## Baseline and preserved state

Started 2026-11-15 on clean main at `338deb2192b9358c627774f053867dbeeb3ebe55`,
origin `https://github.com/gongahkia/things3-everywhere`. The supplied repository
instructions were followed. Python pin 3.11.16 and the frozen lockfile were retained;
`uv sync --frozen --check` audited 30 packages and required no changes. Baseline
full unittest discovery passed 129 tests. No Makefile, separate formatter, linter
or type-check command is configured; existing scripts and Actions define checks.

During work HEAD advanced externally to `9da741bc635127b21d6115ab703e60d34e74a475`
(`editingtranche11`), incorporating fourteen implementation/test files already
written in this work. The agent ran no stage, commit or push command and did not
investigate the author of that change. State was preserved. Review against the
original `338deb2` baseline as well as the final working tree; working-tree diff
alone no longer includes most implementation. No pull, reset, clean, registration
change, lockfile regeneration or environment recreation occurred.

The earlier registered-MCP test in this conversation exposed eleven tools,
schema tranche09.1 and writes disabled. The user then explicitly approved one
manual completion reveal on a disposable task and confirmed completion. The
original session returned verified with status as its only changed field;
a same-ID read showed completed, and an independent exact-ID Logbook count was
one. This is the new user-confirmed Tranche 10 result, not a rerun prerequisite.
Historical failed Test C remains failed/consumed and was not rewritten. No task
IDs, titles, notes, cursor values or approval handles are stored in this report.

## Supported boundary and evidence matrix

Primary sources checked on 2026-11-15: [AppleScript commands](https://culturedcode.com/things/support/articles/4562654/),
[AppleScript boundaries](https://culturedcode.com/things/support/articles/2803572/),
[Shortcuts actions](https://culturedcode.com/things/support/articles/9596775/),
[URL scheme](https://culturedcode.com/things/support/articles/2803573/), and
[integration safety](https://culturedcode.com/things/support/articles/5510170/).
The installed Things 3.24.1 dictionary was inspected via sdef; private terms were
not invoked. “Present” below is interface evidence, not an independent contract.

| Capability | Vendor documentation | Installed interface | Bridge implementation | Synthetic tests | Installed-app evidence |
| --- | --- | --- | --- | --- | --- |
| Built-in task lists | Six requested lists; localized names | list ID/name/to dos | Six explicit scopes, English only; no Trash | All scopes, empty/populated, locale rejection | All six queried |
| Projects | projects, child to dos, area | project inherits task | Typed discovery; active exact-ID children | Duplicate names, wrong kinds, parent conflicts | Discovery and one project page |
| Areas | areas, child to dos | area inherits list | Discovery; direct active tasks only | Direct/project-child distinction | Empty discovery; positive skipped |
| Tags | tags, parent tag | IDs, names, hierarchy | Discovery; native-name all-match filter | Parent/duplicate/exact matching | Discovery; positive tag filter skipped |
| Task fields | title/notes/status/tags/deadline/parents | Terms present | Summary plus explicit page notes | Unicode, absence, projection/errors | Summary, status/title filter, page notes |
| Dates | due date is deadline | activation/modification also present | Inclusive date-only deadline filters | Leap dates/boundaries/null | Positive deadline filter skipped |
| Search | AppleScript collections; URL search opens UI | Structured selectors available | Explicit scopes and Python filters | Filtered exhaustion | Title/status positive |
| Other fields | Shortcuts offers additional fields | Some AppleScript terms/private terms | Start/reminder/heading/checklist/recurrence omitted | Unsupported metadata and input rejection | No completeness claim |
| Writes | Supported platform commands exist | Mutable properties/commands | Existing creation/handoff retained; no new mutations | Prior safety suite retained | None executed in Tranche 11 |

Parent fields are kept distinct: project.area and tag.parent_tag are direct;
a task's project is its direct parent when present, while its simultaneous area
reference is not labeled a second direct parent. Areas are normalized to direct
tasks by the bridge rather than assuming native descendant enumeration. Installed
area/project-child nesting could not be verified because there are no areas.
Tags mean the native AppleScript collection exactly as returned; the bridge does
not expand inheritance. Its equivalence to Shortcuts' direct/all-matching tag
properties remains unverified, so no such equivalence is claimed.

English names come from vendor documentation and are checked for uniqueness
among the native lists, including an exact-case six-name check. Native list IDs
are returned as observed but not hardcoded as undocumented language-independent
selectors. Other locales fail SCOPE_UNAVAILABLE with guidance; project/area/tag
ID operations remain independent of built-in names. No language preference was
changed. URL search is not used as a record query. No additional backend was added.

## API and implementation

Two new tools bring discovery to thirteen, schema `tranche11.0`, package 0.1.0:

- `things_list_collections(kind, page_size=25, cursor?)`, kind builtin/project/area/tag.
- `things_query_tasks(scope, filters?, page_size=25, include_notes=false, cursor?)`.
  Scope is exactly kind+id; builtin ID is a documented canonical name, project/
  area ID is stable. Filters are title_contains, status, tags_all, deadline_from
  and deadline_through. The last two endpoints are inclusive local dates.

Full semantics and synthetic example arguments are in [workspace reads](workspace-reads.md).
Schemas reject unknown arguments. IDs remain explicit; names are never resolved
to the first matching container. Task results require typed collection membership,
accepted task class and explicit project exclusion, including wrapper-class cases.
Project/area child reads additionally require exact-ID active application to-do
membership before reading fields; they do not silently include logged-only or
trashed children. Only the explicit built-in Logbook scope reads Logbook.

The separate fixed workspace AppleScript accepts JSON over stdin and contains
no mutation or reveal dispatch. Bulk reads request individual summary properties,
never properties records or notes. Notes opt-in reads only selected page IDs and
checks the summaries again. Original full-state task/handoff reads are untouched.
Known absence is null, notes not requested are absent plus notes_state, unsupported
fields are listed as limitations, and inaccessible required properties return
PROPERTY_UNAVAILABLE. Missing modification dates were observed live and are
retained as known absence privately, not converted to zero or an invented date.

All original eleven tool definitions, including input schemas and annotations,
were compared with baseline and were identical. Existing default limits, title
search semantics, detail output, creation, handoff comparison/lifecycle and the
RECURRENCE_UNSAFE block remain unchanged. Pagination owns separate state and lock.
Runtime diagnostics describe implemented reads and explicitly say backend
availability is not probed by server_info; app detection alone is not permission
or scope verification. No task data or personal paths were added to diagnostics.

## Pagination contract and costs

A walk fixes validated request, ordering, initial digest and five-minute deadline.
Ordering is stable ID ascending. Each page rescans the bounded source, validates
all summary records, filters before slicing and compares a digest across the whole
scope. Changed IDs, supported fields, relationships or present modification stamps
produce COLLECTION_CHANGED and invalidate the walk. Sequential bulk reads also
recheck native IDs/order and modification dates. Single-use positions rotate on
success; replay fails instead of silently advancing again. Different arguments,
malformed handles, expiry/unavailability and another process namespace produce
distinct structured errors. Process replacement loses all pagination state.

Limits are 25 default/100 maximum page size, 500 candidates per scope, two megabytes
of validated summaries, four megabytes of process output, eight active walks,
300 monotonic seconds from the first request, and 20,000 note characters per task.
State holds bounded requests, digest, offset and expiry, not task records. There
is no persistent cache, export or index. Over-cap scans return an explicit error,
not has_more without a path. A filtered query on an over-cap scope also fails;
it must select a smaller scope. Filters never consume pagination offsets before
matching, as verified by complete synthetic walks larger than 100.

This is not an atomic Things snapshot. The source is reread between pages; the
same digest is an observation, not a database transaction. Transient edits,
coarse/absent modification stamps, edits after the final check, and unsupported
fields remain limits. Unfetched note changes rely on a present updated stamp.
See the operational contract for response loss and retry behavior. Slow below-cap
scopes can fail the retained 15-second Apple Event/20-second subprocess timeout.
No automatic retries are introduced. Explicit page notes use up to three scans/
transport calls (summary, page notes, summary).

Observed successful production scans before the final check: Today eight summaries
in about 0.8 seconds without notes; Anytime 89 in about 2.1 seconds; Upcoming 143
in about 3.0 seconds; Logbook 316 in about 6.0 seconds. The explicit two-task Today
notes projection took about 2.3 seconds. One selected project returned two from
12 validated summaries in about 3.6 seconds after explicit active-membership guards. Counts/timings are bounded observations, not performance
guarantees. Candidate scans read summaries across the chosen scope even when
only two records are returned; unrelated notes are not materialized.

Development probes initially found a reserved AppleScript variable collision,
missing modification dates and per-item property-read timeouts. Those failures
were corrected before the passing live run; batching reduced native event work.
The checker also hit the deliberately bounded cursor capacity when leaving many
walks unfinished; its explicit notes check now shares the Today walk rather than
opening an unnecessary additional walk. No cap was raised to make the check pass.

## Verification

Baseline: 129 tests passed. Final full discovery: **150 tests passed** (including
20 workspace tests and one added protocol test; focused subsets are not added to
the total). Tests cover collection/scopes, empty/populated records, duplicate
names/IDs, parent conflicts, project-wrapper exclusions, exact filters, date
boundaries, Unicode/escaping, summary projection, missing stamps, invalid optional
properties, 205-task/filtered walks, single-use cursors, binding/expiry/restart,
capacity/byte/scan limits, concurrent changes, locale rejection, operational error
sanitization and counts-only checker behavior. Existing safety/handoff/creation/
Logbook tests were retained. Clock-driven expiry is synthetic; no live five-minute
wait or destructive concurrency setup was performed.

Passed commands:

```sh
uv sync --frozen --check
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -v
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --live
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --live
.venv/bin/python -m compileall -q src tests scripts
.venv/bin/python scripts/check_docs.py
sh -n scripts/run_mcp.sh
git diff --check
```

Both fixed AppleScripts were separately compiled with osacompile into temporary
outputs. No formatter/linter/type-check command exists to run. Actions was updated
to include the synthetic workspace checker; remote Actions execution was not
requested or verified. Checkers print no task content, stable IDs, notes or cursors.
No task library was dumped to the agent transcript.

Fresh production stdio MCP verified all thirteen schemas, repeated identity,
tranche11.0, writes disabled, no initial disk drift, all four discovery kinds,
six built-in scopes, one selected project, continuation, title/status filters and
explicit page notes. The installed area collection is empty: positive area
membership is skipped, not fabricated. The bounded filter candidate had neither
tags nor deadline: positive tag/deadline cases remain synthetic. Logged-project
discovery, non-English installation behavior, inherited-tag equivalence, live
concurrent mutation, and arbitrary cross-client routing remain unverified.

The actual registered connection was checked separately after implementation:
it retained its prior instance and tranche09.1, reported writes disabled and
source drift true, with zero active handoffs. Its discovery still exposes the
original eleven tools. **Reconnect is required.** Standalone MCP passes do not
establish that this stale registered connection supports the new API. Registration
was not changed and no extra Codex instance was launched.

## Changed files and next step

Across baseline plus working tree: workspace.py, workspace.applescript, model.py, adapter.py,
service.py, tools.py, transport.py, diagnostics.py; check_workspace.py and
check_mcp.py; workspace_fixture.py, test_workspace.py, fake_server.py,
test_protocol.py, test_diagnostics.py; README.txt, operations.md, manual-handoff.md,
workspace-reads.md, this report, the historical tranche-10 addendum and offline.yml.
No existing integration was removed or made a dependency of the MCP.

No Things mutation, UI reveal, persistent configuration change, database/Cloud
credential access, Telegram request, additional Codex instance, background service,
agent commit or push occurred in this tranche. Fresh bounded MCP test processes
were permitted and closed after their checks.

After reconnect, dogfood with:

> Confirm thirteen tools, tranche11.0, stable repeated runtime identity and writes
> disabled. Discover two projects, query two tasks from one returned project ID,
> then use next_cursor once with identical arguments. Report counts only; no edits.

The smallest next implementation step is an explicitly tested additional locale
mapping for built-in lists, retaining fail-closed resolution. Separately, Tranche
12 needs a decision on any requested write operations before implementation:
platform AppleScript/URL/Shortcuts mechanisms exist for common edits, placement,
creation and completion; same-ID read-back can check supported exposed fields.
Things does not supply a verified atomic compare-and-set or general recurrence
classifier here. Global opt-in, recurrence block and one-dispatch handling are
project policy. Human approval does not prove recurrence, prevent concurrent
Cloud/app changes or establish exactly-once outcomes. No write-policy change is
proposed as part of this read tranche; another backend is only a later proposal
if verified read semantics require it.

## User-attributed registered-client acceptance

In the subsequent Tranche 12 request, the user reported Tranche 11
registered-client project discovery and two-page project browsing passed.
The preceding acceptance conversation recorded thirteen tools, `tranche11.0`,
stable repeated runtime identity, writes disabled, two projects discovered,
two tasks on each of two pages, one cursor continuation, notes excluded,
zero duplicate IDs and further continuation available. This is an attributed
registered-client result, distinct from fresh-process checks. Startup disk
hash evidence did not establish loaded-code equivalence. No private identifiers,
titles or cursor values are published here.
