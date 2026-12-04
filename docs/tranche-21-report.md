# Tranche 21 — bounded exact-ID task retrieval

## Registered Tranche 20 acceptance

2026-11-17: **REGISTERED TRANCHE 20 ACCEPTED** before editing source. The actual
Things3 Everywhere tools in this freshly launched Codex session exposed exactly
fourteen definitions and `things_get_task.include_notes`. Two registered
information calls returned exact `tranche20.0`, disabled writes, equal instance
and start identities, and the existing operation descriptors.

One existing ordinary task passed default details, `include_notes=false` and
`include_notes=false,include_parent=true`. Stable IDs and all non-note task fields
were identical; the default included actual string notes and both projections
omitted the notes key. Parent context had the documented two direct-ID fields.
An existing project passed notes-free and explicit-notes details with identical
identity/non-note fields. Bounded Today and project queries succeeded (the latter
returned three entries). No fixture was made. Only read tools were called, with
zero mutation dispatch and unchanged persistent registration/write settings.

Output equality is live projection evidence, not backend non-access proof.
Tranche 20's instrumented source evidence is preserved in its unchanged report;
new batch source instrumentation independently verifies its notes boundary.
The sanitized registered receipt is retained under ignored `.local/tranche21/`.

## Actual baseline and preservation

Initial branch `main`, HEAD `34c6caa8f218d95c8ea504a396228236a6a00163`. The only
initial working-tree change was `docs/tranche-20-report.md`. The manifest, launch
script, README, local instructions, Tranche 15 audit/roadmap, Tranche 20 report,
models, detail/projection handling, service/adapter, fixed read scripts, transport,
typed identity guards, diagnostics, fixtures, tests and CI commands were inspected.
There is no repository Makefile, formatter, linter or separate type-check command.
No dependency installation or new verification framework was introduced.

The actual baseline command was:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

**420 tests passed**, no skips. Before edits, all 109 publishable files were
copied and hashed under ignored `.local/tranche21/baseline/` with a separate hash
manifest. This includes the unpublished Tranche 20 report contents.

HEAD advanced externally during work to
`2d24f9f9b5fa5ece42d1ed45a84d981f34d07d50`. The reflog records a commit named
`newcapturingthings` at 2026-11-17 10:33:31 +0800. No command issued by this agent
created that commit. It captured the initial implementation and pre-existing
report change; later verification corrections/documentation remain in the tree.
No commit was undone/amended. Change accounting below compares the saved baseline,
rather than treating that external commit as the start of this tranche.

SHA-256 checks confirm `pyproject.toml`, `uv.lock` and every Tranche 16–20 report
are byte-identical to their saved pre-edit versions. The existing dependencies,
unpublished report and receipts were preserved. The isolated Tranche 14.3 worktree
was not accessed, changed, retested or merged. No pull/reset/clean/commit/push ran.

## Contract and implementation

The new fifteenth public tool is `things_get_tasks`. All fourteen pre-existing
definitions retain their contracts; a compatibility hash still locks their
schemas/descriptions/annotations after accounting for historical Tranche 20
projection changes. The new input schema is:

```json
{
  "type":"object",
  "properties":{
    "ids":{
      "type":"array","minItems":1,"maxItems":25,"uniqueItems":true,
      "items":{
        "type":"string","pattern":"^[A-Za-z0-9._-]{1,128}$",
        "description":"Stable Things ID from a read tool; never a title."
      }
    },
    "include_notes":{"type":"boolean","default":false},
    "include_parent":{"type":"boolean","default":false}
  },
  "required":["ids"],
  "additionalProperties":false
}
```

Input is validated independently at dispatch, service, adapter and transport
boundaries. One public call produces one internal `get_tasks` request and one
invocation of the existing fixed `things.applescript`, not 25 independent calls.
The script loops sequentially over at most 25 exact IDs, reusing `handoffTasks`,
`requireHandoffKind`, typed membership, `projectedTaskRow` and `taskParent`.
No separate process service, cache, database, index or private API was added.
One script invocation still involves multiple Apple Events.

