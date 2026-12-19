# Bounded observed tag usage — Tranche 34

> Current source: `tranche37d.0`, 30 tools / 70 descriptors. Since the accepted `tranche34.0` candidate, the source added approved task creation, delete and Put Back through Things' Trash, project edits, checklist reads, and Touch ID approval; fresh registered acceptance is pending. Historical evidence below does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

Source `tranche34.0` exposes **22 tools / 60 operation descriptors**. The existing
21 public tool contracts remain unchanged. `things_tag_usage` is read-only and
requires no write opt-in or recurrence classification. Historical registered
Tranche 33/native tag creation acceptance is preserved. A fresh Tranche 34
runtime subsequently passed bounded read controls; the owner accepts
[Classification B evidence equivalence](v0.1.0-release-gate.md) for v0.1.0.
Exact raw declarations from the embedded connection remain inaccessible.

## Why one additional tool

`things_query_tasks` already matches exact observed names via `tags_all`, reports
bounded match/scan counts and paginates summaries. It does not establish native
tag-object identity, offer a content-free summary, count matching statuses or
bind tag name/hierarchy changes to continuation. The new tool adds those cohesive
observations while reusing `WorkspaceReads`, `filters_value`, `history_value`,
`matches`, `sorted_tasks`, typed native scopes and the existing cursor engine.
It does not duplicate scoped task selection or introduce another cursor system.

## Request

```json
{
  "tag_id": "EXACT_EXISTING_TAG_ID",
  "scope": {"kind": "area", "id": "EXACT_EXISTING_AREA_ID"},
  "include_items": false
}
```

Required: exact native `tag_id` and `scope` with exactly `kind`/`id`. Builtin IDs
are Inbox, Today, Anytime, Upcoming, Someday or explicit Logbook (English only).
Project/Area IDs must resolve through supported typed application collections.
No omitted scope, `all`, free-text tag substitute, raw predicates or execution
mode is accepted. Unknown fields are rejected at every public object boundary.

Optional:

- `include_items`: boolean, default false. True returns only stable task IDs and
  observed statuses, never titles, tag sets or notes.
- `page_size`: 1–100, default 25, used for explicit item pages. Summary-only calls
  allocate no walk and have `count=0`, `has_more=false`, `next_cursor=null`.
- `cursor`: repeat original arguments plus the returned cursor. Requires items.
- `expected_tag_name`: exact previous observed name, up to 20,000 Unicode code
  points. A mismatch returns `TAG_CHANGED` without counts, even without a cursor.
  Without this field, a new independent call binds the current observed name;
  there is no persistent memory of prior calls.
- `filters`: existing status, inclusive `deadline_from`/`deadline_through`, paired
  `completed_from`/`completed_before`, paired `canceled_from`/`canceled_before`,
  `project_id` or `direct_area_id`. Lifecycle windows require matching status and
  explicit Logbook. Historical parent filters require Logbook; both parent
  filters cannot be combined. Names, title filters, notes filters and scheduling
  are deliberately absent. All supplied filters AND with observed tag equality.

A completed-work question:

```json
{
  "tag_id": "EXACT_EXISTING_TAG_ID",
  "scope": {"kind": "builtin", "id": "Logbook"},
  "filters": {
    "status": "completed",
    "completed_from": "2026-11-01",
    "completed_before": "2026-12-01"
  },
  "include_items": true,
  "page_size": 25
}
```

## Identity and native semantics

