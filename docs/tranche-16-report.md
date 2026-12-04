# Tranche 16 — bounded, scoped notes search

Date: 2026-11-16. Registered Tranche 16 acceptance subsequently passed in the
refreshed Codex process; see the addendum below. The original development evidence
and stale-client observations are retained as history. No Things data was modified.

## Registered acceptance addendum

The actual registered MCP returned exactly `tranche16.0`, thirteen discoverable
tools, disabled writes and the same instance identity across two information
calls. Builtin/project/area/tag discovery passed (six/seven/zero/five records).
The schema exposed `filters.notes_contains`.

The original Upcoming control was unavailable. The user authorized replacing it
with an earlier project-creation control, which the exact title prefilter did not
find among twelve current project tasks. This is fixture unavailability, not a
search failure. A bounded three-task notes projection in that project identified
an alternative existing task. A separate registered `things_get_task` read
confirmed its exact ID and notes before any notes-search query established the
expected phrase. No private contents are reproduced here.

Registered queries combining that task's title and independently observed notes
phrase returned exactly its ID; the supplied negative marker returned zero.
Both searches scanned twelve summaries and searched one title-filtered candidate
(247 UTF-8 bytes), with complete coverage. Default projection omitted notes;
explicit projection returned only that one matching page and exactly the
independently observed notes. Count, terminal cursor and coverage metadata agreed.
These are bounded non-atomic observations. They establish replacement project
acceptance, not a reproduction of the original Upcoming control or live multi-page
notes continuation. No mutations or persistent configuration changes occurred.


## Baseline and preserved work

Original checkout: `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`,
branch `main`, clean at `9a804cc` (`newcapturingthings`). The baseline full suite
passed **278 tests**. Applicable instructions and the three Tranche 15 documents,
including the roadmap's exact Tranche 16 contract, were reviewed before changes.
Historical reports and receipts are retained. The isolated Tranche 14.3 worktree
was not opened, modified, merged or retested; its 312-test result is not this
checkout's baseline.

## Contract and algorithm

The existing `things_query_tasks` adds optional `filters.notes_contains`: a
nonblank, valid Unicode string of 1–500 code points, without NUL. Matching uses
case-sensitive Python substring comparison, without normalization, regex or fuzzy
matching. Other filters AND with it. Existing callers and legacy `things_search`
retain their contracts. No public tool was added; capability schema advances to
`tranche16.0`, still thirteen tools and package version 0.1.0.

1. Resolve exactly one existing typed scope: Inbox, Today, Anytime, Upcoming,
   Someday, explicit Logbook, project ID or direct area ID. No implicit history,
   Trash, nested-area expansion or cross-scope search.
2. Scan at most 500 candidates using the existing summary reader. Apply title,
   status, observed tags and inclusive deadline filters first.
3. Reject more than 100 remaining candidates **before** requesting notes.
4. Read only those candidates' notes through the guarded AppleScript reader;
   enforce 20,000 Unicode code points each and 512 KiB aggregate UTF-8 text.
5. Require the exact requested ID set and valid note values. Check summary
   membership again after notes retrieval. Failed/missing reads are errors.
6. Filter the complete candidate notes set, then paginate matches in existing
   stable-ID order. Reuse the transient notes read for explicit page projection.

Scope overflow returns `SNAPSHOT_LIMIT`, candidate/text/response overflow
`NOTES_SEARCH_LIMIT`, and the native per-note bound `PROPERTY_LIMIT`, with no
partial successful result. Narrowing the scope or summary filters is the recovery
path. Existing timeout, permission, identity and membership errors remain errors.

AppleScript enforces the UTF-8 budget before JSON serialization; Python validates
it again. The worst possible JSON expansion of 524,288 UTF-8 bytes is 3,145,728
ASCII bytes plus bounded record framing, below the existing 4,000,000-byte
transport limit. A synthetic worst-case escaping regression verifies this bound.
Chunking and increased global limits are unnecessary. Notes search requires at
most three bounded transport calls per page: summary, candidate notes, summary.
No eligible candidates means no notes call. Existing 15-second Apple Event and
20-second subprocess bounds remain unchanged, with no retries.

## Privacy, coverage and continuation

Search does not imply notes projection. The default returns matching summaries
without notes or excerpts. `include_notes=true` returns notes only for matching
tasks on that output page. Candidate notes are transient process memory, absent
from logs, diagnostics, cursor state and files.

Existing scan/match/page counts are retained. Search adds `notes_search` with
`summary_candidates`, `searched_count`, `utf8_bytes`, `complete` and fixed
candidate/character/byte limits. `notes_state` describes output projection;
`notes_search` describes internal coverage. Success reports complete coverage of
the bounded, summary-filtered candidates in the selected scope, not global data.
Errors return no page, misleading zero count or partial matching set.

Cursors retain five-minute expiry, eight walks, request binding and single-use
successful continuation. The request also binds search budgets. A combined
summary/content digest includes **all** eligible candidate notes, including
nonmatches. Continuation re-reads and compares them even without modification
stamps. Detected note-only changes, summary changes and membership inconsistencies
invalidate the walk. Interrupted/failed candidate retrieval retires an attempted
search continuation. No raw task notes are stored in pagination state.

This remains a sequential, non-atomic public-interface read. Transient edits
reverted between observations and edits after the final read can escape detection.
No consistency or locking guarantee is asserted. Notes outside the summary
prefilters are not fetched or hashed; changes to those notes alone cannot alter
this search's membership.

## Verification

