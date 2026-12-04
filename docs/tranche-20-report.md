# Tranche 20 — source-level task notes projections

## Registered acceptance and baseline

2026-11-17: **REGISTERED TRANCHE 19 ACCEPTED** in the freshly launched registered
Codex MCP. Actual registered definitions exposed fourteen tools. Two information
calls returned exact `tranche19.0`, disabled writes, the same instance/start identity
and equal capabilities. The version-1 operation model had 47 descriptors separating
implementation, authorization and acceptance. Representative creation constraints,
manual human-edit operations, read scopes, pagination and experimental isolation
matched the Tranche 19 contract. Both results contained no task IDs or notes.
The inspected diagnostic implementation performs app-bundle detection and local
source evidence only, with no task/UI/database/mutation dispatch. This is inspection
and synthetic-path evidence, not an independent Apple Event trace of that process.
Persistent registration and write settings were unchanged.

Branch `main`, HEAD `34905319660a3a2430d0be68bea5476a43ac6bfe`. The initial tree
already contained unpublished Tranche 18–19 work, including untracked capability
and lifecycle files. A temporary complete publishable-file baseline copy/hash
manifest was saved before edits. Dependencies, lockfiles and historical receipts
are preserved. Baseline: `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest
discover -s tests -q`: **384 passed**, no skips.

## Read-path audit before implementation

Fetching from Things and including in public output are independent stages.

| Path | Backend notes before Tranche 20 | Public notes / requirement / compatibility |
| --- | --- | --- |
| Today / Inbox | `taskRow` fetched every returned note regardless of flag | Omitted by default, included with `include_notes=true`; unnecessary backend reads when false. Keep 50 default / 100 maximum and native membership. |
| Legacy title search | Same unconditional full rows | Same output projection; native open-title search, separate from workspace scans. |
| Task details | Full row, including repeated comparison of first match | Notes included by default; compatibility requires preserving full default details. |
| Task with parents | Same full row plus direct-parent IDs, repeated first-parent comparison | Notes included; parent helper reads IDs only, never parent notes. |
| Typed project details | Conditional project notes already | Explicit opt-in, 20,000-character and detail-byte bounds. Preserve exact typed identity. |
| Typed area details | No notes access | Only name, ID, observed tags; unsupported properties stay unsupported. |
| Workspace summaries / lifecycle / collection discovery | Fixed separate bulk summary properties; no notes | Omitted, bounded 500-candidate scans and pages. |
| Workspace page notes | Separate bounded notes read for explicitly requested matched page | Explicit opt-in; exact scope/membership and per-note bounds. |
| Workspace notes search | Eligible summary-filtered candidate notes read before pagination, even when output excludes notes | Required for matching, UTF-8 budget and continuation digest; reuse searched notes for page projection. |
| Manual prepare / reveal preflight / verify | Full `inspect_task` / `verify_task` snapshots | Required for unchanged-field conflict checks, including notes; only requested current/proposed field appears in preparation. Reveal is not invoked in live acceptance. |
| Creation verification | Full `inspect_creation` row and independent placement | Required for exact requested/default notes comparison. No live creation authorized here. |
| Existing-update/completion preview / verification | Full ordinary-task read even for previews | Previews return only supplied proposal and blockers, so original notes are unnecessary; execute-mode expected-state comparison requires full notes. Recurrence eligibility is independent. |

All task-row callers and both fixed production read scripts were inspected. No
private database or separate recurrence worktree was accessed.

## Projection design and preserved contracts

The service passes a validated `include_notes` boolean through the existing
adapter/transport to fixed `projectedTaskRow` AppleScript. Excluded rows contain
exactly ID, title, status, observed tags and deadline. Included rows retain the
original six-field representation and exact notes. `Task.notes` is internally
`str | None`: null means not fetched, empty string means fetched-and-empty,
and a string with content means fetched-and-present. Failed reads are errors,
not another successful task state. Full parsing rejects missing/null/invalid notes;
projected parsing rejects full rows and malformed/missing required fields.
`Task.public(include_notes=true)` rejects not-fetched notes; no sentinel escapes
as empty or null public task content.

