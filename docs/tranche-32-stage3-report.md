# Tranche 32 Stage 3 — title-only projects inside exact existing Areas

## Outcome and baseline

Source implementation and read-only verification; **no live project creation is
authorized or performed**. New schema `tranche32.1` keeps 20 tools and 59 operation
descriptors. Only `things_create_project` changes its documented execution subset.
Fresh registered acceptance and a separately approved live control remain pending.

Entry branch: `main`; HEAD: `d21030e2660f11e98ded6426bdbc2e189c30b977`.
The working tree already contained unpublished Tranche 31/32 changes and native
Area/independent-verifier files. They were snapshotted before editing. Baseline:
**929 tests passed**, zero failures/errors/skips, in 80.945 seconds. No pull,
reset, clean, commit, push, dependency update, registration edit or recurrence
worktree access occurred. Historical reports and private receipts are preserved.
Private evidence is under ignored `.local/tranche32-stage3-jjhqybyc/`.

Stage 1 receipt `.local/tranche32-live-area-d1zk9r8r/final-acceptance.json`
records one native Area creation, production/independent verification and disabled
persistent writes. Stage 2 receipt
`.local/tranche32-stage2-4plzfu_m/final-acceptance.json` records one direct-Area task,
exact callback ID, `tslt`, direct/raw membership one, Inbox zero, no project parent,
both verifiers passing and receiver/process shutdown. No historical operation
was repeated. Those separate approvals grant no Stage 3 authority.

## Current bounded live observations

The existing Area `CZVfdy7MgQ6zNZncTFGroR` resolves once as genuine `tsaa` in
application Areas, with exact name
`Things3 Everywhere Tranche 32 area acceptance — 20261118 — 4f908a`.
Current observed tags: `[]`; direct task count: **1**; assigned application-project
count: **0**. These counts were fetched again, not copied from earlier acceptance.

Existing ordinary task `FcYCw4QvLLt4FZUHU91iHx` remains open with direct Area ID
`CZVfdy7MgQ6zNZncTFGroR`, no project parent, one raw/direct Area membership and
zero Inbox membership. Default registered detail reads omitted notes; the exact
synthetic task's supported production placement readback accessed only that task.
No unrelated task notes were scanned. Parent observations agree. No UI action or
mutation was dispatched. Later read-only evidence is retained separately.

## Official route and supported subset