The result contains `results`, `requested_count`, `found_count` and
`consistency=bounded_non_atomic`. Results have the same order and count as the
requested IDs. Each is `found` with the existing task representation, `not_found`
with `NOT_FOUND`, or `unsupported_kind` with `ITEM_KIND_UNSUPPORTED`. Item errors
use fixed existing `BridgeError.public()` fields, including recovery guidance.
No missing result is silently dropped or replaced by a title search.

Only initial exact-lookup absence and verified wrong kinds are item-local.
Permission/app/interface/process failures, timeouts, unavailable properties,
malformed/incomplete/reordered transport data, identity conflicts, ambiguous
matches, conflicting parents and exceeded budgets invalidate the whole batch.
Batch errors return no partial `results`. Initial absence differs from later
property failure/disappearance (`PROPERTY_UNAVAILABLE`) and incorrect returned
identity (`INVALID_RESPONSE`). A disappearance alone does not establish completion.
The complete [error and output contract](batch-reads.md) documents each boundary.

Every returned ordinary task requires exact stable ID, supported `tstk`/`tslt`
class and typed active/Logbook membership. Project wrappers and areas are excluded.
At most one record per typed collection is allowed. Projected active/Logbook
duplicates fail closed without fetching notes. Explicit full-note duplicates
must have equal complete rows, and equal parents if requested; conflicting
observations abort the batch. Python revalidates exact IDs, row shape, required
properties, count, order, supported kind marker and projection. Unknown recurrence
does not become edit eligibility.

Default batches never evaluate task notes in AppleScript and never return a notes
key or fabricated empty string. Explicit notes preserve empty, Unicode and
multiline content; a failed read is an error. Native aggregate budgeting counts
duplicate note reads as well as unique output. Parent context is optional and
uses only direct project/area IDs within the same operation, without parent notes.
A project child does not acquire its project's area as direct area membership.
Malformed/conflicting parent data fails the whole batch. Historical original
parents are not inferred. Singular `things_get_task` keeps `include_notes=true`.

## Budgets and consistency

The initial limits reuse existing workspace/detail/transport limits without
increasing global limits:

| Resource | Limit |
| --- | --- |
| Request | 1–25 distinct IDs, 128 ASCII characters each; 8,192-byte normalized internal JSON. |
| Records | 25 returned outcomes; at most 50 underlying active/Logbook records. |
| Properties | Title 500 characters; 100 observed tags, each 500 characters. |
| Notes | 20,000 characters per underlying note; 512 KiB aggregate UTF-8 including duplicate reads. |
| Encoded record | 200,000 bytes, checked natively and using ASCII-escaped Python JSON. |
| Aggregate data | 2,000,000 bytes; native accumulation reserves 100 bytes for the envelope, Python validates the public body. |
| Overall MCP result | 4,000,000 serialized UTF-8 bytes including text and structured copies; small JSON-RPC framing is additional. |
| Parent context | Zero helper calls by default; at most 50 when requested. |
| Execution | Existing 15-second Apple Event timeout; 20-second overall script subprocess timeout; preflight/framing are additional. |

Native property-size overruns and notes/encoded-data/result budget overruns produce
`BATCH_LIMIT`, without truncation or partial results. Malformed transport properties
instead produce `INVALID_RESPONSE`. Tests
exercise the exact aggregate UTF-8 boundary, per-task bounds, encoded records,
escaped aggregate output, transport bytes and duplication in the MCP result.
Notes are never persisted in caches, cursors or logs. Diagnostic/checker receipts
contain only sanitized counts, sizes, times and outcomes; CLI `--summary` was
extended to omit batch task/parent contents.

The result is explicitly non-atomic. Tasks/properties may change between events
or devices may sync while collection runs. Exact identities and detected conflicts
are checked, but unchanged output does not prove a single snapshot or detect every
concurrent field change. No mutation, compensation, stale-cache authority or
title recovery occurs. A single property must arrive before its length can be
checked; this implementation does not claim a streaming property read.

## Verification

Final complete suite: **459 tests passed = 420 baseline + 39 new**, no skips.
Focused reruns, subtests, synthetic SDK checker runs and native instrumentation
are included in that suite where applicable, not added again to the test count.
The 39 new tests cover strict inputs, one/25 IDs, ordering/exact identities,
mixed outcomes, wrong kinds/wrappers/classes/membership, active/Logbook duplicates,
notes/parents and source spies, malformed/systemic failures, privacy and budgets.
The existing 420 regressions cover singular/legacy/scoped/history reads, typed
details, operation descriptors, Tranche 20 projections, creation verification,
manual handoffs and unchanged `RECURRENCE_UNSAFE`/mutation boundaries.