Today/Inbox/search retain their exact arguments/defaults, native selection,
50-result default, 100-result maximum and truncation behavior; they do not use the
workspace reader. `things_get_task(id)` retains full details by default. The new
`include_notes=false` combines with `include_parent=true` in one fixed read.
Parent notes are never needed or fetched. The redundant first-row/first-parent
self-comparisons were removed. Full duplicate records still undergo content/parent
comparison. A notes-free active/Logbook duplicate fails closed with
`TASK_LOOKUP_AMBIGUOUS` because projected rows cannot establish full equality.

Existing-update/completion previews now skip original notes: their output consists
of the supplied proposal, ID and blockers. Execute-mode baselines/comparisons,
write policy and recurrence eligibility remain unchanged. No mutation method was
called against Things. Manual handoff/creation snapshot operations reject internal
projection flags and explicitly use the full-row wrapper. Handoff expiry, locks,
conflicts, one-use verification and logged completion behavior are unchanged.
Creation still checks exact requested/default notes, ID, kind and direct placement.

Typed project/area and workspace implementations are unchanged. Project notes
remain opt-in; area properties remain independently supported only. Notes search
still reads all eligible candidates before filtering/pagination, preserves candidate
and UTF-8 budgets, case-sensitive matching, note-sensitive cursor digests and
matched-page projection reuse. No raw notes enter cursors. Full snapshots are not
mistaken for empty projected notes. All exact-ID, to-do-class, wrapper, typed
membership, placement, Logbook and recurrence protections remain.

There is no general property language, caller-supplied script expression, cache,
index, new dependency, background service, permission requirement or notes logging.
Existing 4 MB transport, 15-second Apple Event and 20-second process limits remain.
Full legacy notes have no new truncation/per-note limit. Sequential reads and
cross-call comparisons remain non-atomic. The [complete contract](read-projections.md)
records defaults, omission/error semantics, bounds and workflow distinctions.

## Files changed relative to the saved Tranche 20 baseline

The Git diff also includes earlier unpublished work; this table lists only this
tranche's overlay (25 files).

| Files | Change |
| --- | --- |
| `src/things3_everywhere/model.py`, `adapter.py`, `service.py` | Minimal not-fetched representation, strict projected rows, flag routing and notes-free previews. |
| `src/things3_everywhere/transport.py`, `things.applescript` | Validated fixed projections, no excluded notes evaluation, no redundant first-record reads. |
| `src/things3_everywhere/tools.py`, `capabilities.py`, `diagnostics.py` | Detail argument, four read descriptions, operation constraints and source marker. |
| `tests/test_projections.py` (new) | 36 focused projection, privacy, failure, compatibility and native-instrumentation tests. |
| `tests/test_adapter.py`, `test_details.py`, `test_service.py`, `fake_server.py` | Synthetic projection seam and normalized payload expectations. |
| `tests/test_capabilities.py`, `test_lifecycle.py`, `test_protocol.py` | Authorized definition delta, preview projection fixture, current schema assertions. |
| `scripts/check_projections.py` (new) | Bounded synthetic/live SDK comparisons with counts, sizes and timings only. |
| `docs/read-projections.md`, this report (new) | Contract, audit and verification evidence. |
| `README.txt`, `docs/operations.md`, `docs/capabilities.md`, `docs/workspace-reads.md`, `docs/tranche-15-roadmap.md`, `docs/tranche-15-capability-audit.md` | Current defaults, release boundary and roadmap status. |

SHA-256 baseline checks confirm `pyproject.toml`, `uv.lock` and Tranche 16–19 reports
are byte-identical to their pre-edit copies. Earlier unpublished workspace,
validation, lifecycle and detail work was preserved. The separate 14.3 worktree
was not accessed, changed or merged. I ran no pull/reset/clean/commit/push.