The [official Things URL reference](https://culturedcode.com/things/support/articles/2803573/)
documents `add-project` with exact `area-id`, which takes precedence over `area`,
and one created-project ID returned as `x-things-id`. Values are percent encoded.
The existing builder already emits the correct parameter and now admits execution
only when `area_id` is supplied with **exactly `fields.title`**. It never substitutes
a name, sends `list-id`, schedules, reveals, adds children or assigns a parent later.
There is no `update-project` or create-then-move path.

Unfiled projects retain every existing title/notes/tags/deadline subset. With an
Area, any supplied optional field remains preview-only under
`PROJECT_AREA_UNVERIFIED`, including explicit `notes=""`, `tags=[]`, each deadline
and all combinations. Unsupported scheduling, recurrence, status, reminders,
children, raw parameters and unknown fields remain rejected.

The normalized request preserves the exact Area ID. Preflight uses supported
application-Area lookup and requires one exact genuine `tsaa`, valid stable ID,
name and `application_areas` membership. Missing, ambiguous, wrong-kind, malformed
or disappearing destinations stop before dispatch, without unfiled fallback.
Destination and duplicate project-name checks are repeated immediately before
the sole dispatch. If the final recheck fails, any already-bound receiver closes. Names never reconstruct or substitute identity.

## Production and independent verification

The callback must identify exactly one valid project ID. Production readback
requires one actual `tspt` application-project member at that exact ID; generic
ordinary-task wrappers cannot qualify. Content must match exact title, empty
notes, empty observed tags, absent deadline, open status and zero child tasks.
Unexpected observed inherited tags also fail; provenance is not invented.

Area placement requires both the project's fetched direct Area ID and a second
bounded reverse-membership scan of application projects. Every scanned member
must be an actual `tspt` with unique identity. A present parent must be `tsaa`.
Exactly one project at the callback ID must have the requested Area parent.
The destination Area is resolved before and after the scan. Missing properties,
wrong or conflicting parents, duplicate identities, zero/duplicate matching
memberships, malformed evidence and a disappearing Area cannot verify success.

Area does not declare a `projects` element in the installed dictionary. A bounded
read-only `projects whose area is targetArea` probe failed with -1700 coercion;
no production code depends on that predicate. The supported equivalent uses at
most 500 application projects and their direct Area properties, as the native
Area counter already does. This is a separate sequential observation of the
**same public relationship**, not an independent data source or an atomic snapshot.
It excludes Trash and arbitrary historical projects; edits after the final read
can escape detection. Positive live project-in-Area readback remains unverified.

The independent `scripts/check_created_project_container.applescript` takes JSON
stdin with `project_id`, `fields`, and optional `area_id`. It retains exact `tspt`
identity, complete contents/defaults, unfiled Area absence and zero-child checks.
With `area_id`, it independently reads typed `tsaa` identity and performs its own
bounded reverse-project scan; it does not consume production observations.
The corrected Foundation deadline comparison from Tranche 31 remains unchanged.
The verifier is read-only, and a scripting error must stop live acceptance.

## Safety, metadata and uncertainty

Preview remains default and grants no approval. Every actual creation needs
separate exact-request approval, process-local `THINGS_ALLOW_WRITES=true` and
explicit execute. Persistent registration remains read-only. The existing bounded
correlated callback receiver, canonical URL guard, one-dispatch state, process-local
attempt/write locks and private exact-ID recovery are reused without retries.
No fallback, follow-up assignment, correction, repair, deletion, cleanup or
replacement is introduced. Production timeouts and budgets are unchanged.

An uncertain dispatch or absent callback stays `unknown`. Acknowledged IDs with
failed typed identity/content/Area membership stay `accepted_unverified`, with
any valid callback ID retained privately. Never infer an ID from the title or
repeat creation to compensate for unavailable verification.

`create.project_container_area` now has supported implementation, synthetic-only
acceptance and policy-specific `READ_ONLY`. `constraints.fields=["title"]` and
`constraints.optional_fields_blocker=PROJECT_AREA_UNVERIFIED` preserve the other
Area combinations' execution gate without adding a redundant descriptor. Current
inventory is 20 tools / 59 descriptors. The diagnostic size assertion remains
below 40,000 bytes; no size/time limit is relaxed. Existing unfiled live acceptance
labels, `RECURRENCE_UNSAFE` and `SCHEDULING_UNVERIFIED` remain unchanged.

The currently connected registered process still reports `tranche32.0`, instance
`18488c862ff097b46542c30f8ec54a75`, writes false. New source/CLI `tranche32.1` is
not acceptance of that older process. A fresh Codex client must separately accept
the new schema and description; persistent registration is not modified.

## Verification results

- Complete final suite: **964 tests passed**, zero failures, errors or skips,
  in **123.897 seconds**. This is the 929-test baseline plus 35 new tests; focused
  and repeated runs are not added to that total.
- All **13 established synthetic MCP checkers passed**, including expanded
  project creation, native Area creation, direct-Area task creation, callbacks,
  recovery, identity, workspace reads, manual handoffs, lifecycle and pagination.
- All **10 AppleScript files compiled**. Python compilation, launcher shell
  syntax, documentation link/fence/hygiene validation and `git diff --check` passed.
- New synthetic coverage includes every optional Area-field subset (including
  empties), exact typed preflight, missing/disappearing/wrong-kind/duplicate Areas,
  canonical `area-id`, success/timeout/conflicting callbacks, exact-ID recovery,
  wrong/missing/changing parents, duplicate/raw membership, malformed/unavailable
  native evidence, ordinary-task/project confusion, inherited-tag mismatches,
  unexpected children and independent deadline/default comparisons. All execution
  tests use synthetic adapters or mocked native/URL transports.
- Instrumented production-service and production-CLI previews agree exactly:
  `things_url_add_project`, exact requested `area-id`, zero duplicate names or
  ambiguous history matches, `supported_for_execution=true`, only `READ_ONLY`,
  `id=null`, `mutated=false`. Optional Area notes retain their separate blocker.
  Saved full normalized preview: private `source-preview.json`; CLI preview:
  `cli-things_create_project.json`; future request and production/independent
  postconditions are saved beside them.
- Read-only guards forbade mutation methods, callback entry/socket binding and
  navigation; recorded **zero creation dispatches, zero callback binds and zero
  UI actions**. A separate read-only run of the production native reverse scan
  correctly returned zero project matches for the existing ordinary task ID.
  The existing Area remains one direct task / zero assigned projects.
- Final registered diagnostics remain `tranche32.0`, the same instance, 20 tools,
  59 descriptors and writes false. No new registered or live Stage 3 acceptance
  is claimed. Persistent config hash, manifests, lockfile, historical Tranche 31/32
  reports and HEAD remain unchanged. No live project was created.

Intermediate failures are preserved in private logs: the synthetic independent
fixture initially converted dictionary objects incorrectly; the expanded metadata
initially exceeded the unchanged diagnostic byte bound; the historical schema
normalizer was applied twice; and an expanded MCP checker reused a terminal
synthetic timeout clock. Fixture/normalization/checker corrections and compact
metadata resolved these without relaxing production postconditions or limits.
The first complete run had 964 tests with two harness failures; it is not the
final passing count and is not added to focused counts.

## One future live acceptance proposal — not executed

Exact read-only preview candidate:

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 32 Stage 3 project acceptance — 20261118 — 4f908a"
  },
  "area_id": "CZVfdy7MgQ6zNZncTFGroR",
  "execution": "preview"
}
```

The future execution request has identical fields/Area ID and only changes
`execution` to `execute`. It remains **unapproved**. Reconfirm duplicate-name
uniqueness and current exact typed Area identity immediately before any separately
authorized execution. Expected new project: genuine unique `tspt`, exact callback
ID/title, empty notes/tags, absent deadline, open status, zero children, exact
direct Area and one reverse project membership in the genuine typed Area.

Preserve the production receipt. Independently pass only the actual callback
ID as `project_id`, this exact title in `fields`, and the exact Area ID to the
independent script. Both verifiers must agree. Unknown or accepted-unverified
requires stopping and preserving evidence, with read-only exact-ID inspection;
no replay, replacement or corrective mutation. First accept registered
`tranche32.1`, then obtain separate approval for that one exact creation. Only
after this live control passes should Stage 3/Tranche 32 be closed and a separate
Tranche 33 scope considered. No Tranche 33 work is started here.

## Files changed relative to the entry snapshot

The following lists this tranche's delta, excluding earlier unpublished changes.

- `README.txt`
- `docs/capabilities.md`
- `docs/destination-creation.md`
- `docs/operations.md`
- `docs/project-creation.md`
- `docs/tranche-15-roadmap.md`
- `docs/tranche-32-stage3-report.md`
- `scripts/check_area_creation.py`
- `scripts/check_capabilities.py`
- `scripts/check_created_project_container.applescript`
- `scripts/check_project_creation.py`
- `scripts/check_scheduling.py`
- `src/things3_everywhere/adapter.py`
- `src/things3_everywhere/capabilities.py`
- `src/things3_everywhere/diagnostics.py`
- `src/things3_everywhere/project_creation.py`
- `src/things3_everywhere/things.applescript`
- `src/things3_everywhere/tools.py`
- `src/things3_everywhere/transport.py`
- `tests/contract_fixture.py`
- `tests/fake_server.py`
- `tests/independent_project_fixture.py`
- `tests/project_area_native_fixture.py`
- `tests/project_container_fixture.py`
- `tests/test_area_creation.py`
- `tests/test_area_placement.py`
- `tests/test_batch_creation.py`
- `tests/test_expanded_project_creation.py`
- `tests/test_independent_project_verifier.py`
- `tests/test_lifecycle.py`
- `tests/test_native_mcp_startup.py`
- `tests/test_project_area_creation.py`
- `tests/test_project_area_native.py`
- `tests/test_project_containers.py`
- `tests/test_protocol.py`
- `tests/test_sorting.py`
