# L2 native read correctness review

## Exact-ID Trash membership

The installed Things scripting dictionary describes `list` as containing to-dos,
and `project` as a to-do subtype. To-dos expose status, completion date and
cancellation date. The public dictionary also has an `empty trash` command, but
it exposes no Trash-specific entity class or direct Trash-membership property.
The dictionary therefore establishes ordinary task and lifecycle vocabulary,
not a supported exact-ID Trash contract. Things' public AppleScript guide
describes open/completed/canceled status and Logbook behavior; its help page
describes recovery of deleted Mac items from Trash ([AppleScript guide](https://culturedcode.com/things/support/articles/4562654/),
[Trash help](https://culturedcode.com/things/support/articles/2967034/)).

The registered `things_get_tasks` declaration already exposes
`include_membership`, reporting exact-ID observations for Application, Logbook
and top-level Trash to-do collections. This option does not expand trashed
containers to inspect project children. No public contract for observing a
trashed project was found.

Read-only registered MCP probes used the three exact IDs in the closed L1
fixture ledger and one fabricated ID. Notes were disabled. Individual task
reads for both trashed task IDs returned `ITEM_KIND_UNSUPPORTED`; exact project
lookup returned `ITEM_KIND_UNSUPPORTED`. A batch with membership enabled
returned `not_found` task lookup outcomes for all four IDs, while membership
was `not_observed` in Application, Logbook and Trash for every ID. The fabricated
ID returned `NOT_FOUND` in the single lookup and `not_found` in the batch. The
project-filtered Logbook query for the exact fixture project returned zero
matches and scanned zero candidates.

L1 separately established through exact Things Share → Copy Link IDs and native
UI that the three controls had been moved to Trash. Their L2 MCP membership
observations nevertheless remained `not_observed`. This is direct evidence
that the current registered native reader cannot confirm Trash for these known
controls. It does not establish that the Trash query itself is false or that
the IDs are absent.

The existing single-task lookup searches active and Logbook task membership.
Its typed lookup maps a failed active/Logbook membership check to
`ITEM_KIND_UNSUPPORTED`; thus a trashed task ID can receive the same outcome as
a genuine wrong-kind ID. That error is not evidence that the ID denotes an
unsupported entity. The batch reader instead returns `not_found` when its
task lookup misses, while the separate scope map remains `not_observed`. That
outcome is also scoped to the reader and must not be read as all-store absence.
For projects, typed `things_get_collection` does not inspect Trash at all.

The UI confirmed that the L1 fixtures were in Trash, but the L2 native exact-ID
Trash observation did not. Supported scripting semantics for distinguishing
active, Logbook, Trash, wrong type, nonexistent ID and unavailable observation
are therefore **not established**. Active and Logbook task reads remain
distinguishable through their supported scopes and task status. `NOT_FOUND`
means only that the active/Logbook exact task lookup returned no task. The
current contract does not provide an all-store nonexistent classification.
There is no evidence to represent unsupported or inconclusive observation as
known deletion or absence. The accepted `things_get_tasks` schema is unchanged;
any revised `ITEM_KIND_UNSUPPORTED`/`NOT_FOUND` semantics require compatibility
review before implementation.

## Logbook coverage and candidate budget

L1's broad Logbook request exceeded the 500-candidate bound. The bound is an
intentional resource budget applied to native candidates before later
application-side filters. The current AppleScript query applies native date
windows and exact `project_id` selection before materializing candidates and
enforcing the cap. The L2 project-filtered query returned `scanned_count: 0`,
`matched_count: 0`, `truncated: false`, and `scan_cap: 500`; it completed in
2.6 seconds. This is consistent with the fixtures having already been moved
to Trash and is not positive Trash evidence.

The broad-query failure is the expected outcome when the selected Logbook scope
contains more candidates than the resource budget without an early native
filter. It is not evidence of an enumeration failure. Filters applied after
the candidate cap cannot rescue an overbroad scope. Do not raise the cap. The
smallest useful optimization is already present: select the exact project or a
paired lifecycle date window in the native predicate before the cap, then use
the existing exact-ID and paginated reads. Unfiltered Logbook coverage remains
bounded and may return `SNAPSHOT_LIMIT`.

## Evidence classification

| Behavior | Evidence class | L2/L1 result |
| --- | --- | --- |
| Task creation, duplicate IDs, project placement, completion and cancellation | Native-verified | L1 exact-ID UI and Share → Copy Link observations. |
| Task details, batch reads, project children and lifecycle status | Registered MCP-verified | L1 accepted exact-ID and scoped reads before cleanup. |
| Task exact-ID Trash membership | Unverified / inconclusive | The L1 controls were in Trash by UI evidence; L2 registered membership returned `not_observed`. |
| Project exact-ID Trash membership | Unsupported | The registered membership option only probes to-do collections; project lookup is not a Trash reader. |
| Positive `trash: present` projection and found/missing shaping | Synthetic-only | Covered by `test_membership_projection_on_found_and_trashed_ids`; no positive native Trash result. |
| Current native project-filtered Logbook short-circuit | Registered MCP-verified | Exact fixture-project query completed with zero candidates scanned. |
| Unfiltered Logbook walk beyond 500 candidates | Unsupported by budget | It returns `SNAPSHOT_LIMIT`; this is not a complete query result. |
| Fabricated ID absent from active/Logbook lookup | Registered MCP-verified, scoped | Returned `NOT_FOUND`; no claim about every Things store scope. |

## L3 recurrence investigation plan

No SQLite observer was invoked and no Things database was opened for L2. A
separate authorization is required before the following bounded, read-only
experiment:

1. Pin the reviewed Things build and schema; reject any build, table, column or
   type mismatch before querying data. Open a read-only consistent snapshot,
   with query-only mode, a short time budget and no writes.
2. Inspect only a separately approved small set of exact active, nontrashed task
   and direct-parent IDs (maximum 10 tasks, each with at most one heading and
   one project parent). The L1 controls are in Trash and cannot establish a
   positive ordinary-task recurrence classification.
   Bound result rows and bytes; return only identity, kind, lifecycle/Trash
   markers, recurrence-marker presence, template links, and direct ancestry.
   Do not read titles, notes, tags, checklist text or unrelated task rows.
3. For an ordinary task, require positively observed native ordinary markers
   and an explicitly absent template relationship. If it has a heading, verify
   that exact heading's parent project. Verify the exact project record and
   determine the project's own recurrence role. Missing, conflicting or
   malformed parent evidence stays `unknown`.
4. For a recurring occurrence, resolve the exact template ID to a positively
   observed repeating template and check the reviewed recurrence markers and
   compatible recurrence mode. A bare null template link is insufficient;
   stopped repetitions may leave copies whose recurrence history is otherwise
   ambiguous.
5. Record schema/build identity, query scope, exact selected IDs, normalized
   marker values, classifications and failure codes without task content.
   Compare with separately captured native UI observations for only those
   approved IDs. Do not change Things items. Stop on schema drift, unsupported
   markers, identity conflict, timeout, oversized result or inconsistent
   snapshot; never turn an incomplete observation into `non_repeating`.

The minimum evidence for ordinary task update/completion is a verified exact
task identity with positive `non_repeating` evidence, plus verified direct
ancestry (including the heading-to-project hop when present) and the exact
project's recurrence role. A repeating project makes its task a
`repeating_project_member`; any unknown role, missing parent or conflict keeps
existing-task writes blocked. `recurrence_evidence.py` already fails closed on
unobserved template/parent links and conflicting project ancestry.
`migration.py` additionally requires both task and project classifications to
be `non_repeating`, an open task and project, and verified flat structure.
`adapter.py` still blocks existing-task writes with `RECURRENCE_UNSAFE`, while
`safety.py` requires `task.recurrence == "none"`. L3 should validate whether the
bounded observer evidence can safely satisfy these existing boundaries before
any policy or write-path change is proposed.
