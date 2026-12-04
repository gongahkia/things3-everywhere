# Tranche 33 — native tags and bounded organization reads

Source implementation and read-only verification only. No real Things mutation,
UI navigation, registration change or Tranche 34 implementation is authorized.

## Baseline and preservation

Actual baseline: `tranche32.1`, 20 tools, 59 descriptors, **964 tests passed**
in 100.097 seconds, no failures/errors/skips. HEAD:
`d21030e2660f11e98ded6426bdbc2e189c30b977`, branch `main`. The working tree already
contained unpublished Tranche 31/32 source, tests, scripts and reports. Its indexed,
working and untracked contents were archived with hashes and staged/unstaged
diffs before editing under ignored `.local/tranche33-yq5ufu0v/`. Historical reports
and receipts are retained. The isolated recurrence experiment was not accessed.
No pull, reset, clean, commit, push, registration edit or dependency change occurred.

Tranche 32's Area, direct-Area task and Area-project receipts were reviewed;
all three live controls passed. A repeat project request was rejected by exact
name preflight without another creation. Nothing from those approvals was repeated.

## Native evidence and implementation

The official [AppleScript commands](https://culturedcode.com/things/support/articles/4562654/),
[tag guide](https://culturedcode.com/things/support/articles/2803581/) and
[URL reference](https://culturedcode.com/things/support/articles/2803573/)
were reviewed. The installed dictionary defines genuine tag `tstg`, a read-only
text ID, name, keyboard shortcut, `parent tag`, child tags and read-only to-dos.
Native `make` declares a specifier result. Read-only exact-ID controls passed on
all five existing native tags, with one unique application-tag membership each
and explicit absent parents. No creation result or new-tag keyboard shortcut
has been live-observed; creation receipts are synthetically tested only.

`things_create_tag` accepts only exact `fields.title`, maximum 80 Unicode code
points, nonblank, without commas, line breaks, NUL or surrounding whitespace.
It creates one top-level tag through a fixed JSON-stdin native operation using
the existing AppleScript transport architecture. Unknown fields and parent/item
assignment are rejected. Python/native write opt-ins, explicit execute, shared
service locking, one nonblocking process-local tag attempt and one dispatch
are required. Preview never dispatches, binds a callback or navigates.

Preflight requires complete typed application-tag coverage within 500 objects /
two megabytes of names, native backend availability and valid bounded hierarchy.
Byte-exact duplicates and Foundation case-insensitive compatibility-normalization
collisions block execution. It never selects an existing tag. The native command
rechecks before its sole make. This is non-atomic and is not a name reservation
or global uniqueness guarantee.

The creation specifier supplies the ID directly. Production readback requires
one exact genuine `tstg` application member, exact name and an explicitly absent
parent. Wrong kinds, missing properties, duplicate or conflicting IDs, bad names
and unexpected parents cannot verify. Possible dispatch without reliable receipt
is unknown; acknowledged identity/readback failure is accepted_unverified. Any
valid returned ID is retained. No retry, name-based identity recovery, fallback,
replacement, assignment, repair or deletion is implemented.

The independent `scripts/check_created_tag.applescript` receives `tag_id` and
`fields.title` as JSON stdin. It reads the public interface itself and checks
class, ID, membership count, name and parent absence. It preserves native errors
and stages, with explicit NSString/NSData conversions. Existing independent
Area/task/project verifiers and the Tranche 31 Foundation date correction are
unchanged. Both verifiers may read the same underlying public relationships;
they provide sequential observations, not atomic or independent-source proof.

## Discovery, hierarchy and compatibility

The existing `things_list_collections(kind=tag)` interface exposes ID, exact name
and parent ID/observed absence; no additional tag getter is justified. Its tag
path uses the narrowly scoped native reader, validates types and complete bounded
hierarchy, then retains existing stable-ID ordering, scan/response limits, cursor
TTL and detected-change invalidation. Missing ancestors, self-parenting, cycles
and duplicate/conflicting identities fail without repair. No task notes are read.

Existing item readers retain observed tag-name sets. Direct/project-inherited/
Area-inherited provenance is unestablished. No zero-usage claim or broad task
corpus scan is made. Optional usage summaries are deferred. Global tag rename,
delete, reparent, replacement and retagging remain unsupported. Existing item
creation tag limits, arrays, serialization, existing-name checks and exact-set
verification are preserved; unknown item tags do not invoke tag creation.
`RECURRENCE_UNSAFE`, `SCHEDULING_UNVERIFIED`, all existing creation routes,
manual handoffs and UI approval contracts remain unchanged.

## Verification

**Source-ready.** Final full suite: **1,010 tests passed** in **107.359 seconds**,
zero failures/errors/skips: 46 additional tests over the 964-test baseline. Focused
runs are subsets, not additive counts. Every execution-path fixture substitutes
synthetic transports or replaces all native application events with local handlers;
no native make reaches Things.

All **14 established/new synthetic MCP checkers passed**: mcp, workspace,
capabilities, projections, batch, sorting, lifecycle, scheduling,
scheduled_creation, batch_creation, project_creation, area_creation, ui and
tag_creation. These include callbacks/uncertainty, existing creation routes,
manual handoffs, privacy and native startup. Python compileall, all **12**
AppleScript compilations, shell syntax, **57 Markdown** documentation checks and
`git diff --check` passed. No production timeouts or assertions were relaxed.

The first full run exposed one historical inventory fixture that included the
new tool; excluding only the authorized addition retains its exact old hash.
A separate checker runner initially resolved the virtualenv Python symlink to
its base interpreter and failed imports; correcting that runner used the existing
virtualenv without dependency changes. Initial synthetic fixture-envelope size
handling was corrected without changing production limits. A 500-tag deep-chain
stress control exposed repeated native ancestor traversal; memoizing verified
paths reduced it to 3.074 seconds within the unchanged 10-second synthetic and
15/20-second production budgets. That case is in the final full suite.

Live bounded reads still return exactly five existing tags: Pending, Home,
Errand, Office and Important. Each passed production and independent exact-ID,
unique tstg membership, exact name and absent-parent checks. Their private IDs and
observations are preserved in local evidence. Top-level absence is live-observed;
positive child hierarchy, creation receipts and error paths are synthetic. New-tag
keyboard shortcut/default usage and native global uniqueness are not claimed.
Read-only exact-name Home and case-variant home previews returned TAG_NAME_EXISTS
and TAG_NAME_AMBIGUOUS respectively. The exact future preview had zero exact and
ambiguous matches and only READ_ONLY. Guarded live checks recorded **zero Things
mutations, callback binds, UI actions and task-note reads**. Tag discovery before
and after was identical.

Persistent registration bytes and the staged diff match the entry snapshots.
All 44 protected baseline reports/verifiers/creation/safety/launcher files match
their original hashes. Source-only changes are separately diffed against the
entry archive, preserving all pre-existing unstaged and untracked contents.

## Interface and acceptance boundary

Source schema is **`tranche33.0`**, **21 tools / 59 descriptors**. `create.tag`
replaces `unsupported.create_tag`; hierarchy is represented in existing discovery
metadata, with live top-level/synthetic child coverage distinguished. Compact
tag evidence/provenance strings retain the pre-existing diagnostic byte bound.
The actual registered process remains `tranche32.1`, 20 tools, 59 descriptors,
writes disabled. Its disk-change evidence is not loaded-code identity. Fresh
registered Tranche 33 acceptance remains required; registration is unchanged.

The exact future preview and execute requests are in [native tags](tag-creation.md#future-live-control--unexecuted).
The suggested title has 64 Unicode code points and is valid. Future execution
requires fresh registered acceptance, separate exact authorization, one
process-local write-enabled invocation and both readbacks. No subsequent item
assignment is authorized. The execute request is prepared only, never invoked.

Recommended Tranche 34 scope: bounded explicitly scoped read-only tag usage
semantics, conditional on reliable public coverage and honest provenance limits.
No global index or organization mutations, and no Tranche 34 work, are begun here.


## Files changed relative to the entry snapshot

- Native implementation/integration (10): tag_creation.py and tag_creation.applescript;
  adapter.py, transport.py, model.py, service.py, tools.py, capabilities.py,
  diagnostics.py and workspace.py under src/things3_everywhere.
- Scripts (13): new check_tag_creation.py and check_created_tag.applescript;
  tool/schema inventory updates to check_area_creation.py, check_batch.py,
  check_batch_creation.py, check_capabilities.py, check_lifecycle.py,
  check_project_creation.py, check_projections.py, check_scheduled_creation.py,
  check_scheduling.py, check_sorting.py and check_ui.py.
- Tests (21): new tag_creation_fixture.py, tag_native_fixture.py,
  test_tag_creation.py and test_tag_native.py; fake_server.py and contract_fixture.py;
  inventory/schema updates in test_area_creation.py, test_batch.py,
  test_batch_creation.py, test_capabilities.py, test_details.py,
  test_expanded_project_creation.py, test_lifecycle.py, test_manual_move.py,
  test_native_mcp_startup.py, test_project_containers.py, test_protocol.py,
  test_scheduling.py, test_sorting.py, test_ui.py and test_workspace.py.
- Current documentation (7): README.txt, docs/capabilities.md, docs/operations.md,
  docs/project-creation.md, docs/tranche-15-roadmap.md, new docs/tag-creation.md
  and this report. Historical tranche reports are unchanged.

Complete per-file inventory, entry-relative diff, logs, native dictionary,
read-only observations and unexecuted future requests are private under
.local/tranche33-yq5ufu0v/. No live tag creation has occurred. Stop here; source
readiness does not authorize registered replacement or future creation.
