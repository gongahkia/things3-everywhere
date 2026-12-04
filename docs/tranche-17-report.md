# Tranche 17 — typed collection details and direct task parents

Date: 2026-11-16. Tranche 16 registered acceptance passed before development.
Tranche 17 is source-ready with fresh production SDK read-only acceptance;
registered Tranche 17 acceptance subsequently passed on 2026-11-17; see the
registered acceptance addendum below.
No Things data was modified.

## Baseline and acceptance gate

HEAD: `9a804cc2beaa5a17f64770e8c44a3f888d805756`, branch main. The original
checkout already contained eighteen modified tracked files plus the untracked
Tranche 16 report and notes-search test. Those unpublished changes and historical
receipts were preserved. Baseline: **304 tests passed**. This agent did not change, merge or
inspect the isolated Tranche 14.3 worktree. During final verification HEAD advanced
externally to `58f0aa0e39c2f467efff2b0624c56f9747787e21` (`newcapturingthings`),
which incorporated much of the pre-existing and in-progress source work. This
agent issued no commit command and preserved that history. Final identity handling,
regressions, documentation corrections and this report remain in the working tree.

The actual registered MCP reported exactly `tranche16.0`, thirteen tools, writes
disabled and stable identity across two information calls. All collection kinds
read successfully. The original Upcoming notes-control evidence was unavailable;
the user's replacement historical project task was also absent from the twelve
current project task summaries. No claim is made about whether it was moved,
completed or deleted. The user authorized an alternative bounded existing-data
control: three project tasks' page notes were inspected, then one task's ID and
notes were independently confirmed through the registered task detail reader.
Positive/negative notes queries with its title prefilter passed; default output
omitted notes and explicit projection returned exactly the independently read
matching task notes. Each searched one candidate (247 UTF-8 bytes) after twelve
summaries, with complete coverage and consistent counts. This is replacement
project-scope acceptance, not reproduction of the original Upcoming control.
See the [Tranche 16 addendum](tranche-16-report.md#registered-acceptance-addendum).
No private titles, IDs, phrases or note contents are published in these reports.

## Contract and dictionary evidence

New tool: `things_get_collection`. Input object requires `kind` (`project` or
`area`) and stable `id`; `include_notes` is an optional boolean, default false.
Unknown arguments are rejected. Output: `{"collection": {...}}`.

Project data: `kind`, `id`, `name`, `status`, nullable direct `area_id`, nullable
local-date `deadline`, observed `tags`, and `notes` only when explicitly requested.
Area data: `kind`, `id`, `name`, observed `tags`. No fabricated area status,
notes, deadline or parent. The installed official sdef was inspected using
`/usr/bin/sdef`: project (`tspt`) inherits to do (`tstk`), area (`tsaa`) inherits
list (`tsls`). ID/name, project status/notes/due date/area and tag elements are
documented. Area collapsed state is documented but intentionally omitted as UI
state; scheduling/lifecycle dates, headings and recurrence are not added.

Both records add `membership`, `field_availability`, `tags_semantics` and
`consistency`. Field values that are present as null, empty string or empty list
are fetched empty values. Notes availability is `available`, `not_requested` or
`unsupported`; areas additionally mark status/deadline/area_id unsupported.
Temporarily unavailable requested public properties fail the entire call with
`PROPERTY_UNAVAILABLE`, not a success with an invented empty value. Permission,
timeout, missing identity, conflicting identity and malformed response retain
separate sanitized errors. Unsupported area notes remain omitted even on opt-in.
Tags represent the observed AppleScript collection; direct/inherited origin is
unestablished. No inheritance expansion or title-based relationship inference.

`things_get_task(id)` keeps its default response shape and existing notes default.
Optional `include_parent=true` adds sibling `parent_context` with `project_id`
and `area_id`. A project parent means null direct area; only tasks without a
project have their area property read. Both null means no direct parent. No
parent names, notes, project details or child tasks are fetched. Project-to-area
ancestry is available by a separate explicit collection read.

## Identity, bounds and safety

Collection lookup reuses the existing typed scoped-container resolver without
workspace's child-task scan/count. It selects only the requested ID in application
projects or areas, requires one typed match and exact returned ID/class, rejects
wrong-kind references and never substitutes a same-name object. Logged-only
collections are not introduced; completed projects still present in application
projects remain readable. A project wrapped as selected to do is excluded from
task details using the existing handoff membership guard.

Task details now apply exact ordinary-task membership guards (`tstk` and `tslt`,
explicit project exclusion, duplicate rejection) across active and Logbook reads.
Overlap must agree in fetched task content and requested direct parent context.
The existing creation/manual-handoff/recurrence guard code and eligibility policy
are retained; no write operation or UI reveal is dispatched by detail reads.

Bounds: names 500 characters, at most 100 tags of 500 characters, requested notes
20,000 characters, native UTF-8 JSON detail and Python ASCII-escaped JSON detail
independently capped at 200,000 bytes. Native UTF-16 string bounds conservatively
count non-BMP characters. The existing 4 MB transport, 15-second Apple Event and
20-second process limits remain. Oversize native fields return `PROPERTY_LIMIT`;
invalid/oversize mocked adapter records return sanitized `INVALID_RESPONSE`.
No partial success, raw source, SQL or private content in diagnostics/errors.
No notes reads for default project details, area notes, child enumeration, private
database access, persistent cache or background indexing.

These are sequential, bounded, non-atomic observations. They do not lock Things
or guarantee consistency against concurrent edits. Existing workspace pagination
and detected-change checks are unchanged.

## Verification

- Baseline: **304 passed**.
- Final full suite: **329 passed**, including 25 new detail regressions. Focused
  and intermediate full runs are not added to that count.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake`: PASS,
  fourteen tools, stable instance, disabled writes, `tranche17.0`.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake`:
  PASS, including typed project/area details, notes opt-in, task parents, project
  rejection through task getter and existing notes search/pagination behavior.
- The same workspace checker with `--live`: PASS in a fresh production SDK MCP
  process. Area details remain explicitly INCOMPLETE because zero areas exist.
- `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts`: PASS.
- `/usr/bin/osacompile` on all three production AppleScripts: PASS.
- `.venv/bin/python scripts/check_docs.py`: PASS.
- `/bin/sh -n scripts/run_mcp.sh`, `/bin/zsh -n scripts/run_mcp.sh` and
  `git diff --check`: PASS.

The first intermediate full run failed two assertions expecting thirteen tools;
those assertions now require fourteen. The first broader live run passed project
details but exposed a task-parent native error: `parent` is a reserved AppleScript
property, not a usable local dictionary name. Renaming it to `parentContext`
resolved the observed error; a pure Foundation regression exercises the actual
parent handler with synthetic public-property values. The repeated live checker
passed. After final missing-identity handling, targeted source reads also passed
ordinary-task parents, absent-task NOT_FOUND, typed project and project-to-task
rejection. No tests were weakened to hide either failure.

Coverage includes exact typed identities, wrong/missing IDs, duplicate membership,
project wrappers, both task class codes, active/Logbook membership, project
status/deadline/notes/parent area, empty versus unavailable properties, unsupported
area fields, tag semantics/bounds, direct task context, no inherited-area confusion,
no child enumeration, opt-in notes, private error suppression, response budgets
and malformed records. Pure native guard probes and mocked transport/SDK fixtures
make no Things mutations. Existing notes-search, workspace pagination, creation,
manual handoff and recurrence tests remain in the full suite.

## Live read-only observations and remaining acceptance

The existing project recognized by registered workspace discovery was selected
again by the fresh production checker. Its exact typed ID, name, status and direct
area matched collection discovery; notes were absent by default and a string only
on explicit opt-in. Default/projected non-notes fields agreed. The task reader
rejected that project with `ITEM_KIND_UNSUPPORTED`. Project task queries still
returned a bounded page of two from twelve tasks.

One previously independently read ordinary project task also returned its exact
direct project ID and null direct area through the new source reader. The broader
SDK workspace checker separately passed an ordinary-task parent comparison with
the workspace summary. Six built-in scopes and workspace continuation passed.
Seven projects/five tags/zero areas were observed. Project area/deadline values
were empty on the selected live control; positive parent-area, deadline and tags
remain synthetic. Live area acceptance is incomplete; synthetic area acceptance
passed. Empty Today means that checker's Today notes result is not positive
projection evidence; explicit project projection supplies positive retrieval.
Live multi-page notes-search continuation remains historical incomplete coverage.

The registered process was not reconnected or reconfigured. It remains
`tranche16.0` with thirteen tools and disabled writes; standalone SDK discovery of
fourteen `tranche17.0` tools does not establish registered Tranche 17 acceptance.
A fresh registered Codex session must verify the new inventory/schema and typed
calls before claiming that acceptance. Source readiness is separate from that
client release gate and conditional live area acceptance.

## Files and stop boundary

This tranche modifies:

- `src/things3_everywhere/details.py` (new), `adapter.py`, `model.py`, `service.py`,
  `transport.py`, `things.applescript`, `tools.py`, `diagnostics.py`.
- `tests/test_details.py` (new), `test_protocol.py`, `test_workspace.py`,
  `fake_server.py`; `scripts/check_mcp.py`, `scripts/check_workspace.py`.
- `README.txt`, `docs/workspace-reads.md`, `docs/operations.md`,
  `docs/tranche-15-capability-audit.md`, `docs/tranche-15-roadmap.md`,
  `docs/tranche-16-report.md`, this new report.

Pre-existing Tranche 16 edits to other files remain preserved. Package version
stays 0.1.0; capability schema deliberately advances to `tranche17.0`.
No Things items, authorization tokens, write settings, persistent registration,
private database, historical receipts or isolated recurrence worktree were changed.
This agent performed no commit, push, pull, reset, clean or merge. No additional tranche was started.
Recommended next: registered Tranche 17 acceptance, then **Tranche 18 — explicit
Logbook lifecycle date queries**, independently of recurrence work.

## Registered acceptance addendum — 2026-11-17

Before any Tranche 18 edits, the actual registered MCP exposed exactly
`tranche17.0`, fourteen tools, disabled writes and stable instance/start identity
across two information calls. Its startup and the clean checkout agreed at
`34905319660a3a2430d0be68bea5476a43ac6bfe`; startup disk drift was false.
The registered schemas include both collection kinds and optional task
`include_parent`. Discovery returned six built-in scopes, seven projects and
zero areas. No persistent registration was changed.

An existing project resolved by exact typed ID. Name/status, absent direct area,
absent deadline and empty observed tags agreed with independent public
AppleScript reads. Default output omitted notes; explicit opt-in returned the
independently confirmed empty notes. Its twelve ordinary task summaries remained
compatible. An independently retrieved ordinary task's direct project agreed
with the scoped summary and native read; direct area was null. Supplying the
project ID to the task getter returned ITEM_KIND_UNSUPPORTED. These results
agree with the earlier production detail checks. No private IDs, names or notes
are published here. Live area acceptance remains INCOMPLETE because no area
exists; none was created. Tranche 18 work proceeded independently.
