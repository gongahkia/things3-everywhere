# Tranche 23 — explicit navigation and selected-task context

## Registered Tranche 22 acceptance

2026-11-17: **REGISTERED TRANCHE 22 ACCEPTED** before Tranche 23 edits.
The actual registered MCP in this freshly launched Codex session exposed exact
`tranche22.0`, fifteen tools, disabled writes, stable repeated instance/start
identity, operation-specific descriptors, all nine sort modes and the unchanged
`stable_id_asc` default. This is registered-client evidence, not a source SDK proxy.

Bounded replacement discovery found an existing twelve-task project. Complete
default, title-ascending and title-descending reads had identical exact-ID
membership; default IDs and both title directions matched their contracts.
A four-item title-ascending walk continued over three pages and equaled the
complete sorted result, establishing sorting before pagination. Reusing a
cursor with a different sort returned `CURSOR_INCOMPATIBLE`.

An existing one-day Logbook window contained sixteen completed tasks. Ascending
and descending completion sorts preserved IDs and stable same-day ties. The
window automatically projected its filtered completion date; a separate sort-only
query confirmed dates remained hidden without a window or explicit projection.
Default responses omitted notes and an explicit-notes page included them.
No tasks were manufactured and no UI or mutation operation was called.
Positive deadline/canceled sorts and cross-day lifecycle ordering remain live
incomplete, as in the preserved Tranche 22 report; synthetic coverage remains.

## Repository baseline and preservation

Work stayed in `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`.
Initial branch `main`, clean tree, HEAD
`74f119546abeec58cedaf75d852da7eb61e3a8aa`.
The manifest, launch script, CI, supplied repository instructions, Tranche 15
roadmap/audit, Tranche 21/22 reports, tools, typed identities, transport, manual
reveal, read projections, runtime diagnostics and synthetic fixtures were inspected.
There is no Makefile, configured formatter, linter or separate type-check command.
No dependency installation or new framework was needed.

Actual baseline:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

**497 tests passed**, no skips. All 117 tracked baseline files were copied and
hashed under ignored `.local/tranche23/baseline/`. Dependencies, historical tranche
reports and the handoff implementation are byte-identical to their saved baseline.
Existing ignored receipts were preserved. No pull/reset/clean/commit/push, worktree
merge, persistent write setting, registration change or background service occurred.
The isolated Tranche 14.3 worktree was not accessed.

## Public API investigation

Installed Things **3.24.1**, build **32401504**, was inspected using `/usr/bin/sdef`.
Its application exposes a read-only `selected to do` element. `selected to do`
(`tslt`) inherits `to do` (`tstk`), including the read-only stable `id` property.
Projects (`tspt`) also inherit `to do`; this explains why a task-shaped wrapper
must not be accepted solely by its class. Areas use `tsaa` and inherit list identity.
The dictionary exposes `show` (`THGSshow`) with an item specifier.

