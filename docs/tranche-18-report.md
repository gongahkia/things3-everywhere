# Tranche 18 — Logbook lifecycle dates and completed-work reviews

Date: 2026-11-17. Source schema **`tranche18.0`**, fourteen tools, package 0.1.0.
Tranche 18 is source-ready with synthetic and fresh production SDK acceptance.
Registered Tranche 18 acceptance remains pending a fresh Codex client/process.
No Things data was modified. Tranche 19 was not started.

## Registered Tranche 17 acceptance and baseline

The actual registered MCP passed the required pre-implementation gate: exactly
`tranche17.0`, fourteen registered tools, disabled writes, stable instance and
startup identity across two information calls, and no startup disk drift.
Collection discovery returned six built-ins, seven projects and zero areas.
`things_get_collection` has both project/area kinds; `things_get_task` has optional
`include_parent`. Exact typed project details, name/status, absent direct area,
absent deadline, empty observed tags and explicitly requested empty notes agreed
with independent public AppleScript reads. Default project details omitted notes.
Its twelve task summaries remained compatible; ordinary-task direct parents
agreed with a separate registered detail call and native read. Project-as-task
lookup rejected the target. These agree with the previously accepted production
checks. See the [Tranche 17 addendum](tranche-17-report.md#registered-acceptance-addendum--2026-11-17).
No live area exists, so positive area acceptance remains INCOMPLETE.

Repository: `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`.
Branch `main`, HEAD `34905319660a3a2430d0be68bea5476a43ac6bfe`, initially clean.
The baseline full suite passed **329 tests**. The checkout runtime is
`.venv/bin/python`, Python 3.11.16, MCP 1.28.0, AnyIO 4.15.1 and jsonschema 4.26.0;
these agree with the registered runtime and pinned manifest. The launcher uses
this checkout's Python/bootstrap. Existing manifests, shell launcher, instructions,
Tranche 15 audit/roadmap, Tranche 16/17 reports, workspace reader/cursors, native
transport, typed/exact-ID guards and verification commands were inspected before
implementation. No assumption about older HEADs was used. The isolated Tranche
14.3 worktree was not opened, changed, merged or retested.

## Public-interface semantics

The installed `/usr/bin/sdef /Applications/Things3.app` declares completion date
(`cmpd`), cancellation date (`cncd`), creation date, modification date and
open/completed/canceled status on ordinary to-dos. Projects inherit to-do
properties and must still be excluded from ordinary-task results. Only public
AppleScript properties and collections were used. The
[official Things guide](https://culturedcode.com/things/support/articles/4562654/)
documents lifecycle properties, built-in collections and manual logging; Apple's
[filter reference form](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_reference_forms.html)
documents `whose` predicates. Dictionary declarations alone do not establish
status-dependent availability or historical retention behavior.

Observed completed ordinary tasks expose completion dates with time of day.
One independently read completed item returned the same value for its completion
and cancellation properties. Thus presence of a cancellation property does not
prove cancellation. Status is mandatory and authoritative for the query's
completed/canceled classification. The open control returned missing value for
both dates. No canceled task exists in the inspected Logbook, so canceled-positive
live date behavior is **I cannot verify this**; status/property agreement and
missing dates are covered synthetically. Behavior after real reopen/cancel/complete
transitions remains unknown because no mutations were authorized.

Creation dates, modification dates, deadlines, scheduling dates and list position
are never used as completion/cancellation substitutes. The dates are observed
current properties, potentially edited in Things, rather than immutable event
history. Only the applicable lifecycle property is exposed for the current status.

Completed items can await logging; the official guide describes manual logging
and `log completed now`. The application `to dos` collection supports separate
completed-status inspection, which found zero active completed items here. This
query deliberately preserves the explicitly selected **Logbook-only** scope;
it does not union active lists or claim complete cross-list historical coverage.
No logging command was dispatched.

The bounded live inspection of all 347 Logbook candidates found zero project and
zero area references. Public current parent properties can be matched by exact ID,
but original historical assignment and reliable parent retention across logging
cannot be established from these samples. Missing parents are not evidence of
originally unassigned tasks. Positive historical project/direct-area live controls
remain INCOMPLETE. Exact observed relationship filters have synthetic coverage;
original-assignment reconstruction is unsupported.

## Exact query and projection contract

The existing `things_query_tasks` tool accepts this request:

```json
{
  "scope": {"kind": "builtin", "id": "Logbook"},
  "filters": {
    "status": "completed",
    "completed_from": "2026-11-09",
    "completed_before": "2026-11-17"
  },
  "page_size": 25
}
```

New arguments, all restricted to explicit Logbook:

- `filters.completed_from` and `filters.completed_before`: paired valid local
  `YYYY-MM-DD` bounds; explicit `status="completed"` required.
- `filters.canceled_from` and `filters.canceled_before`: corresponding paired
  bounds; explicit `status="canceled"` required.
- `include_lifecycle_dates`: boolean default false. Requests both lifecycle
  properties; exposes the status-applicable date only. A date window automatically
  requests/exposes its own lifecycle date without this flag.
- `filters.project_id`: exact observed project relationship.
- `filters.direct_area_id`: exact observed area relationship with no project
  parent. No inherited/project-to-area expansion.

Windows use `from <= date < before`, with `from < before`. Each local midnight is
constructed independently with Foundation's Gregorian calendar; no fixed day
length is assumed. Relative week/month expressions are resolved by the caller
into explicit dates. Output `completion_date`/`cancellation_date` is date-only;
internal observations retain time and UTC offset for cursor comparison.

Missing bound/status, invalid calendar dates, equal/reversed ranges, mixed
completion/cancellation windows, project plus direct-area filters, timestamps as
bounds and non-Logbook scopes fail before app access. Existing filters combine
with AND and retain their previous semantics. Parent filters/projection without
a date window use the original whole-scope cap. Existing requests retain their
legacy output; Today/Inbox/search and task-detail contracts remain unchanged.

`field_availability` records `available`, `missing`, `not_requested` or
`not_applicable`. An applicable missing observation is null and does not match a
window. Other-status/unrequested date keys are omitted. An unsupported dictionary
returns `UNSUPPORTED_INTERFACE`; failed supported property reads return
`PROPERTY_UNAVAILABLE`. Invalid data, permission denial and timeout have separate
sanitized errors. No failure is converted to an empty successful review. Notes
are omitted/unfetched unless separately authorized by notes search/projection.
See the [complete contract](workspace-reads.md#logbook-lifecycle-dates-tranche-18).

## Bounds, consistency and privacy

Native status/lifecycle `whose` predicates and native count were verified against
existing data. They narrow before materializing candidates and before the
unchanged **500-candidate cap**. Other filters follow that cap. A native date
selection above 500 fails with `SNAPSHOT_LIMIT`, even if later title/parent/notes
filters would return few or zero records. There is no first-500 truncation or
global limit increase. The response's `scanned_count` counts validated ordinary
summary records; the native cap also counts subsequently excluded project wrappers.

Existing 2 MB summary and 4 MB transport limits, 15-second Apple Event block and
20-second process timeout remain. Exact-ID notes retrieval within the selected
scope avoids materializing unrelated Logbook history. Notes search keeps its
100-candidate, 20,000-character per-note and 512 KiB aggregate UTF-8 limits after
summary/date filtering, before pagination. No persistent cache/index/service was
introduced; diagnostics contain no task data.

Stable-ID ordering, five-minute expiry, eight active walks, single-use cursors,
request/projection binding and bounded rescans remain. Requested lifecycle
observations, including within-day time/UTC offset changes, participate in the
digest. Native reads recheck IDs, modification dates and requested lifecycle
properties. Notes-sensitive digests still cover all eligible note candidates,
including nonmatches. Detectable changes invalidate continuation; reads remain
non-atomic, so reverted transient changes or edits after the last read can escape
detection. No cursor stores task records or notes.

## Verification

- Baseline full Python suite: **329 passed**.
- Final full Python suite: **361 passed**, including 32 focused lifecycle and
  protocol regressions; focused/intermediate runs are not added to this count.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake`: PASS,
  fourteen tools, stable identity, disabled writes, `tranche18.0`.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake`:
  PASS, including existing notes search, typed details and cursor regressions.
- The workspace check with `--live`: PASS; area detail INCOMPLETE and area-task
  check SKIPPED because no area exists. Its chosen generic filter control had
  no positive deadline/tag, so those optional live positives remain unexercised.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --fake`:
  PASS, completed and canceled windows, adjacent exclusion, pagination, privacy
  and fresh source-schema behavior through actual SDK stdio.
- The lifecycle check with `--live`: PASS for independent existing completion
  date, containing window, adjacent excluded window, notes omission and metadata.
  Six matches from 347 Logbook candidates, three pages of two, stable sorted
  distinct IDs and complete exhaustion. Canceled-positive control INCOMPLETE.
  The adjacent period returned zero matches. No active completed items observed.
- `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts`: PASS.
- `/usr/bin/osacompile` on all three production AppleScripts: PASS.
- `.venv/bin/python scripts/check_docs.py`: PASS.
- `/bin/sh -n scripts/run_mcp.sh`, `/bin/zsh -n scripts/run_mcp.sh` and
  `git diff --check`: PASS.

Synthetic cases cover old creation/recent completion, unrelated deadlines,
completed/canceled/shared date values, missing dates, reopened/unlogged items,
exact/missing/direct/inherited parents, class/project exclusion, duplicate and
mismatched IDs, date/leap/month/year/local timezone boundaries, actual Foundation
23/25-hour DST intervals, 499/500/501 candidates, selective native mock responses
from larger scopes, resource errors, filtering before pagination, lifecycle and
note changes, invalid/expired/reused cursors, no notes by default and no mutation
dispatch. The full suite retains creation previews, manual handoffs and recurrence
guards. No real task was manufactured to satisfy a test.

Intermediate failures were diagnosed without weakening assertions: AppleScript
rejected a reserved `window` local and a duplicated handler during editing;
these were corrected and compilation passed. The initial combined workspace
checker exceeded its eight active walks when lifecycle checks were appended;
lifecycle acceptance was moved into its own fresh SDK checker. A temporary
checker syntax error was caught by compilation and corrected. One exploratory
combined read returned TIMEOUT; the same 16-candidate summary, continuation and
page-notes operations subsequently passed separately in 2.72, 2.81 and 6.78
seconds. Its original cause is unverified; no timeout or cap was raised and no
partial response was accepted. Under-cap calls can still time out.

## Verification commands and outcomes

| Command/check | Final result |
| --- | --- |
| `.venv/bin/python -m unittest discover -s tests -q` | PASS, **361 tests** (329 baseline + 32 new; focused/repeated runs not added). |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake` | PASS, fourteen tools, stable identity, `tranche18.0`, disabled writes. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake` | PASS, legacy workspace, notes search/pagination and typed details. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --live` | PASS in fresh production SDK; area details INCOMPLETE and area tasks SKIPPED because zero areas; live positive tag/deadline controls absent. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --fake` | PASS, completion and cancellation, adjacent exclusions, notes privacy and pagination. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --live` | PASS, independently read completion included, six matches over three pages, adjacent period zero matches, 347 full Logbook candidates; canceled-positive control INCOMPLETE. |
| `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts` | PASS. |
| `/usr/bin/osacompile -o /tmp/things18-*.scpt` on each production script | PASS for `things.applescript`, `workspace.applescript`, `open_add_url.applescript`. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 33 Markdown documents plus configured hygiene checks. |
| `/bin/sh -n scripts/run_mcp.sh` and `/bin/zsh -n scripts/run_mcp.sh` | PASS. |
| `git diff --check` | PASS. |

The live lifecycle checker traversed the complete containing window and adjacent
window, with stable-ID ordering, no duplicate IDs, bounded metadata and omitted
notes. There were zero canceled controls and zero active completed controls;
those positive live cases remain incomplete. Foundation DST checks ran locally
with synthetic calendar values; the Mac's system timezone was not changed.

## Changed files and deployment boundary

Runtime: `workspace.py`, `workspace.applescript`, `adapter.py`, `transport.py`,
`validation.py`, `service.py`, `tools.py`, `diagnostics.py` under
`src/things3_everywhere/`. Tests: new `tests/lifecycle_fixture.py` and
`tests/test_lifecycle.py`, plus `tests/fake_server.py` and
`tests/test_protocol.py`. Verification: new `scripts/check_lifecycle.py`.
Documentation: `README.txt`, `docs/workspace-reads.md`, `docs/operations.md`,
`docs/tranche-15-capability-audit.md`, `docs/tranche-15-roadmap.md`,
`docs/tranche-17-report.md` and this report.

A post-edit call to the actual registered MCP still reports `tranche17.0`, the
same original instance, writes disabled and disk drift true. Thus source and fresh
SDK behavior are verified; **registered Tranche 18 acceptance is not claimed**.
Load the updated schema in a fresh Codex process, then repeat actual registered
lifecycle-window acceptance. No persistent registration or write settings changed.

No Things item was created, edited, completed, canceled, reopened, moved or
deleted. No token retrieval, private database access, recurrence safeguard change,
manual handoff/reveal, persistent service, registration change, commit, push,
pull, reset, clean or merge was performed. Recommended next: registered
Tranche 18 acceptance, then separately scoped **Tranche 19 — capability and
safety descriptors**. Stop here; recurrence remains independent.