- Baseline: **278 tests passed**.
- Full suite after implementation: **304 tests passed**, including 26 new focused
  notes-search tests; focused runs are not counted again.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake`: PASS,
  thirteen tools, stable instance, schema `tranche16.0`, writes disabled.
- `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake`:
  PASS, including two-page notes filtering, default privacy, explicit matched-page
  projection, negative search and candidate-limit errors over SDK stdio.
- `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts`: PASS.
- `/usr/bin/osacompile` for `things.applescript`, `workspace.applescript` and
  `open_add_url.applescript`, into temporary files: PASS; no application script
  was executed by compilation.
- `.venv/bin/python scripts/check_docs.py`: PASS.
- `/bin/sh -n scripts/run_mcp.sh`, `/bin/zsh -n scripts/run_mcp.sh` and
  `git diff --check`: PASS.

Regressions cover matching beyond the first output page, Unicode/newlines/special
characters/case, combined filters, all scopes, direct-area exclusion, exact match
counts, privacy and cursor contents, no unnecessary note reads, 100-candidate
boundaries, scope cap, 20k character limits, exact UTF-8 budget boundaries including
multibyte text, malformed/missing/duplicate/unexpected notes, denied permissions,
timeouts, oversized responses, note-only changes without timestamps, changed
membership during retrieval, incompatible/reused/restarted/expired cursors,
interruptions and capacity. Existing identity, `tstk`/`tslt`, project exclusion,
creation, manual handoff and `RECURRENCE_UNSAFE` tests remain in the full suite.
A SQLite-connect spy and mutation-method spies reject forbidden dispatch.

## Live read-only acceptance

Fresh production MCP workspace checks pass: thirteen current-schema tools; all
six built-in scopes; collection discovery; an existing project with 12 tasks;
summary filters and final-page metadata. Counts at inspection: Inbox 0, Today 0,
Anytime 81, Upcoming 143, Someday 0, Logbook 341; seven projects and five tags.
The supported interface returned zero areas, so live area queries were skipped.
The checker's Today page-notes check has no positive records and does not establish
positive notes retrieval. No private IDs, titles, phrases or notes are published.

The previously approved project control was unavailable in its selected project;
the screenshot's earlier Today control was also unavailable or ambiguous there.
A current user-recognized control was requested without requiring task creation.
The screenshot's known notes example was subsequently found in the **explicitly
selected Upcoming scope**, without changing any task. Through the fresh production
MCP, 143 task summaries were scanned, the title prefilter left one eligible note,
and the known phrase matched once. A case-changed negative phrase matched zero.
Combined title/notes/status filters passed; the control had no tags or deadline,
so positive tag/deadline combinations remain synthetic. The default omitted
notes, while explicit projection returned only the one matched-page task's notes.
Coverage and terminal-page counts/cursor metadata agreed. A user-supplied known
phrase was used, not a phrase invented from arbitrary retrieved content.

Live positive project notes search remains incomplete because its historical
control was unavailable. Multi-page notes continuation was not exercised live:
only one recognized matching control was available. Project/area search semantics,
multiple matching pages and note-change invalidation are covered synthetically;
that does not substitute for separate live observations.

## Registered-client acceptance

The actual registered client still reports `tranche12.6`, thirteen tools, writes
disabled and source drift. Two information calls return the same instance ID.
Its actual query schema lacks `notes_contains`; it has **not** loaded this change.
The fresh production SDK server reports `tranche16.0` and exposes the filter, but
that is a different process and does not establish registered-client acceptance.
Persistent registration is unchanged: the configured command is this checkout's
`.venv/bin/things3-everywhere-mcp`, with no arguments. No available tool reconnects
the active client.

Finish outstanding manual handoffs, exit the current CLI with `/quit`, then run:

```sh
cd /Users/gongahkia/Desktop/coding/projects/things3-everywhere
THINGS_ALLOW_WRITES=false codex --no-daemon
```

The installed CLI help and [official command reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli)
confirm `--no-daemon` and `/quit`. In the fresh client, use `/mcp` to inspect the
connection, then actual MCP calls to verify thirteen tools, `tranche16.0`, writes
disabled, matching identity across two info calls and the filter in the registered
schema. Run the known-control notes queries through that connection. This is a
local restart, not a change to registration or persistent write settings.

## Files and stop boundary

- `workspace.py`: bounded candidate search, coverage, content digests and pagination.
- `adapter.py`, `model.py`, `transport.py`, `workspace.applescript`: optional internal
  byte budget, guarded notes retrieval and native size enforcement.
- `tools.py`, `diagnostics.py`: existing query schema/description and versioned capabilities.
- `tests/test_notes_search.py`, `tests/workspace_fixture.py`, `tests/fake_server.py`,
  `tests/test_protocol.py`: synthetic regressions, fixtures and schema reload test.
- `scripts/check_mcp.py`, `scripts/check_workspace.py`: structured limit recognition
  and real SDK synthetic notes-search checks.
- `README.txt`, `docs/workspace-reads.md`, `docs/operations.md`, `docs/mac-setup.md`,
  `docs/tranche-15-capability-audit.md`, `docs/tranche-15-roadmap.md`, this report:
  current contract, capability state and acceptance guidance.

No Things task was created, edited, completed, moved or deleted. No live private
database was accessed. No live database,
authorization token, persistent configuration, write permission, recurrence guard,
isolated worktree or historical receipt was changed. No commit, push, merge, reset,
clean or persistent service was performed. Automatic existing-task execution still
fails closed under `RECURRENCE_UNSAFE`; creation and manual handoffs are unchanged.

Tranche 16 is **source-ready, registered-client acceptance incomplete**. Finish
registered-client acceptance using the known notes control first. The next
implementation tranche is
**Tranche 17 — typed task/project/area details and parent context**, as specified in
the roadmap; recurrence remains a separate track.
