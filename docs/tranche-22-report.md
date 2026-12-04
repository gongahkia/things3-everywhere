# Tranche 22 — deterministic bounded task sorting

## Registered Tranche 21 acceptance

2026-11-17: **REGISTERED TRANCHE 21 ACCEPTED** before source edits. The actual
registered MCP in this newly launched Codex session exposed fifteen tools,
including `things_get_tasks`, exact `tranche21.0`, disabled writes, operation
descriptors and stable identity across repeated information calls.

The batch contract requires 1–25 distinct exact stable IDs, notes and parents
defaulting to false. Runtime registered checks rejected empty, duplicate,
26-element and malformed-ID requests with `INVALID_INPUT`. Singular task details
retained notes by default. Four existing ordinary tasks, discovered through
bounded Today, project and explicit Logbook queries, passed all four notes/parent
projection combinations against singular reads. Every ID and caller-order
position matched, default batches omitted notes, requested notes matched exactly,
and direct parent context agreed. An ordered mixed batch returned found,
`NOT_FOUND` and project `ITEM_KIND_UNSUPPORTED` outcomes. No title fallback or
manufactured task was used. The source reports supplied no reusable private IDs;
bounded replacement discovery was used rather than treating fixtures as defects.
Positive direct-area controls remain unavailable. Public task output does not
identify the underlying native class, so a selected-to-do-specific live control
cannot be verified from these results; existing synthetic kind coverage is retained.

Registered output comparisons establish projection/content agreement, not an
independent trace of backend property access. Existing instrumented source tests
cover source notes non-access and typed ordinary-task guards. All registered
calls were read-only. Sanitized receipts remain under ignored `.local/tranche22/`.
The unchanged Tranche 21 report retains its original source-ready/pending findings.

## Actual baseline

Initial branch `main`, clean working tree, HEAD
`3aa0ac93bf711d213e1cef7eb5e44c700b8eae8a`. The manifest, launch script, CI,
repository instructions, Tranche 15 audit/roadmap, Tranches 20/21 reports,
workspace contract, filtering/pagination, notes projections, lifecycle transport,
capabilities and fixtures were inspected. No Makefile, formatter, linter or
separate type-check command is configured. No dependency or framework was added.

The actual baseline passed **459 tests**:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

All 114 tracked baseline files were copied and hashed before edits. Dependency
files and every previous tranche report remain byte-identical. Prior receipts
were preserved. Final HEAD remains the initial commit on `main`. No pull/reset/clean/commit/push, persistent registration change,
background service or separate Tranche 14.3 worktree access occurred.

## Contract and processing

Only `things_query_tasks` receives a new public argument:

```json
{
  "sort": {
    "type": "string",
    "enum": [
      "stable_id_asc", "title_asc", "title_desc", "deadline_asc", "deadline_desc",
      "completed_asc", "completed_desc", "canceled_asc", "canceled_desc"
    ],
    "default": "stable_id_asc"
  }
}
```

It is optional; unsupported values fail with `INVALID_INPUT` before app access.
A saved-baseline comparison verifies all fifteen definitions are otherwise
identical, including descriptions, defaults and annotations. No tool was added.
Omitted sort and explicit `stable_id_asc` are equivalent, including continuation.
Default task shape and `ordering="stable_id_ascending"` remain unchanged. Other
modes report their enum string in the existing machine-readable `ordering` field.
All previous result counts, cursor fields and consistency meanings are retained.

Titles compare by case-sensitive Python Unicode code points, without normalization,
locale collation, fuzzy matching or changed output values. Every equal primary
value uses stable ID ascending, including descending modes. Known deadlines come
first; missing deadlines come last in both directions, tied by ID. Only validated
date-only deadlines are used; no alternate date substitutes for missing values.
No Things native visual/priority ordering is claimed.

Completion sorts require explicit Logbook and `status=completed`; cancellation
sorts require explicit Logbook and `status=canceled`. Dates reuse Tranche 18's
observed local calendar values, not immutable events. Same-day tasks tie by ID,
even when times differ. Applicable missing dates sort last; a failed date-property
read rejects the request. Completion and cancellation dates are never mixed.
Sorting requests the single required internal lifecycle property; transport and
row validation reject invalid projections. Sorting alone adds no public date or
availability fields. Existing explicit projection/date-window output remains.

The processing order is validation → bounded native scope scan, with native
lifecycle-window selection before the cap → summary AND filters → bounded notes
search across all eligible candidates → complete eligible matching set → sort →
page slice → optional page-only notes (or reuse searched notes) → metadata.
No page-local sort, silent truncation, persistent index or private database is used.

