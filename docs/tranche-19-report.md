# Tranche 19 — operation-specific capability diagnostics

Date: 2026-11-17. Source schema **`tranche19.0`**, package **0.1.0**, fourteen
unchanged public MCP tool definitions. Tranche 19 is source-ready. Registered
Tranche 18 acceptance passed before development; registered Tranche 19 acceptance
requires a later fresh Codex session. No Things data was modified. Tranche 20
was not started.

## Repository baseline

Checkout: `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`.
Branch `main`, HEAD `34905319660a3a2430d0be68bea5476a43ac6bfe`, unchanged by this
tranche. The working tree already contained unpublished Tranche 18 changes and
its report/checker/tests. The baseline suite passed **361 tests**. Existing
unpublished changes and historical receipts were preserved. A temporary baseline
hash manifest and selected file copies were used to review this tranche's diff.

The supplied repository instructions, manifest, shell launcher, CI, Tranche 15
audit/roadmap, Tranche 18 report, all fourteen definitions/dispatch methods,
diagnostics, creation validation/routing, write policy, recurrence safeguards,
manual handoffs, workspace limits and relevant tests were inspected before
implementation. The isolated Tranche 14.3 worktree/inspector was not accessed,
merged or retested. No reset, clean, pull, commit or push was performed.

## Files changed in this tranche

| Files | Purpose |
| --- | --- |
| `src/things3_everywhere/capabilities.py` (new) | Pure operation descriptors and tool-to-operation index. |
| `src/things3_everywhere/diagnostics.py` | Add the model, schema bump, derive legacy limits from existing constants. |
| `src/things3_everywhere/validation.py`, `src/things3_everywhere/service.py` | Share the existing destination-specific notes limit between validation, preview and diagnostics; behavior unchanged. |
| `tests/test_capabilities.py` (new) | 23 focused regressions, including unchanged complete tool-definition digest. |
| `tests/test_protocol.py`, `tests/test_lifecycle.py` | Update current-schema assertions and restart fixture to `tranche19.0`; preserve other Tranche 18 changes. |
| `scripts/check_capabilities.py` (new) | Fresh synthetic/production SDK diagnostics-only checks. |
| `docs/capabilities.md` (new), this report | Versioned contract, interpretation, evidence and verification. |
| `README.txt`, `docs/operations.md` | Current source/registered boundary and capability usage. |
| `docs/tranche-15-capability-audit.md`, `docs/tranche-15-roadmap.md` | Current addendum, accepted Tranche 18 gate and Tranche 19 progress. |

No tool definition, registration, manifest, lockfile, adapter safeguard, native
script or existing historical report was changed by this tranche. The previously
untracked lifecycle test received only its necessary schema assertion update.

## Capability schema and derivation

`capabilities.operation_capabilities` is additive, version 1. `tools` maps each
of the fourteen public names to operation keys; `operations` holds **47 bounded
descriptors**. Each independently reports:

- Implementation: `supported`, `preview_only`, `blocked`, `unsupported`, or
  `experimental_not_installed`.
- Authorization: `read_only`, `explicit_user_action`, `process_local_write_opt_in`,
  or `blocked_regardless_of_write_policy`.
- Acceptance: `live_verified`, `synthetically_tested_only`,
  `implemented_live_unverified`, or `not_implemented`.

`evidence_scope` bounds each acceptance claim; `preview_supported`,
`execution_blockers` and concise `constraints` explain the operation. Unlisted
operations are unsupported. Metadata explicitly grants no authorization and
does not probe operation health. App detection remains separate. There is no
aggregate write-availability flag. See the [full contract](capabilities.md).

Creation routing/combinations come from `creation_support`; notes bounds use the
shared `creation_notes_limit`; policy blockers use `WritePolicy.require` with
no mutation dispatch. Tool fields, manual-operation enum and defaults come from
the established schemas. Workspace scopes, lifecycle names and budgets use the
existing constants. Static acceptance statements describe historical receipts,
not inferred support or fresh probes. Regression checks bind the recurrence
description to actual production adapter/service rejection rather than adding
a new eligibility mechanism. Existing capability fields were compared with the
saved Tranche 18 diagnostics and remained equal after removing the additive model.

## Creation, existing edits and manual fallback

Inbox retains AppleScript creation, title/notes/existing tags/date-only deadline,
20,000-character notes, preview and separately authorized process-local execution.
Project creation retains the official URL backend, the same fields, a 10,000-
character notes limit, callback stable ID and independent content/direct placement
verification. Its live acceptance is one title-only and one combined-fields
request, not every possible combination.

Direct-area title-only execution is implemented but live placement remains
unverified because no eligible area existed. Any supplied optional area field,
including empty notes/tags, is preview-only. `AREA_FIELDS_UNVERIFIED` remains
under write opt-in; execution rejects with `UNSUPPORTED_CREATION_COMBINATION`
after policy validation. Diagnostics do not validate current destinations or tags.

Rename, replace notes, change deadline, replace tags and completion previews are
represented separately from automatic execution. Execution stays protected by
**`RECURRENCE_UNSAFE`**, including under a synthetic enabled policy. Production
adapter rejection, safety rules and error semantics were not changed. Deletion
and other unimplemented changes remain unsupported.

Rename, replace notes, change deadline and complete retain the manual workflow:
**prepare → approved reveal → human edit → verify**. The MCP reads/snapshots,
performs approved UI navigation, then compares the user's exact-ID change; it
does not automatically edit the task. Approval remains separate from metadata.
Verification does not prove the actor or recurrence safety. Sessions retain
their existing expiry/consumption semantics; manual tag changes stay deferred.