The [official AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents plural `selected to dos`, task reveal/selection in its list and
project/area sidebar navigation. The
[official URL show command](https://culturedcode.com/things/support/articles/2803573/#show)
accepts stable IDs for these targets and more. AppleScript covers the requested
kinds, so no URL fallback was implemented. Automatic fallback would introduce a
second navigation attempt. No `show`, `edit` or `activate` was executed live.

Stable-ID resolution precedes showing: tasks use guarded ordinary active/Logbook
membership, projects and areas use their typed application collections. Exact
IDs/classes/match counts are checked. Multiple selections are supported by the
public plural collection and synthetic fixtures. Selection is accessible through
the application rather than requiring activation. Known-task background selection
acceptance remains separately recorded below. Actual foreground behavior after
showing is **unverified**; treat focus as potentially changed.
The public interface provides no independent selection-accessibility signal.
A successful empty collection establishes only no selected to-dos; a reported
failure is returned as an error, never converted into empty success.

## Navigation contract and approval boundary

`things_show_item({kind,id,execution="preview"})` supports task/project/area.
Preview validates ID, resolves exactly one correctly typed target and returns the
proposed UI action, explicit-intent blocker, `mutated=false`,
`ui_action_attempted=false` and `retry_safe=false`. It reads no notes and performs
no UI action. Missing, wrong-kind, duplicate or mismatched targets return sanitized
structured errors instead of a successful preview. Preview is not a lock or approval.

For a later independently approved operation, `execution="show"` resolves again
and sends exactly one documented `show`, without activation/editing/title search/
URL fallback. Acknowledgment returns `outcome="shown"`; uncertain dispatch or lost
receipt returns an unknown outcome with no automatic retry. It does not establish
independently observed focus or selection. `mutated=false` means no Things data
modification, distinct from a UI action.

MCP annotations: navigation is **not** a pure read (`readOnlyHint=false`), is
non-destructive (`destructiveHint=false`), and disallows retry assumptions
(`idempotentHint=false`). `navigate.task/project/area` require explicit user intent,
independently of `THINGS_ALLOW_WRITES` and recurrence. The caller must establish
user intent from the conversation; the server cannot authenticate it. There is
no permission boolean, permanent navigation opt-in or recurrence bypass.

Manual handoff state is not involved. Existing expiry, conflicts, one-use reveal,
verification and edit instructions are unchanged. Shared fixed identity/projection
helpers are reused; no fake session or token consumption is introduced.

## Selected-context contract and privacy

`things_get_selected_tasks({include_notes=false})` returns zero to 25 ordinary
tasks, exact IDs, count, notes/selection states, `ui_dependent=true`,
`bounded_non_atomic` consistency and limitations. No arbitrary selected project/
area support is added. An empty result means `no_selected_to_dos`, not no selected
collection. Oversized selections fail without truncation or partial results.

Native `tstk`/`tslt` checks are followed by exact ordinary active/Logbook membership
and explicit project/area exclusion. Every selected ID resolves to one canonical
task, whose projected row is read and checked. Selected reference identity is
checked again afterward. Missing/duplicate selected IDs, duplicate underlying
matches, unsupported kinds, mismatched rows, stale references and inaccessible
properties reject the entire call. No title-based ID reconstruction occurs.

Selection is sampled on invocation, without a watcher, polling, activation,
selection changes or window opening. A stopped Things app is rejected before
launch. The tool remains read-only. Observations and subsequent properties are
sequential and non-atomic; user changes can escape observation, including changes
immediately after a read. Selection order has no new visual-order guarantee.

Default source projection never reads notes, returns no notes key and does not
substitute empty strings. Explicit notes preserve Unicode and multiline content.
Bounds reuse existing task checks: 20,000 characters per note, 512 KiB aggregate
UTF-8 notes, 200,000 encoded bytes per entry, 2,000,000 response bytes and 4,000,000
serialized MCP result bytes including both text and structured copies. Errors are
sanitized. Selected IDs, content and notes are not stored in diagnostic logs or
runtime metadata. CLI summaries omit target/selection IDs.

## Verification

**537 tests passed = 497 baseline + 40 new**, no skips. Focused reruns, subtests
and SDK checks are not counted again. The exact command was:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

| Verification | Outcome |
| --- | --- |
| Full Python suite | PASS, 537 tests, no skips. |
| `scripts/check_mcp.py --fake` | PASS, seventeen tools, stable identity, disabled writes. |
| `scripts/check_workspace.py --fake` | PASS, typed scopes, notes search, filters and continuation. |
| `scripts/check_lifecycle.py --fake` | PASS, completion/cancellation windows and exclusions. |
| `scripts/check_batch.py --fake` | PASS, all projection combinations, 25 IDs and mixed outcomes. |
| `scripts/check_sorting.py --fake` | PASS, ordering, filtering, lifecycle projection and cursors. |
| `scripts/check_capabilities.py --fake` and `--live` | PASS, seventeen schemas, 53 operations, stable identity, no task reads. |
| `scripts/check_projections.py --fake` | PASS; positive Inbox comparison INCOMPLETE because the synthetic Inbox is empty. |
| `scripts/check_ui.py --fake` | PASS, typed previews, simulated show, selected notes projections, no real UI actions or handoff sessions. |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS. |
| `/usr/bin/osacompile` on every production/script source | PASS, all six sources; no live navigation/mutation script executed. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 42 Markdown files, relative links/fences/hygiene. |
| `sh -n scripts/run_mcp.sh`, `zsh -n scripts/run_mcp.sh` | PASS. |
| `git diff --check`, new-file whitespace checks | PASS. |
| Selected-task live read | PASS, one user-prepared ordinary task, independent registered ID, default/explicit notes and background focus observations. |
| Saved-baseline hashes | PASS, dependencies, historical reports and handoff implementation preserved. |

No configured formatter, linter or separate type-check command was skipped.
No Linux test run was performed locally; macOS native tests ran without skips.
Sanitized counts-only receipts are preserved under ignored `.local/tranche23/`.
New coverage exercises typed targets, wrong kinds/wrappers, duplicate/exact IDs,
preview/show dispatch counts, timeout uncertainty/no retries, approval metadata,
empty/multiple/maximum/oversized selections, `tstk`/`tslt`, projection privacy,
Unicode notes, budgets, malformed/stale/permission failures, source non-mutation,
MCP serialization bounds and preservation of all fifteen previous definitions.

Native instrumented tests extract the production handlers and replace public
AppleScript calls with synthetic objects/recorders. They assert that no application
reference remains before running. The production dispatch branch records zero
show calls for preview, one for show, no retry after a simulated timeout and
no launch when stopped. These automated tests never navigate real Things.
Existing regression coverage retains Tranches 16–22, creation, manual sessions
and recurrence safeguards.

Intermediate checks found stale fifteen-tool inventory expectations in existing
checkers/tests and two fixture mistakes (a nonexistent fixture method and a loop
reference needing `contents`). A manually copied compatibility digest was corrected
by deriving it directly from the saved baseline. These were verification defects;
no production safety assertion was removed or weakened. The original Tranche 19
compatibility lock remains, with only the two new tools excluded, and an additional
lock checks the exact complete fifteen-tool Tranche 22 definitions.

## Live evidence and release boundary

Read-only source previews passed for the existing Dev Roadmap project and one
ordinary task. Things reported `frontmost=false` before and afterward, with zero
show attempts. No eligible positive area was manufactured. Navigation execution
has compile/synthetic evidence only, as explicitly authorized for this tranche.

The initial bounded source observation returned zero selected to-dos, omitted
notes, and reported Things `frontmost=false` before and after. This established
background empty-selection behavior, not a claim about selected collections.

The user subsequently supplied a screenshot of an existing selected ordinary task.
A bounded registered title search found exactly one exact title match and stable
ID; registered exact-ID details independently matched the screenshot's nine-character
notes. The new source reader then returned exactly that ID and the same non-note
fields as an independent singular read. Default selection output omitted notes;
explicit notes returned the actual nine-character content unchanged. Things
reported `frontmost=false` before and after, and the agent sent no UI action.
**Single selected-task live identity and notes-projection acceptance passed**, with
Things in the background. Native kind/membership guards ran successfully; the
public result does not expose whether the accepted class was `tstk` or `tslt`.
The initial empty observation preceded the user's prepared control; this was not
a watcher or polling. Counts-only receipts contain no selected IDs, titles or notes.

Positive multiple-selection acceptance remains **INCOMPLETE live**, with synthetic
coverage through 25 tasks and oversized rejection. Selected project/area controls
were not manufactured. Background positive single selection is verified; actual
foreground behavior after show remains unverified.

A final read-only navigation preview passed for the user-selected, independently
identified task. This is the prepared later show control: use that exact stable
ID with `{"kind":"task","id":"VERIFIED_SELECTED_ID","execution":"show"}`
only after a separate explicit navigation request/approval. The Dev Roadmap project
preview is another existing candidate. Neither preview grants navigation approval.
No show was executed; the task's approved read context does not approve navigation.

Current source is `tranche23.0`, package 0.1.0, **seventeen tools**, and **53
operation descriptors**. The registered process remains Tranche 22; source disk
drift does not mean loaded Tranche 23. A fresh client is required for registered
Tranche 23 acceptance. Registration was not changed. No Tranche 24A implementation,
private database access, recurrence experiment integration or real Things data
mutation occurred. Reads cannot attribute unrelated user/device changes.

## Changed files

| Files | Purpose |
| --- | --- |
| `src/things3_everywhere/ui.py` (new) | Navigation request validation and bounded selection response checks, reusing exact-ID batch projection/budget validation. |
| `adapter.py`, `transport.py`, `things.applescript` in the same package | Fixed typed preview/show and selected-context operations, dictionary preflight, sanitized UI uncertainty and limits; shared guard reuse. |
| `service.py`, `tools.py`, `model.py`, `server.py`, `cli.py` | Two public tools and typed seam, dispatch, explicit UI instructions/annotations, serialized result bound and private summaries. |
| `capabilities.py`, `diagnostics.py` | Three navigation descriptors, selected read descriptor, accepted Tranche 22 evidence and schema `tranche23.0`. |
| `tests/test_ui.py`, `scripts/check_ui.py` (new) | Focused synthetic Python/native/SDK verification; checker has no live mode. |
| `tests/fake_server.py` | Synthetic public-interface responses for both new tools. |
| `tests/test_batch.py`, `test_capabilities.py`, `test_details.py`, `test_lifecycle.py`, `test_projections.py`, `test_protocol.py`, `test_sorting.py`, `test_workspace.py` | Authorized schema/inventory expectations, with all behavioral regressions retained. |
| `scripts/check_batch.py`, `check_capabilities.py`, `check_lifecycle.py`, `check_projections.py`, `check_sorting.py` | Seventeen-tool inventory expectations only. |
| `README.txt`, `docs/ui-context.md` (new), `capabilities.md`, `workspace-reads.md`, `read-projections.md`, `batch-reads.md` | Current contracts, approvals, empty/ambiguous selection, projection and release boundary. |
| `docs/tranche-15-roadmap.md`, `tranche-15-capability-audit.md`, this report | Roadmap/current evidence and completion record; historical reports untouched. |

**Tranche 23 is source-ready**, with positive multiple-selection and area live controls
incomplete and navigation execution deliberately untested live. No automatic
mutation, recurrence eligibility change, private database access, registration
change, live navigation or Tranche 24A work was performed. Final branch and HEAD
remain `main` / `74f119546abeec58cedaf75d852da7eb61e3a8aa`; the working tree
contains the intended uncommitted changes.

## Revalidation and recommended next tranche

The repeated completion request found the existing uncommitted Tranche 23 work
on the same branch and HEAD; it did not start from a new clean 497-test baseline.
Two further registered information calls reconfirmed Tranche 22, fifteen tools,
disabled writes, stable identity and all nine sorting modes. The original live
sorting and user-prepared selection receipts above remain the acceptance evidence;
selection was not polled or changed for this revalidation.

Revalidation passed the full **537-test** suite with no skips, all eight synthetic
MCP checkers, fresh source capability diagnostics, Python compilation, all six
AppleScript compilations, 42-document validation, shell syntax and diff checks.
The projection check retains its explicitly incomplete positive Inbox control
because that synthetic collection is empty. All 23 protected baseline files
remain unchanged. No additional implementation or live navigation was performed.

Recommended next: use a fresh client for **registered Tranche 23 acceptance**,
preserving the distinction between registered and source SDK evidence. After
that, separately scope **Tranche 24A — activation/scheduling read semantics** from
the Tranche 15 roadmap. Tranche 24A was not implemented. Live navigation remains
a separate optional approved test, not a prerequisite for read-only acceptance.