An initial focused run found an AppleScript test variable named `parent`, which
is special syntax; the harness variable was renamed. The first full run found
five stale fourteen-tool/`tranche20.0` assertions. They now assert the authorized
fifteen-tool/`tranche21.0` contract; other assertions were retained. The synthetic
SDK comparison also exposed the fixture's known-recurrence versus production's
unknown-recurrence representation; the fake batch now preserves its existing
fixture recurrence values without changing production recurrence behavior.
All failures were resolved before the final passing suite.

| Command/check | Outcome |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS, 459 tests, no skips. |
| `scripts/check_mcp.py --fake` | PASS, fifteen public tools, repeated identity and disabled writes. |
| `scripts/check_batch.py --fake` | PASS, all projection combinations, mixed outcomes and 25-ID SDK batch. |
| `scripts/check_workspace.py --fake` | PASS, scoped reads, details, notes search, filters and continuation. |
| `scripts/check_lifecycle.py --fake` | PASS, completion/cancellation windows and exclusions. |
| `scripts/check_capabilities.py --fake` and `--live` | PASS, fifteen definitions, 48 descriptors, stable identity, disabled writes, no task tool calls. |
| `scripts/check_projections.py --fake` | PASS for available synthetic controls; fake Inbox has no positive control, source/transport tests cover Inbox projections. |
| `scripts/check_batch.py --live` | PASS, three existing open/project/Logbook controls and exact notes/parent comparisons; distinct missing and project-kind outcomes. |
| `scripts/check_workspace.py --live` | PASS for available controls; area details INCOMPLETE, area tasks SKIPPED, no positive tag/deadline filter in selected controls. |
| `scripts/check_lifecycle.py --live` | PASS for completed windows: six matches over three pages, adjacent period empty, 347 Logbook candidates; positive canceled control INCOMPLETE. |
| `scripts/check_projections.py --live` | PASS for Today, title search, task/parents and project; positive Inbox control INCOMPLETE because Inbox is empty. |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS. |
| `/usr/bin/osacompile` on all six production/script AppleScript sources | PASS; compiled outputs remain ignored under `.local/tranche21/`. No mutation script was executed. |
| `sh -n scripts/run_mcp.sh` | PASS. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 39 Markdown files, links/fences/documentation hygiene. |
| `git diff --check`, `git diff --check 34c6caa` and saved-baseline overlay whitespace review | PASS, including new untracked files and the externally captured implementation. |

No formatter/linter/type-check configuration exists for an additional project
command. None was installed. Synthetic fixtures never access Things; read-only
fake adapters fail if any mutation method is entered. Source spies execute
extracted fixed production handlers with synthetic properties and no Things app
clause: notes omitted cause zero accesses, a 25-record explicit batch causes 25
notes accesses, failing notes affect only requested reads, and direct parents
introduce no notes reads. This is source/control-flow evidence, not an independent
live Apple Event trace.

## Live observations

The fresh-source SDK live checker selected three unique IDs through bounded
workspace reads: an open Today task, an existing project task and an existing
completed Logbook task. It compared individual details and a reversed/discovery-
ordered batch under all four flag combinations. Every requested property and
parent context matched, with exact ID/order preservation. It also verified a
clearly nonexistent synthetic ID by singular lookup, then mixed it with a found
task and a project ID: one found, one missing, one unsupported kind, in order.
No real item was created, edited, completed, canceled, moved or deleted.

Final sanitized measurements (three ordinary tasks):

| Notes / parents | Singular MCP calls / body bytes / seconds | Batch MCP calls / body bytes / seconds | MCP result bytes: singular / batch | Returned notes |
| --- | --- | --- | --- | --- |
| Off / off | 3 / 830 / 1.4330 | 1 / 1,081 / 1.0169 | 1,914 / 2,277 | 0 |
| Off / on | 3 / 1,021 / 1.5495 | 1 / 1,272 / 1.1338 | 2,301 / 2,664 | 0 |
| On / off | 3 / 1,392 / 1.5328 | 1 / 1,643 / 1.1004 | 3,050 / 3,413 | 3, 502 UTF-8 bytes total |
| On / on | 3 / 1,583 / 1.6164 | 1 / 1,834 / 1.1501 | 3,437 / 3,800 | 3, 502 UTF-8 bytes total |