## Read/discovery coverage and experimental boundary

Descriptors cover legacy Today/Inbox/title search, exact task details and optional
parent context, typed project/area details, collection discovery, scoped AND
queries, notes search, tag/deadline filters, explicit Logbook, completion/cancellation
windows, lifecycle projection, observed historical parents and cursors.

Legacy result limits (50 default/100 maximum), workspace pages (25 default/100
maximum), 500 native candidates, 2 MB summaries, eight walks/five-minute cursors,
and notes-search limits (100 candidates/20,000 characters/512 KiB UTF-8) remain
unchanged. Notes are omitted from query output by default. Lifecycle windows
require explicit Logbook and matching status, with start-inclusive/end-exclusive
local dates. Unlogged completions are excluded; historical parent matches do not
reconstruct original assignment. Reads remain non-atomic and may time out.

Area details are supported but positive live-area acceptance is incomplete.
Canceled-positive and historical-parent-positive controls remain synthetic;
positive tag/deadline filters also lack current live controls. Scheduling,
reminders, checklists, headings and repeat rules are not exposed as available.
Unsupported or experimental operations do not downgrade unrelated supported paths.

The isolated 14.3 recurrence experiment is described only as experimental,
not installed, disabled by default, historically synthetic, live-database
unvalidated and unresolved for WAL. It supplies no editing authorization.
No database setting, private reader or inspector dependency was introduced.

## Verification

Final full suite: **384 tests passed = 361 baseline + 23 new**. Focused runs,
repeated suites, SDK scripts and subtests are not added to this total. The
creation regression exercises all 24 destination/field combinations under both
disabled and synthetic enabled policies (48 cases), including execution against
in-memory fixtures only. Real process/global writes were never enabled.

| Command/check | Result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS, 384 tests, no skips. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --fake` | PASS, fourteen tools, stable identity, `tranche19.0`, disabled writes. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_capabilities.py --fake` | PASS, 47 operations, unchanged fourteen input schemas, stable diagnostics, local synthetic enabled policy. |
| Same capability checker with `--live` | PASS in fresh production SDK process; only two diagnostic tool calls, zero task-tool calls, disabled writes. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake` | PASS, including notes search, details and pagination. |
| Same workspace checker with `--live` | PASS; area details INCOMPLETE and area tasks SKIPPED (no area). Selected positive tag/deadline controls absent. |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --fake` | PASS, completion/cancellation windows, adjacent exclusions and pagination. |
| Same lifecycle checker with `--live` | PASS for existing completion: six matches over three pages, adjacent period zero matches, 347 Logbook candidates; canceled-positive INCOMPLETE (no control). |
| `.venv/bin/python -m compileall -q src/things3_everywhere tests scripts` | PASS. |
| `/usr/bin/osacompile` on the three production AppleScripts | PASS; temporary compiled files only. |
| `.venv/bin/python scripts/check_docs.py` | PASS, including new contract/report links. |
| `/bin/sh -n scripts/run_mcp.sh`, `/bin/zsh -n scripts/run_mcp.sh` | PASS. |
| `git diff --check` and whitespace checks on new files | PASS. |

There is no separate formatter, linter or type-check command configured in the
manifest/CI. Existing project checks were used without installing extra tooling.
An intermediate focused run failed because the new test used the wrong synthetic
fixture attribute; the test was corrected. The first full run failed one old
literal `tranche18.0` assertion; updating it for this version bump produced the
passing full run above. No behavioral assertion was removed or weakened.
The new-file whitespace harness initially treated `git diff --no-index`'s normal
difference exit status as a failure; accepting that status only with empty
whitespace diagnostics produced the passing check above.

Privacy/no-dispatch regressions use real service/adapter entry points with
synthetic transports, populated private handoff snapshots and absent-app cases.
They check no adapter/URL/UI/mutation activity from diagnostics, no private IDs,
notes, paths or handoff handles in output, stable identity and fresh descriptor
objects. The complete fourteen tool definitions have the same baseline digest,
including schemas, descriptions, defaults and annotations. A local sample of
25 task-free information calls measured median 0.697 ms, maximum 1.807 ms;
the response was about 26.4 KB. These timings are observations, not guarantees.
Disk hashes retain `startup_disk_only_not_loaded_code` semantics.

## Deployment, remaining limitations and next tranche

Source is ready at `tranche19.0` / package 0.1.0. The already accepted registered
connection was not reconfigured or treated as reloaded by source edits. Finish
handoffs and use a later fresh Codex session for registered Tranche 19 acceptance:
fourteen unchanged schemas, two stable information calls, writes disabled and
the new operation model. Persistent registration remains unchanged.

Live gaps above remain incomplete; capabilities are bounded contract/evidence
descriptions, not runtime health probes, comprehensive combinations acceptance
or a permission grant. Current user data, positive area/canceled controls and
original historical parent assignment are not manufactured for acceptance.

**No Things task was created, edited, completed, canceled, reopened, moved or
deleted.** No private database access, token retrieval, real write opt-in,
persistent setting/registration change, background service, recurrence safeguard
change or isolated-worktree access occurred.

Recommended next: fresh registered Tranche 19 acceptance, then separately scoped
**Tranche 20 — consistent read projections and avoiding unnecessary notes reads**.
No Tranche 20 implementation is included.