During final verification, HEAD had advanced externally to
`34c6caa8f218d95c8ea504a396228236a6a00163` on `main`. The reflog records a
commit named `newcapturingthings` at 2026-11-17 10:02:19 +0800; no command issued
by this agent created that commit. It captured the earlier unpublished work, the
Tranche 20 implementation and the initial audit-only report. The completed report
remains the only uncommitted file at handoff. No commit was reverted or amended.
Final Python/AppleScript sources match the captured implementation; only report
prose changed after the passing suite. Historical preservation checks use the
pre-edit file manifest rather than assuming HEAD remained fixed.

## Source-level notes-access evidence

Synthetic tests execute extracted production handlers and read branches, replacing
only application property expressions with synthetic properties and the actual
notes expressions with a counting/failing spy. No Things application clause or
mutation code runs in these harnesses. The tests check:

- Today, Inbox and search loops: 601 synthetic candidates, 100 returned; **zero**
  notes accesses when excluded and exactly **100** when included.
- Individual task and combined parent paths: **zero** excluded accesses; exactly
  **one** required notes read for a unique task, without secondary reads through
  parent resolution. Before this tranche, the first row was read twice.
- Full-row snapshot wrapper: notes always requested. A failing notes property
  fails full reads, while an excluded read never evaluates that property.
- Project details: one notes access only for a project with explicit opt-in;
  areas access no notes and retain the same four native properties.
- Full duplicate equality, note conflicts and parent conflicts: preserved checks;
  projected duplicates reject before notes access.

Separate service-to-real-transport fixtures assert the exact JSON flags, fixed
script, one task-reader invocation, read-only environment and 20-second timeout.
They test partial/malformed/oversized rows, invalid flags/expressions, permission
errors/timeouts, response consistency, no unrequested notes in diagnostics,
manual snapshots and exact creation notes/default comparisons. Native identity
and class guard regressions remain in the existing suite. Source inspection also
confirms that workspace summary and direct-parent helpers read no notes.
This is instrumented source/control-flow evidence, not a live Apple Event trace.

## Verification

All commands use existing dependencies. Final full suite: **420 tests passed =
384 baseline + 36 new**, no skips. Focused runs/subtests/checkers are not added
to that count. There is no separate formatter/linter/type-check command configured
in the manifest/CI; none was invented or installed.

| Command / check | Outcome |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS, 420 tests. |
| `THINGS_ALLOW_WRITES=false PYTHONPATH=tests .venv/bin/python -m unittest -q test_creation test_creation_identity test_project_creation test_url_creation test_handoff test_logged_handoff test_notes_search test_details test_lifecycle test_capabilities test_recurrence_boundary` | PASS, 257 existing creation/manual/search/detail/lifecycle/capability/recurrence regressions; not additional tests. |
| `scripts/check_mcp.py --fake` | PASS, fourteen tools, stable identity, disabled writes. |
| `scripts/check_projections.py --fake` | PASS; fake Inbox is empty, with positive Inbox cases covered by native/transport unit fixtures. |
| `scripts/check_workspace.py --fake` | PASS, notes search, details, scope filters and continuation. |
| `scripts/check_lifecycle.py --fake` | PASS, completion/cancellation windows and adjacent exclusions. |
| `scripts/check_capabilities.py --fake` and `--live` | PASS, 47 operations, fourteen current schemas, stable diagnostics, disabled production writes. |
| `scripts/check_projections.py --live` | PASS for available controls; positive Inbox comparison INCOMPLETE. |
| `scripts/check_workspace.py --live` | PASS for available controls; area details INCOMPLETE and area tasks SKIPPED; positive tag/deadline filters unavailable in selected controls. |
| `scripts/check_lifecycle.py --live` | PASS: six completed matches over three pages, adjacent period empty, 347 Logbook candidates; positive canceled control INCOMPLETE. |
| `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts` | PASS. |
| `/usr/bin/osacompile` on `things.applescript`, `workspace.applescript`, `open_add_url.applescript` | PASS, temporary compiled outputs only. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 37 Markdown files. |
| `/bin/sh -n scripts/run_mcp.sh`, `/bin/zsh -n scripts/run_mcp.sh` | PASS. |
| `git diff --check` and new-file whitespace checks | PASS. |