## Cursors, bounds and privacy

Sort is normalized into cursor request identity. Different sorts return
`CURSOR_INCOMPATIBLE`; omitted/explicit default sorts can continue each other.
Single-use positions, process namespaces, five-minute lifetime and eight-walk
capacity are unchanged. Bounded rescans compare summary digests before paging;
title/deadline/membership changes invalidate detected walks. Required lifecycle
observations participate even when hidden from output, including observed
same-day time changes. Notes-search digests still cover nonmatching candidates.
Cursor state contains request/digests/offset/expiry, without complete task records,
raw notes or lifecycle observations. The existing request may contain an explicit
notes search term; it does not contain fetched notes.

| Resource | Unchanged bound |
| --- | --- |
| Native candidates | 500 per scope, after supported native lifecycle-window selection; other filters cannot bypass it. |
| Searched notes | 100 summary-filtered candidates; 20,000 characters per note; 512 KiB aggregate UTF-8. |
| Workspace summaries / native transport | Existing 2,000,000-byte validated summary scan and 4,000,000-byte transport output limits. |
| Batch response (unchanged) | Separate existing 2,000,000-byte body and 4,000,000-byte serialized MCP result limits; the latter is batch-specific. |
| Page | Default 25, maximum 100 tasks. |
| Pagination | 300 monotonic seconds, eight concurrent walks, process-local and single-use. |
| Native execution | Existing 15-second Apple Event and 20-second subprocess timeouts; preflight/framing additional. |

Title/deadline sorting fetches neither notes nor lifecycle dates merely to sort.
Only requested output notes or explicit notes search accesses notes. Private
modification stamps/lifecycle observations are removed from public tasks.
Typed `to do`/`selected to do` membership, exact IDs, project-wrapper rejection,
direct parent consistency, direct-area membership, historical parents, explicit
Logbook, sanitized errors and all recurrence/creation/manual contracts remain.
All production AppleScript files and the adapter/transport/mutation code are
byte-identical to baseline. `RECURRENCE_UNSAFE` is unchanged.

These are bounded, sequential, non-atomic observations. Transient/reverted edits,
unobserved properties, timestamp granularity and edits immediately after the final
read can escape detection. Sorting does not establish an atomic snapshot or
guarantee detection of every concurrent edit.

## Verification

Complete suite: **497 tests passed = 459 baseline + 38 new**, no skips.
Focused reruns, subtests and SDK checks are not added again to that count.
The new tests cover all nine modes, Unicode/mixed case/composition, equal/missing
dates, stable ties, minimum/hidden lifecycle projections, invalid scopes/statuses,
native candidate limits, filters/notes before sorting, small multi-page walks,
sort binding, insertion/deletion/content/date/note changes, replay/expiry/restart,
budgets, source privacy, direct membership and read-only SDK dispatch.
Existing regressions cover batch reads, manual handoffs, creation verification
and recurrence boundaries. The full tool-definition compatibility lock is retained
after normalizing only authorized tranche changes.

Intermediate runs exposed the newly increased operation inventory (49 rather than
48) and an indentation error while updating that assertion. Both were corrected;
no behavioral assertion was removed or weakened. The first focused run preceded
creation of its SDK checker; the checker and its test now pass.

| Command/check | Outcome |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS, 497 tests, no skips. |
| `scripts/check_sorting.py --fake` | PASS, fifteen tools; all modes, ID/membership comparison, pagination, filters and hidden lifecycle projection. |
| `scripts/check_mcp.py --fake` | PASS, fifteen tools, repeated identity, disabled writes. |
| `scripts/check_workspace.py --fake` | PASS, scopes, filters, notes search and continuation. |
| `scripts/check_lifecycle.py --fake` | PASS, completion/cancellation windows and exclusions. |
| `scripts/check_batch.py --fake` and `--live` | PASS, all notes/parent combinations and mixed outcomes; synthetic 25-ID batch, three existing live controls. |
| `scripts/check_capabilities.py --fake` and `--live` | PASS, fifteen schemas, 49 operations, stable identity, disabled writes; no task tools called. |
| `scripts/check_projections.py --fake` | PASS for synthetic controls; positive Inbox control unavailable in that fixture. |
| Python compilation | PASS, `.venv/bin/python -m compileall -q src tests scripts`. |
| AppleScript compilation | PASS, all six production/script sources via `/usr/bin/osacompile`; compiled outputs ignored. No mutation script executed. |
| Shell syntax | PASS, `sh -n scripts/run_mcp.sh` and `zsh -n scripts/run_mcp.sh`. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 40 Markdown files; links, fences and publishable-file hygiene. |
| `git diff --check` and new-file whitespace checks | PASS. |