The initial run was 1.66–1.75 seconds for singular groups versus 1.07–1.25 seconds
for batches, with the same body sizes. These are individual observations, not a
statistical or scaling claim. Batch metadata added 251 body bytes and 363 serialized
MCP result bytes to these groups. Result bytes include text and structured copies,
excluding JSON-RPC framing.
The reduction is three MCP requests to one and three script subprocesses to one,
verified at the production transport seam. Apple Event counts are not independently
observable in these receipts; multiple events still occur per task. There is no
25-fold speed claim. The 25-ID synthetic SDK batch returned a 4,717-byte body in
0.0014 seconds; two-ID synthetic batches took 0.0007–0.0010 seconds versus
0.0013–0.0022 seconds for singular groups. Synthetic SDK timings are fixture
overhead, not Things speed.

Live discovery exposed no areas; area details are INCOMPLETE and area tasks were
SKIPPED. Direct-area parent positive live acceptance remains incomplete; synthetic
direct-area/absence/conflict tests pass. Positive Inbox notes and canceled-task
controls were unavailable and remain INCOMPLETE. Positive tag/deadline filters
were absent in the selected live controls. Historical original parents are not reconstructed.
A 25-task live batch with large notes was not manufactured or required; synthetic
fixtures cover the maximum and every budget failure. Unavailable or unexercised
positive controls are not represented as passed.

## Files changed and release boundary

Changes relative to the saved pre-edit baseline (32 files, including this report):

| Files | Purpose |
| --- | --- |
| `src/things3_everywhere/batch.py` (new) | Shared bounded input, strict ordered output/error validation and budgets. |
| `src/things3_everywhere/adapter.py`, `service.py`, `model.py` | One typed batch path and unchanged singular default. |
| `src/things3_everywhere/things.applescript`, `transport.py` | Fixed bounded read, source projections, existing identity/parent reuse and sanitized failures. |
| `src/things3_everywhere/tools.py`, `capabilities.py`, `diagnostics.py` | Fifteenth schema/dispatch, `read.tasks` descriptor and `tranche21.0`. |
| `src/things3_everywhere/server.py`, `cli.py` | Serialized MCP-result budget and private-data-free batch summaries. |
| `tests/test_batch.py` (new), `tests/fake_server.py` | 39 focused regressions, native spies and synthetic SDK fixture. |
| `tests/test_capabilities.py`, `test_details.py`, `test_lifecycle.py`, `test_projections.py`, `test_protocol.py`, `test_workspace.py` | Authorized schema/count updates, retained compatibility hash and missing-app batch boundary. |
| `scripts/check_batch.py` (new) | Counts-only synthetic/live source SDK comparisons. |
| `scripts/check_capabilities.py`, `check_lifecycle.py`, `check_projections.py` | Current fifteen-tool inventory assertions. |
| `docs/batch-reads.md` (new), this report | Contract, budgets, error boundary and evidence. |
| `README.txt`, `docs/capabilities.md`, `operations.md`, `read-projections.md`, `workspace-reads.md`, `tranche-15-capability-audit.md`, `tranche-15-roadmap.md` | Current source/release state, batch contract and roadmap progression. |

Source is **`tranche21.0` / package 0.1.0**, fifteen public tools and 48 operation
descriptors. The existing registered process remains accepted Tranche 20; it does
not acquire a new tool merely because source files changed. **Registered Tranche 21
acceptance is pending a fresh Codex client.** No persistent registration change,
write opt-in, token retrieval, background service or private database access occurred.
No Things data was modified by this work. Creation/manual-handoff safeguards and
`RECURRENCE_UNSAFE` remain unchanged.

**Tranche 21 is source-ready.** The next
step is its fresh registered acceptance, then the separately authorized Tranche 22
stable sorting tranche. Tranche 22 was not implemented.
