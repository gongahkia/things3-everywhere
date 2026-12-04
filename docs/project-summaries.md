# Bounded project open-task summaries

Source schema `tranche36.0` extends `things_list_collections`; the inventory stays
22 tools / 60 operation descriptors. Fresh registered acceptance is required.

```json
{"kind":"project","include_open_counts":true,"page_size":100}
```

Each returned project keeps its exact stable ID, name, status, direct area ID and
application-project membership. `open_task_count` counts observed ordinary tasks
whose status is `open` and whose exact ID resolves uniquely in application
to-dos. Project wrappers, completed/canceled tasks and children absent from the
active application collection are excluded. Logged-only projects are excluded.
The project's own status does not substitute for each child's status.

The native reader resolves each project through the existing exact typed scope
resolver. It bounds child references before reading their IDs, statuses, parent
project IDs, classes and modification dates. It resolves every candidate's exact
active ID, rejects ambiguous identities, checks the active class and explicitly
excludes project wrappers. Active ordinary tasks must have the selected direct
project parent. Child columns and project collection metadata are rechecked.
Python validates complete group coverage and rejects duplicate IDs within or
across projects before calculating any public count. No raw native open-status
`count` predicate is trusted as equivalent to these semantics.

No task notes, task titles, tags, deadlines or lifecycle properties are accessed.
Project names are required output. There is no global task enumeration, private
database access, cache, index, listener or background service. Native exact-ID
predicates execute inside Things; their internal implementation is unobservable.

## Coverage, limits and pagination

- At most 500 application projects and **500 aggregate child candidates** across
  all discovered projects, including candidates later excluded from counts.
- The existing two-megabyte summary budget, four-megabyte native transport
  budget, page sizes 1–100, five-minute cursors and eight active walks remain.
- Overflow or invalid/ambiguous evidence returns an error, never partial counts.
  Individual bounded project queries remain available for larger workspaces.
- `open_counts.complete=true` means the entire bounded count scan succeeded.
  `has_more` still describes whether project result pages remain; it must not be
  interpreted as count incompleteness. No response claims global task coverage.
- Every continuation repeats `include_open_counts=true` and the original page
  size. The complete bounded scan is repeated. Changes to project metadata or
  observed child identity, status, parent, active membership or wrapper kind
  invalidate the cursor, even when the numeric count is unchanged.
- Count evidence is hashed into cursors and removed from returned project rows.
  No task records are retained by pagination. The default discovery projection
  remains unchanged except for additive builtin creation-destination guidance.

Consistency is `bounded_rescan_non_atomic`. Sequential observations and
bookending checks cannot establish an atomic snapshot. Transient edits, active
membership changes after observation, and edits after final checks may escape
detection. Counts describe supported observations, not a live subscription.
Existing 15-second Apple Event and 20-second subprocess limits are unchanged;
the candidate bound is not a promise that every maximum-size live scan finishes.

## Inbox identities

Builtin discovery retains native `id` and canonical query `scope` separately.
It adds `creation_destination={"kind":"builtin","id":"Inbox"}` for Inbox and
`creation_destination=null` for other builtin lists. `TMInboxListSource` remains
invalid as a creation destination. Today and Upcoming remain views, not
organizational destinations.

Without `fields.when`, the smallest Inbox preview needs no discovery:

```json
{"fields":{"title":"Example task"},"execution":"preview"}
```

Explicit canonical Inbox, project stable IDs and area stable IDs retain their
existing validation. With `fields.when`, the existing scheduling distinction
still applies: omitted destination supplies no list ID and does not promise
Inbox placement; explicit Inbox conflicts with scheduling. Scheduling execution
remains blocked by `SCHEDULING_UNVERIFIED`. No new writes are authorized.

## Response representation

Both JSON text content and `structuredContent` remain complete and equivalent.
MCP supports text and structured results; duplicating the JSON text is the
installed SDK's standard structured-result behavior and preserves compatibility
with text-oriented clients. This tranche does not claim that two copies are
universally protocol-mandatory. Text JSON whitespace is compacted, with no
removed fields. Existing errors, mutation outcomes, recovery evidence, IDs,
completeness and blockers remain. The new count projection uses concise relevant
limitations instead of unrelated tag, area and lifecycle explanations.

Implementation evidence and measurements: [Tranche 36 report](tranche-36-report.md).
Fresh registered checklist: [acceptance](tranche-36-acceptance.md).