No configured formatter/linter/type checker was omitted in favor of a replacement.
No Linux run was performed locally; macOS native tests ran without skips.

## Live source evidence and release boundary

The source SDK checker selected one existing project with twelve tasks. Complete
default, title-ascending and title-descending walks compared IDs and full summary
membership, with no duplicates/skips. Combined status/title filtering and sort
cursor incompatibility passed. All twelve selected tasks and the two registered
Today controls had no deadline: missing-date placement is observed, but positive
dated ordering remains **INCOMPLETE**. No new dated task was manufactured.

The initial combined live checker returned `CHECK_FAILED` after its broad acceptance
walks, before recording lifecycle results. [Inference] Its approximately four-minute
runtime indicates the aggregate timeout; that first generic error did not retain
the exception category, so the precise cause cannot be verified. That receipt is
preserved. Explicit timeout categorization was added to subsequent checks. The checker
was narrowed to two-task active pages and independently observed one-day native
Logbook windows, reusing the existing lifecycle acceptance control method.
The final live sorter passed. Each selected active mode traversed twelve tasks
over six two-task pages, comparing exact IDs and full non-note summaries to the
complete default walk. The existing completed control's one-day window contained
six tasks; completion ascending and descending each traversed three pages with
identical ID membership and stable same-day ties. Sort-only completion output
omitted lifecycle fields. These dates all fall on the same local day:
**cross-day completion ordering is unexercised live**, covered synthetically.
No dated canceled control exists, so positive cancellation sorting remains
**INCOMPLETE**. Fresh source batch acceptance passed with three existing
open/project/Logbook controls under all notes/parent projections and correct
mixed item outcomes. These checks are fresh source SDK evidence only.

Live deadline ordering with known values, positive cancellation sorting,
cross-day lifecycle ordering and direct-area parent controls remain incomplete.
Default missing-deadline ties and same-day completed ties were observed live;
synthetic fixtures exercise distinct/missing dates and every direction. Notes
search combined with sorting is verified synthetically; no positive live
notes-search sorting control was requested or manufactured. Original historical
parents and native Things visual ordering remain unsupported.

Source schema is **`tranche22.0`**, package **0.1.0**, with **fifteen tools** and
**49 operation descriptors**. The actual registered server remains `tranche21.0`,
with the same original identity and disabled writes; it reports source disk drift
and no loaded sorting metadata. Fresh source SDK checks do not establish registered
Tranche 22 acceptance. Persistent registration was not changed or reconnected.

No Things item was created, edited, completed, canceled, moved or deleted by this
work. No UI reveal, authorization-token retrieval, private database access, write
opt-in or recurrence worktree access occurred. Reads cannot establish whether
unrelated users/devices changed data during the interval.

**Tranche 22 is source-ready**, with the stated live control gaps and pending
registered-client acceptance. The `query.sort` descriptor marks limited source SDK
live evidence and explicitly leaves positive deadlines, cancellation and cross-day
lifecycle acceptance false; it does not claim every mode has positive live controls.
Recommended next: fresh registered Tranche 22 acceptance, then separately scoped
**Tranche 23 — explicit navigation and selected context**. Tranche 23 was not
implemented or started.

## Changed files

| Files | Purpose |
| --- | --- |
| `src/things3_everywhere/workspace.py` | Validated modes, minimum lifecycle projection, deterministic pre-page sort, output privacy and sort-bound cursors. |
| `src/things3_everywhere/service.py`, `tools.py` | Optional schema and service forwarding; all other tool definitions preserved. |
| `src/things3_everywhere/capabilities.py`, `diagnostics.py` | Sort descriptors, accepted batch evidence and `tranche22.0`. |
| `tests/test_sorting.py`, `scripts/check_sorting.py` (new) | Focused synthetic regressions and sanitized SDK/live checks. |
| `tests/test_capabilities.py`, `test_projections.py`, `test_lifecycle.py`, `test_protocol.py` | Authorized schema/inventory expectations and retained compatibility lock. |
| `README.txt`, `docs/workspace-reads.md`, `batch-reads.md`, `capabilities.md` | Current user contracts and registered/source distinction. |
| `docs/tranche-15-capability-audit.md`, `tranche-15-roadmap.md`, this report | Current status, evidence, limits and next tranche; historical reports untouched. |