Intermediate verification found a stale capability assertion for notes always
being included; it was updated to the new default-plus-projection contract.
One new native test initially used AppleScript's reserved `full` identifier; it
was renamed to `fullRow`. Subsequent complete runs passed. No behavioral assertion
was removed or weakened. The historical complete tool-definition digest remains
checked after normalizing only the four authorized projection descriptions and
new detail boolean. Existing schemas/defaults/annotations otherwise match.

## Live read-only acceptance and observations

Existing controls were captured through the registered Tranche 19 tools before
editing. Fresh source reads subsequently returned the same bounded identities and
SHA-256 note digests for Today, legacy search, ordinary-task details and project
details. Digest comparison was performed in memory; note contents were not printed,
logged or saved. Inbox identity agreement was empty-to-empty, not a positive
notes assertion. Fresh SDK paired comparisons also checked all non-note fields,
notes-key presence, full default details and combined notes-free parent context.
No fixture tasks were created or edited.

Sizes below are reserialized JSON body sizes (`ensure_ascii=True`), not entire MCP
protocol wire sizes. Times are one observed SDK call per projection, including
preflight, process and Apple Events; they are not a controlled benchmark.

| Case | Existing count | Without notes | With/default notes | Without / with seconds | Acceptance |
| --- | --- | --- | --- | --- | --- |
| Today | 2 | 395 B | 606 B | 0.4876 / 0.4998 | PASS, same identities/non-note fields and prior notes observations. |
| Inbox | 0 | 56 B | 56 B | 0.3278 / 0.3036 | Empty-output agreement PASS; positive live notes case INCOMPLETE. |
| Legacy title search | 2 | 430 B | 808 B | 0.5016 / 0.5333 | PASS using an existing Today title control. |
| Ordinary task details | 1 | 196 B | 385 B | Not separately timed | PASS, full legacy default and omitted notes; same task. |
| Task plus parent, notes excluded | 1 | Direct parent IDs and identical task summary | No parent notes | Not separately timed | PASS. |
| Project detail | 1 | 351 B | 360 B | Not separately timed | PASS; existing project notes were fetched-and-empty. |

A synthetic 25-row fixture with 20,000 Unicode characters per note serialized to
**3,001,741 B** as full rows and **1,641 B** as projected rows (Python ASCII JSON
envelopes). Original convenience backend notes accesses would be 25; the new
instrumented excluded read accesses zero. Public convenience output for the same
notes-free request remains backward-compatible, so the improvement is backend
retrieval/transfer rather than a changed default public payload. Unique full task
details also remove the redundant second property read. Each service read still
uses one `osascript` task-reader invocation, proven by synthetic transport counts;
the dictionary preflight is unchanged. No live Apple Event invocation count or
statistically significant latency improvement is claimed.

## Source readiness, registered status and stop boundary

**Tranche 20 is source-ready at `tranche20.0` / package 0.1.0, with fourteen tools
and 47 capability descriptors.** The registered connection accepted at the start
still exposes Tranche 19 definitions; fresh source SDK results do not establish
registered Tranche 20 acceptance. A fresh registered Codex client is required.
Persistent registration and write settings were not changed, and no reconnect
was forced.

No Things item was created, edited, completed, canceled, reopened, moved or deleted.
No UI reveal, private Things database read, authorization-token retrieval, real
write opt-in, persistent cache/index, new background service or experimental
worktree access occurred. Synthetic in-memory writes test existing verifiers only.
This evidence establishes no mutation dispatch by this work; sequential reads do
not establish that unrelated users/devices made no changes during the interval.

Remaining limits: positive live Inbox, area, canceled and historical-parent controls
are unavailable; selected positive tag/deadline controls were absent. Project notes
were empty, so positive nonempty project content remains synthetic. Reads remain
non-atomic; projected duplicate detail records fail closed. No live mutation or UI
workflow acceptance was attempted, as none was authorized. Full content remains
required for handoffs, creation and execute-mode verification, and eligible
candidate notes remain required for notes search.

Recommended next: fresh **registered Tranche 20 acceptance**, then separately
scoped **Tranche 21 — bounded exact-ID batch reads**. Tranche 21 was not implemented.
