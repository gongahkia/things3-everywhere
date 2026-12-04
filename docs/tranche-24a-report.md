# Tranche 24A — scheduling-date observation and honest reads

## Registered Tranche 23 acceptance

2026-11-17: **REGISTERED TRANCHE 23 ACCEPTED** before source edits, using the
actual registered MCP in this Codex process. Schema was exactly `tranche23.0`,
seventeen tools were discoverable, writes were disabled, operation-specific
descriptors were present, and repeated information calls retained instance
`231aec1dfba74502bdcaeb194578ca4c`. Both new tools were discoverable. Existing
creation, manual-handoff and read contracts were preserved in the registered
schemas and later source compatibility tests.

The already selected ordinary task was independently read by exact ID with notes
off. `things_show_item(kind="task", execution="preview")` resolved that same
identity and returned the correct target, `mutated=false`, `ui_action_attempted=false`,
and the explicit-navigation-intent blocker. The foreground application identifier
was unchanged across a bounded preview check. No real show was sent, no selection
was manufactured, and active handoff sessions remained zero. The selected-context
read omitted notes by default; explicit notes and independent ordinary-task details
matched exactly, as did the stable ID and all non-note fields. The task read-back
was unchanged. This verifies preview/read behavior, not actual show execution or
foreground behavior after show. Multiple-selection controls remain incomplete.

## Baseline and preservation

Checkout remained `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`,
branch `main`, HEAD `74f119546abeec58cedaf75d852da7eb61e3a8aa`. The working tree
already contained uncommitted Tranche 23 work, including its report, UI reader and
tests. It was preserved, not treated as a clean checkout. All 122 initial tracked
and visible untracked files were copied and hashed under ignored
`.local/tranche24a/baseline/` before Tranche 24A edits. Prior ignored receipts remain.

The actual baseline passed **537 tests**, no skips:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

Manifest, launch script, repository instructions, CI, Tranche 15 audit/roadmap,
Tranche 22/23 reports, models/projections, schemas/handlers, typed readers,
AppleScript transport, pagination, filtering, lifecycle and capability diagnostics
were inspected. No Makefile, formatter, linter or separate type-check command is
configured. Dependencies and lockfiles were not changed or reinstalled. Hash checks
confirm 31 protected history/dependency/creation-transport/safety/handoff/launcher
files unchanged from the initial snapshot, including the uncommitted Tranche 23
report. No pull/reset/clean/commit/push, persistent MCP registration or global write
change, background service, private database read, private JSON access or isolated
Tranche 14.3 worktree access occurred.

## Public interface findings and controls

Installed Things is **3.24.1, build 32401504**. `/usr/bin/sdef` declares read-only
`activation date` (`actd`, type `date`) on ordinary `to do` (`tstk`), inherited by
`selected to do` (`tslt`). `due date` and `status` are separate public properties.
The dictionary's `schedule` command accepts a date via the activation key. That
command was researched only; no `schedule` was executed.

The three requested vendor sources were consulted:

- [AppleScript commands](https://culturedcode.com/things/support/articles/4562654/): public lists, deadline distinction and scheduling command.
- [Scheduling](https://culturedcode.com/things/support/articles/2803579/): UI Start/When, Upcoming/Today transition and deadline distinction.
- [URL scheme](https://culturedcode.com/things/support/articles/2803573/): separate `when` and `deadline`, with times on `when` adding reminders.

The installed property is readable both by exact ID and through bounded native
collection references. A preliminary attempt to read a property from an already
materialized AppleScript list failed; native collection-reference selection works.
A native predicate comparing activation to `missing value` failed with date coercion
`-1700`. These failures were not converted to null observations or zero matches.
They do not prove that every possible date predicate is unsupported.

Initial read-only samples found two existing Today tasks with current-day
`2026-11-17T00:00:00+08:00` activation values. Both also appeared in native Anytime.
Five sampled Upcoming members returned missing activation values; later stable-ID
query samples returned actual future dates. Thus Upcoming membership cannot fill
in a missing activation date. Existing Anytime samples included missing values.
Existing completed Logbook samples retained activation dates. Observed positive
values were midnight; arbitrary date-times/offsets have synthetic coverage.
Someday and the original Inbox were empty. No task's title was used to infer
scheduling or recurrence.

No user-known exact UI Start/When control was available. UI equivalence, automatic
property rollover when a day arrives, explicit unscheduled UI state, and identified
repeat-template/generated-copy behavior remain **unverified**. A missing public
property means only missing public data. [Inference] Dictionary scheduling terms
suggest a relationship to activation, but not the complete UI scheduling model.
The full twelve-question matrix is in [scheduling observations](scheduling-observations.md).

### Separately approved creation during the conversation

After the original read-only request, the user explicitly asked for and approved
one task creation for a control. A single public AppleScript `make` created
**Things3 Everywhere Tranche 24A scheduling control**, stable ID
`FPnYYSLEEuH3qLRhQEgPX1`, with deadline **2026-11-20**. The documented Today
insertion argument was supplied, but independent read-back showed **Inbox=1,
Today=0, Upcoming=0, Anytime=0, Someday=0, Logbook=0**, activation missing, and the
correct deadline. Therefore the intended Today scheduling control was **not
established**. This is a placement observation, not accepted scheduling semantics.
The production creation transports/fields were not changed to accommodate it.

There was one real Things data change under that intervening approval. The task
remains in Inbox; it was not moved, rescheduled, repaired, retried or deleted.
The subsequent restatement reinstated the read-only boundary for all remaining
work. The new task is excluded from the original-existing-task acceptance sample.
No real navigation, schedule command, edit, completion, cancellation or deletion
was executed. Things reported `frontmost=false` in surrounding observations; no
activate/show/window/selection command was sent. Reads cannot attribute unrelated
user/device changes or establish that no transient UI change occurred.

## Implemented contract

Source schema **`tranche24a.0`**, package 0.1.0, **seventeen tools**, **54 version-1
operation descriptors**. Only `things_get_task`, `things_get_tasks` and
`things_query_tasks` gain optional `include_activation_date=false`.

When requested, tasks expose `activation_date` and `activation_date_state`:

- A supported date is a validated local ISO date-time with seconds and numeric
  offset, state `available`. No UTC conversion, date truncation, Start alias or
  reminder inference occurs.
- AppleScript `missing value` is null with state `missing`.
- Unrequested fields are omitted at source and output; internally the model's
  state is `not_requested`, which cannot be serialized as a requested observation.
- Missing dictionary/property support, inaccessible properties and malformed
  values are sanitized errors, never empty dates or partial-success results.

Notes/defaults, parent IDs, exact stable identity, `tstk`/`tslt` membership,
project-wrapper exclusion and active/Logbook distinctions remain. Batch order,
per-ID missing/wrong-kind outcomes and systemic-failure rejection remain. A mixed
batch can contain readable dates and successful missing observations. Unknown
recurrence never blocks a scheduling observation and still does not authorize edits.

No activation filter or sort is implemented. Existing scopes, all AND filters,
notes search, deterministic sorts, lifecycle dates and pagination are unchanged.
This tranche does not claim a scheduled-start search contract. Requested activation
values join the bounded summary digest, including full times/nulls, so detectable
changes invalidate continuation even without a modification-stamp change. The
projection is request-bound. Cursors retain no raw task/activation contents.

Existing 500-candidate cap, page sizes, five-minute expiry, eight walks,
single-use cursors, byte/note limits and timeouts remain. Builtin queries use one
activation column event and a second check; guarded container queries use one
activation read per admitted task. No notes are read for this property. No private
scheduling observations are persisted; receipts contain counts/status only.
Sequential reads remain non-atomic and are documented accordingly.

`read.activation_date` describes the same property on all three tools, distinguishing
source projection evidence from semantic acceptance. `unsupported.schedule`,
creation fields/transports, manual handoffs, UI authorization and `RECURRENCE_UNSAFE`
remain unchanged. No Tranche 24B code was added.

## Verification

Final suite/check results are recorded below. Focused runs,
subtests and SDK checks are not added to the full-suite count.

| Check | Result |
| --- | --- |
| Full Python suite | PASS: **580 tests = 537 baseline + 43 new**, no skips. |
| Existing synthetic MCP/workspace/lifecycle/batch/sorting/UI/capability/projection checks | PASS. Projection check's positive Inbox comparison remains INCOMPLETE because synthetic Inbox is empty. |
| New scheduling SDK checker, synthetic | PASS; projection, notes omission, exact IDs, continuation binding and explicit semantic gaps. |
| Source live capability diagnostics | PASS; `tranche24a.0`, seventeen tools, 54 descriptors, stable identity, writes disabled; no task tools. |
| Python compilation | PASS, `python -m compileall -q src tests scripts`. |
| AppleScript compilation | PASS, all six `.applescript` files compiled with `/usr/bin/osacompile`; no mutation/navigation sources executed. |
| Shell syntax | PASS, `sh -n` and `zsh -n scripts/run_mcp.sh`. |
| Documentation and final diff/hygiene | PASS: 44 Markdown files, `git diff --check`, and whitespace checks on all 31 Tranche 24A files, including new files. |
| Protected baseline hashes | PASS, 31 protected files unchanged. |
| Live read-only scheduling projection checker | PASS after final public-property-code change: eight original-existing tasks; exact IDs and values agree across independent public reads, details, batches and queries. |

Coverage includes available/missing/malformed/unavailable/unsupported properties,
full time/offset preservation, leap/year/DST boundaries, deadline independence,
completed tasks and unknown recurrence; default/no-notes/parent/batch projections;
malformed-column rejection, typed identities, native opt-in read counts, bulk
alignment/change rejection, unchanged existing filters/sorts/notes/lifecycle,
request-bound/single-use cursors and activation-only change detection. Two schema
digests normalize only the authorized additions; a new complete seventeen-tool
Tranche 23 digest locks every pre-existing schema/default/description/annotation.
New native reader instrumentation removes all application references and asserts their
absence before execution. No synthetic test sends events to Things.

The optional getter uses the documented public `actd` property code so absence of
optional vocabulary does not break default AppleScript compilation. A compile-only
check with an unrelated installed application's dictionary verifies that narrow
property reference without dispatching any event.

The initial implementation run failed due to stale schema/digest expectations
and incomplete native harness helper extraction. Additional focused runs found
AppleScript fixture naming/null-coercion issues. The live checker also needed
corrections for its assertion signature, AppleScript's special `result` variable,
and completion-date field access. These failures were in checker/harness code;
none was represented as acceptance or hidden by loosening production validation.

## Files changed in Tranche 24A

These changes are relative to the preserved dirty Tranche 23 baseline, not HEAD:

| Files | Purpose |
| --- | --- |
| `src/things3_everywhere/scheduling.py` (new), `model.py`, `adapter.py`, `batch.py`, `service.py` | Validated observed activation values, independent projection, existing typed/bounded reads. |
| `things.applescript`, `workspace.applescript`, `transport.py` in the same package | Requested-only supported property access, native collection reads, alignment/revalidation, dictionary checks and sanitized failures. |
| `tools.py`, `capabilities.py`, `diagnostics.py` | Three optional arguments/descriptions, one shared operation descriptor and new source schema. |
| `tests/test_scheduling.py` (new), `tests/fake_server.py`, `tests/test_batch.py`, `tests/test_projections.py` | Synthetic/native/SDK coverage and updated isolated native harnesses. |
| `tests/test_capabilities.py`, `tests/test_ui.py`, `tests/test_lifecycle.py`, `tests/test_protocol.py`, `tests/test_sorting.py` | Compatibility normalization and current schema/inventory expectations. |
| `scripts/check_scheduling.py` (new) | Counts-only synthetic/source live checks, independent public reads; no mutation/navigation mode. |
| `README.txt`, `docs/scheduling-observations.md` (new), `docs/read-projections.md`, `docs/batch-reads.md`, `docs/workspace-reads.md`, `docs/capabilities.md` | Current projection, privacy, dates, consistency and release evidence. |
| `docs/tranche-15-roadmap.md`, `docs/tranche-15-capability-audit.md`, this report | Acceptance, verified scope, remaining semantic gaps and next step. |

Pre-existing Tranche 23 changes in CLI/server/UI files, checkers and other tests
remain present; they are not new Tranche 24A work. Historical reports/receipts,
dependencies and lockfiles remain unchanged.

## Release boundary and next step

**Tranche 24A is source-ready for its projection-only contract.** The final live
source SDK check compared eight distinct original-existing tasks: two Today with
dated observations, two Upcoming with dated observations, two Anytime with missing
observations, and two completed Logbook tasks. All three public projections and
independent exact-ID property reads agreed; direct-parent projections agreed with
batch results and notes stayed omitted. Requested-projection continuation and
mismatched-projection rejection passed. Someday was empty, so positive Someday
acceptance is INCOMPLETE. UI-date equivalence, rollover and identified repeating
controls are INCOMPLETE, and activation filtering is NOT IMPLEMENTED.

Verification commands included `scripts/check_mcp.py --fake`,
`check_workspace.py --fake`, `check_lifecycle.py --fake`, `check_batch.py --fake`,
`check_sorting.py --fake`, `check_ui.py --fake`, `check_capabilities.py --fake`
and `--live`, `check_projections.py --fake`, and the new `check_scheduling.py`
with both `--fake` and `--live`, all through `.venv/bin/python` with writes false.
Final full-suite command is the baseline command above. Earlier failed intermediate
runs are superseded by the final passes, not included in the count. No Linux run
was performed locally; macOS native tests ran without skips. There is no configured
formatter, linter or type-check workflow left unrun.

Registered Tranche 24A is **not accepted**: the actual client still has its
Tranche 23 implementation. Fresh source SDK results and source disk drift are
separate evidence. Registration was not changed. The registered instance remains unchanged, writes remain disabled, source disk
drift is reported, and active handoff sessions remain zero.

[Inference] A separately scoped Tranche 24B investigation is technically plausible
because the official URL interface accepts `when`. This tranche does not establish
a reliable authoritative scheduling-creation verifier, and does not justify
implementing or executing 24B now. The smallest next step is a fresh Codex process
for registered Tranche 24A projection acceptance. Any later creation work needs
separate scope/approval and an honest exact-ID scheduling/placement verifier;
raw activation projection alone must not be treated as that proof.
