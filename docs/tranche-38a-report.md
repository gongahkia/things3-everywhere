# Tranche 38A — per-task recurrence and migration planning

**Read-only planning is implemented; selective automatic movement remains
blocked.** Current supported native interfaces cannot positively establish
non-recurrence for an individual task or its parent project. No production write
guard or existing task model default was changed. This report does not authorize
Tranche 38B movement, task creation or project deletion.

## Native research

Inspected Things **3.24.1**, build **32401504**, installed public AppleScript
dictionary SHA-256
`1b6752334207f68cdcb7e71dfc34a21407095bd239afe5df6b3cdd8e2c70cde0`.
There are no recurrence/repeat/template, heading or checklist terms. Project
inherits from to-do; ordinary class identity cannot establish non-recurrence.
The dictionary contains explicitly private experimental JSON properties; none
was requested. No private database or experimental interface was accessed.
A task-free public `exists list "Repeating"` lookup returned false. This is an
interface availability observation, not evidence that any task is non-repeating.

Official [AppleScript documentation](https://culturedcode.com/things/support/articles/4562654/)
documents task/project/Area identity and parent movement but no recurrence getter;
it explicitly describes incomplete feature coverage. The
[URL scheme](https://culturedcode.com/things/support/articles/2803573/)
offers creation/update commands, not a readback recurrence classifier. The
[Shortcuts documentation](https://culturedcode.com/things/support/articles/9596775/)
was reviewed for interface coverage only; no Shortcuts dependency or workflow was
introduced. Its separate heading/checklist support does not make those properties
available to this adapter.

The [repeating-item documentation](https://culturedcode.com/things/support/articles/2803564/)
distinguishes templates, generated copies and tasks in repeating projects.
Those are meaningful categories, but current supported automation projections do
not reliably distinguish them. The UI's Repeating list does not supply a verified
native negative classifier. No UI navigation or absence-of-icon heuristic is used.

| Category | Native classification in this tranche |
| --- | --- |
| Ordinary non-repeating task | Unknown; no positive native proof |
| Repeating template | Unknown; no supported rule/template metadata |
| Generated recurring occurrence | Unknown; no supported template association |
| Child of repeating project | Unknown; parent recurrence unavailable |
| Other unestablished recurrence | Unknown, fail closed |

Missing dates, missing metadata, titles, notes, ordinary-looking classes and list
placement are never evidence of non-recurrence. Source-project recurrence is
explicitly unavailable rather than defaulting to false.

## Per-task planning contract

`migration.py` adds an internal, read-only `migration_preview38a.0` contract.
There is **no new MCP tool or descriptor**: public schema remains
**tranche37d.0, 23 tools / 63 descriptors**. Existing preview/creation, manual
handoff and write authorization contracts remain unchanged.

Each item carries exact original task ID, supported active-task identity, observed
direct parent ID, effective recurrence category, task/parent evidence source and
availability, structural limitations, exact proposed destination or unresolved
state, eligible/skipped selection, blocking reasons and
`automatic_movement_permitted=false`. Original parent means the current observed
assignment, not reconstructed historical ownership.

Task and parent evidence must match their exact identities. Positive task
non-recurrence plus positive parent non-recurrence are necessary for recurrence
eligibility. Templates, occurrences and repeating-project members are skipped;
unknown evidence fails closed with `RECURRENCE_UNSAFE`. An independently verified
task is not rejected because a different sibling is repeating or unknown.
Unknown/unsupported structure, non-open tasks/projects and unresolved destinations
also block selection. Even a planning-eligible item grants no movement authority.

Positive categories are exercised using clearly labeled **synthetic internal
observer evidence only**. There is no public argument accepting evidence claims,
no native positive provider, and no link from this planner to a mutation sink.
`Task.recurrence` still defaults to `unknown`; native records still parse as
unknown. Automatic existing-task adapter guards remain unchanged.

## Scoped Quotes preview

Read-only discovery resolved Quotes to one exact existing project ID, then all
reads used that ID. No Quotes Area was discovered. The actual private artifact
contains each original task ID, parent ID, classification, blockers and proposed
unresolved Area; live IDs and task content are not committed into fixtures.

The checked bounded native scope found **40 open ordinary tasks**:

| Count category | Observed count |
| --- | ---: |
| Total discovered in supported scope | 40 |
| Eligible | 0 |
| Positively classified repeating | 0 |
| Unknown recurrence | 40 |
| Other unsupported as primary category | 0 |

Zero positively classified repeating tasks does **not** mean none repeat. All 40
also have structure-unverified and destination-unresolved blockers. Count
categories are disjoint; a task's complete blocking-reason list can contain
multiple reasons. The source project's recurrence is unknown.

The preview scans twice and compares source/destination metadata. Detected scope,
identity, parent or modification changes return an error without partial results
or retry. Reads remain non-atomic: transient changes and changes after the final
observation may escape detection. It reads no task/project notes, returns no task
titles and never requests activation dates or infers scheduling.

Supported-scope completeness is distinct from complete migration inventory.
The native reader caps candidates at **500**, excludes wrappers and requires
active typed membership. Logbook-only/Trash children, headings, checklists and
unexposed repeating objects are not inventoried. Completed/canceled items still
observable in the active scope are counted but unsupported for selection; this
Quotes observation found none. No broad unrelated Logbook scan was performed.
Heading placement, ordering, checklist state, authoritative Start/When and
reminders remain unverified. The complete migration inventory flag stays false.
An over-limit scan returns `incomplete`, null counts and no partial task list,
rather than claiming zero tasks or a complete inventory.

Run the checkout-only read helper with exact IDs:

```sh
.venv/bin/python scripts/preview_migration.py --source-project-id PROJECT_ID --destination-area-id AREA_ID --output /path/to/new-private-preview.json
```

Omit the Area ID to report an unresolved proposed Area; this never resolves a
destination by name or creates one. The helper forces `live_service(read_only=True)`,
creates mode-0600 output, and refuses to overwrite files. It has no execution,
approval, recurrence-assertion or mutation arguments. Its result is a preview,
not an approval capability or a batch write authorization.

## Preservation and future verification

Future movement must preserve the original stable ID and use newly approved exact
per-task operations, fresh evidence and explicit postconditions. Require exact
destination Area membership and no project parent, unchanged full title/notes,
tags, deadline/status and supported dates/content, plus verified checklist,
heading, ordering and scheduling behavior where relevant. This tranche has no
authorization to read notes for such a content baseline. Unknown properties cannot
be advertised as preserved. Recreating tasks cannot establish original-ID
preservation. No implicit deletion of the source project is permitted.

`RECURRENCE_UNSAFE`, `SCHEDULING_UNVERIFIED`, default read-only registration,
individually approved creation's closed production gate, exact-ID guards and all
no-retry/no-fallback/no-compensation policies remain unchanged.

## Verification and readiness

Initial HEAD: `2324cf02d192837339baaebf52a508f5428ea954`. The pre-existing modified
Tranche 37D report was preserved. Actual baseline: **1,164 tests passed in
132.475 seconds**. The new focused suite has **21 passing synthetic tests**,
covering all requested recurrence categories, mixed scopes, identity ambiguity,
changed scope, incomplete inventory, unsupported structure, notes exclusion and
read-only/private-output behavior. Final full suite: **1,185 tests passed, zero
skips**. All **18 established synthetic MCP checkers** passed, including creation,
authorization, callbacks/uncertainty, manual handoffs, recurrence/scheduling,
project summaries, tag usage and privacy/resource regressions. Python compilation,
**12 AppleScript compilations**, frozen environment, documentation, whitespace,
shell/zsh syntax, setup and fresh standalone declaration parity also passed.

The verification run recorded **32 PASS checks** and four deliberate skips:
persistent-registration fixture, active registered declaration capture, generic
live reads and new creation receipts. Scoped Quotes reads were performed
separately as described above. The existing verification helper retains its
historical 37D report label; this invocation tested the 38A working tree with
unchanged `tranche37d.0` public declarations. No fresh registered acceptance is
claimed for this checkout-only planner.

A temporary sdist/wheel build and **13 isolated installation checks** passed,
including repeated setup, an empty dependency cache, Unicode/spaces paths and
matching declarations. The new report is included in the sdist; no old archive
was replaced or release published. Dependencies and lock versions are unchanged.
After the documentation packaging inclusion, frozen environment and whitespace
checks were repeated successfully. Verification and installation JSON are local
temporary evidence, not release acceptance.

Persistent registration still reports `THINGS_ALLOW_WRITES=false`; production
approval remains false. Its configuration SHA-256 is unchanged:
`dfc11bfaae1503df94b18499a79c580eef053eab1e3e7e7336b840c46524f302`.
HEAD remained at the initial revision. No guard/model/native transport change was
made; the pre-existing Tranche 37D report edits remain untouched by this tranche.

**Tranche 38B automatic selective movement cannot safely proceed.** Required
blockers are a supported positive task/parent recurrence classifier, verified
structure/content-preservation scope, a complete-enough agreed inventory, an
existing exact destination and separately authorized movement/verification.
Per-task planning avoids coupling unrelated recurrence decisions, but cannot
invent the missing public evidence. No Things mutation, UI navigation, registration
change, new dependency, commit, push or publication is part of this tranche.