The installed dictionary defines tag `tstg`, read-only ID, exact name, parent tag,
child tags and a read-only to-do element. Ordinary tasks, projects and Areas expose
observed tag collections. A tag's to-do element does not itself establish bounded
single-scope coverage or direct/inherited provenance, so it is not used to scan
all usage. The official [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents native tag collections and hierarchy. The official
[tag guide](https://culturedcode.com/things/support/articles/2803581/) describes
UI inheritance and filtering. Neither provides a documented provenance selector
that proves the task AppleScript collection equals every direct or UI-effective
assignment. No such equivalence is claimed.

Before task scanning, the existing native tag reader resolves the exact ID and
requires genuine `tstg`, one application-tag membership, exact returned ID/name
and an explicit parent observation. Complete bounded tag metadata validates unique
IDs and the full parent graph. Byte-exact duplicate names and other names that
collide under native Foundation compatibility/case comparison reject the count.
Name comparison for task matches remains exact Unicode equality; collision
normalization never changes returned names or expands task matches.

The tag read is repeated after two agreeing scoped summary scans. A mismatch
fails without counts. Collection and selected-tag observations must agree, or
`INVALID_RESPONSE` is returned. Parent/ancestor metadata participates in the
cursor digest; no tag ancestry expansion is performed. Lookup is by ID only,
without title-based recovery or using an existing tag as a substitute.

## Response and count definitions

A successful result includes:

- `tag`: exact ID/name/parent, `kind=tag`, `class_code=tstg`, `typed_matches=1`,
  `membership=application_tags`.
- `scope`: exact selected kind/ID. Scope names are not fetched or inferred.
- `filters`: normalized user filters.
- `observations.candidate_tasks`: validated ordinary-task candidates in the
  supported scope, after any native lifecycle date window and before filters.
- `observations.observed_tag_matches`: those candidates exposing the exact tag
  name before optional status/deadline/historical-parent filters.
- `observations.matching_tasks` / `matched_count`: total matching candidates after
  every filter, across the complete bounded observation, before pagination.
- `observations.matching_by_status`: open/completed/canceled counts among those
  filtered matches. Counts sum to `matching_tasks`.
- `count` / `observations.returned_items`: current page entries, zero for summary.
- `scanned_count`, `scan_cap`, `truncated=false`, stable-ID ordering, normal
  `has_more`/`next_cursor`, cursor lifetime and explicit limits.
- `coverage.scope_complete=true`, `candidate_scan_complete=true`,
  `global_complete=false`. `selection` distinguishes the entire supported scope
  from a native date window. Completeness is relative to that selection, not all
  historical or global usage. On failure there is no success object or count.
- `consistency=bounded_rescan_non_atomic`, `tag_semantics=observed_native_tag_set`,
  `provenance=direct_inherited_unestablished`,
  `hierarchy=observed_parent_no_match_expansion`, `notes_state=not_accessed`.
- `mutated=false`, `ui_action_attempted=false`, explicit limitations; `items`
  appears only on opt-in and contains objects with `id` and `status` only.

No task content appears in summary output. The existing bounded summary reader
transiently reads candidate titles, tags, dates and parent metadata internally;
it reads no notes and returns none of those task contents for this tool. Task
records are not persisted in cursor state or diagnostics. `--summary` also omits
tag names and item IDs from CLI output.

## Scope coverage and relationships

- Builtins are individual named views, potentially overlapping. Never sum them
  into a global unique usage total.
- Project scope is the existing active ordinary-task membership, excluding the
  project container itself, logged-only tasks and unsupported wrappers.
- Area scope contains direct Area tasks only. It excludes assigned projects and
  all their children. There is no implicit organizational rollup.
- Logbook must be explicit and excludes completed items awaiting logging. Native
  local half-open date selection happens before the cap; status remains required.
  Current parent IDs never establish original historical assignment.
- Task/project/Area observed tags, organizational parents and native tag parents
  are distinct facts. A project/Area tag is not counted as a task match and does
  not automatically propagate into its children's observed collections.

For container questions use `things_get_collection` separately with notes off.
It reports that selected container's observed tags and, for projects, its current
Area relationship. A future container-usage summary could return one explicit
container's identity and observed-name match in a separate contract; it should
not overload ordinary-task counts. No additional container tool is implemented.

## Limits, consistency and failures

Existing limits are retained: 500 native candidates per selected scan, 2,000,000
bytes per validated summary scan, page size 1–100, eight concurrent walks, and
300-second single-use process-local cursors. Tag metadata separately has the
existing 500-tag / two-megabyte-name native bound and validated summary budget.
Usage bodies are capped at 2,000,000 encoded bytes; serialized MCP results,
including both content copies, at 4,000,000 bytes. Native JSON transport remains
4,000,000 bytes; 15-second Apple Event / 20-second subprocess timeouts are unchanged.

Oversized scopes or summary/output budgets fail explicitly (`SNAPSHOT_LIMIT`,
`PROPERTY_LIMIT` or `INVALID_RESPONSE` at the applicable boundary). No silent
truncation, partial totals, fictional zero matches or complete-coverage claim is
returned. Filters other than native date windows cannot evade the candidate cap.

Continuation binds request, selected tag identity/name, complete tag hierarchy and
all scoped summary observations. Detected changes reject with `COLLECTION_CHANGED`;
expiry/replay/other-process cursors retain existing distinct errors. Failed usage
observations retire an attempted cursor. Cursor state stores request/digests,
offset and expiry, not fetched task/tag associations. No persistent cache, global
index, file watcher, polling, scheduled scan, listener or background service exists.

Sequential reads are not atomic: transient/reverted edits and changes after the
final read can escape detection. Complete bounded counts mean complete coverage
of the successfully observed supported selection, not an immutable snapshot.
No direct/inherited classification, UI-filter equivalence, global usage total,
usage-based deletion eligibility or automatic retry is inferred.

## Fresh registered acceptance plan — read only

Use a fresh Codex CLI client loading the unchanged persistent read-only MCP
registration. The old cached `tranche33.0` connection cannot accept Tranche 34.

1. Inspect actual registered declarations: retain all 21 old tools and the exact
   new read-only schema. Require `tranche34.0`, 22 tools / 60 descriptors.
2. Call `things_server_info` twice: stable instance/start identity, disabled writes,
   no Shortcuts integration or unexpected handoffs. Disk hashes are not acceptance.
3. Resolve the existing accepted tag by exact ID through one bounded usage call
   in the supplied accepted Area; compare genuine `tstg`, unique membership,
   exact name and absent parent with the independent read-only tag verifier.
4. Require a complete empty/zero-match control with explicit candidate and total
   counts. If an existing positive match is available in that same selected scope,
   inspect it notes-free and compare an explicit bounded item page. Otherwise
   report positive live coverage unavailable; do not manufacture a match or crawl.
5. Reject wrong-kind project/Area scope and unknown tag IDs. Use
   `expected_tag_name` for a safe mismatch rejection without renaming anything.
6. Review limits and completeness fields. Real over-limit/changed-cursor controls
   are conditional on naturally available data; use source synthetic coverage
   where no live fixture exists. Do not mutate to invalidate a cursor.
7. Require summary-only output free of task content, opt-in ID/status pages,
   `notes_state=not_accessed`, explicit provenance/coverage limitations and no
   callback, UI or mutation dispatch. Confirm persistent writes still disabled.

Stop after read-only registered acceptance. No tag creation, assignment, pending
manual operation or Tranche 35 work is authorized by this plan.
