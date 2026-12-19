# Operation-specific diagnostics (Tranches 19–34)

> Current source: `tranche37d.0`, 30 tools / 70 descriptors. Since the accepted `tranche34.0` candidate, the source added approved task creation, delete and Put Back through Things' Trash, project edits, checklist reads, and Touch ID approval; fresh registered acceptance is pending. Historical evidence below does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

`things_server_info({})` adds `capabilities.operation_capabilities` in source
schema `tranche19.0`; current source is `tranche34.0`. Twenty-two tools and the
version-1 / 60-operation model include `read.tasks` for exact-ID read batches and
`create.batch_preview` / `create.batch_sequential` for small creation batches.
Tranche 20 adds optional task detail
`include_notes` (default true) and documents source-level list projections.
Tranche 22 adds `query.sort`, listing all nine modes, the stable-ID default and
tie-breaker, case-sensitive Unicode title comparison, missing-date placement,
explicit Logbook/status restrictions and bounded non-atomic consistency.
`pagination.query_tasks` binds sort and lifecycle observations to each walk.
Sorting alone leaves lifecycle fields hidden. See [workspace reads](workspace-reads.md).
Tranche 25 is registered and live-accepted for one exact two-project-task batch.
Historical Tranche 26 registered and title-only project live acceptance are
preserved. Registered native Tranche 26 restoration passed on 2026-11-18.
Registered Tranches 28, 29 and 30 acceptance passed on 2026-11-18. Tranche 30
extends manual preparation with typed project movement; live human movement is
still pending separate approval. Source Tranche 31 expands new-project optional
fields; registered and combined-field live Tranche 31 acceptance subsequently passed, including a separately dated read-only independent-verifier recovery. Source Tranche 32 adds native area creation. The manual descriptors distinguish historical handoffs
from synthetic movement verification (`history_live_move_mocked`); clear/cancel
verification also remains synthetic. These
descriptions are neither new probes nor authorization.
Positive canceled sorting remains synthetic. Three `navigate.*` descriptors and
`read.selected_tasks` distinguish UI navigation from read-only selection and data
writes. See [UI context](ui-context.md) for approval, identity and selection limits.
Existing diagnostic fields and permission semantics remain available.
This metadata describes the production MCP contract; it grants no permission.
Identical constraint sets may use `shared_contract` to reference another operation;
resolve that operation’s constraints while retaining the caller’s own authorization
and blockers. Tranche 34 uses this existing convention for batch preview/execution
metadata, preserving the 40,000-byte diagnostic bound and all batch behavior.

No manually constructed Apple Shortcut is required. There is no Shortcuts CLI
route, transport, review record or helper permission in the active MCP. Checklist,
heading, authoritative Start/When and direct/inherited tag provenance reads remain
unsupported or deferred. AppleScript activation_date remains an attributed raw
observation, and `fields.when` remains preview-only under `SCHEDULING_UNVERIFIED`.
See the [native restoration review](native-mcp-restoration.md).

Batch descriptors distinguish preview from separately authorized execution and
describe all-item preflight, supported Inbox/project combinations, scheduled/area
blockers, bounded sequential dispatch, individual verification, partial success,
stop-on-uncertainty and private recovery. The batch never inherits single-task
approval. Capability reads perform no backend probe, task read or receiver bind.
See [creation](destination-creation.md#small-sequential-batches-tranche-25).

## Native areas — Tranche 32

`things_create_area` is the twentieth tool. `create.area` replaces
`unsupported.create_area`, so the descriptor count remains **59**. Its
`preview_supported=true`, supported implementation, process-local write
policy and `synthetically_tested_only` acceptance are separate facts.
`constraints.backend=applescript_make_area` is a native operation, not an area URL.
The complete title-only, typed-ID, duplicate, bounds and recovery contract is in
the tool description and [Tranche 32 report](tranche-32-report.md).

Discovery remains `discover.collections` with area in its allowed kinds; details
remain `read.area`, with positive live coverage unavailable when there are zero
areas. Empty discovery is valid data and never triggers creation. Areas have no
supported status, deadline or notes. No helper setup is required.

Ordinary-task `create.area_title` is distinct from creating an Area container.
Native Area creation and title-only direct-Area task creation passed separate
live controls. These historical receipts are preserved; existing descriptors
still retain their earlier evidence labels. That Stage 3 changed only the
project-in-Area execution contract; its subsequent live acceptance passed. `create.area_optional` remains blocked by
`AREA_FIELDS_UNVERIFIED`.

`create.project_container_area` now describes supported **title-only** exact-Area
execution, with `READ_ONLY` under the disabled write policy and synthetic-only
acceptance. Its `constraints.fields=["title"]` isolates that subset;
`constraints.optional_fields_blocker=PROJECT_AREA_UNVERIFIED` explicitly retains
the gate for every supplied optional field. No extra descriptor is needed:
**22 tools, 60 descriptors**, current schema **`tranche34.0`**. This compact conditional
metadata retains the existing diagnostic byte bound. Preview explains typed
Area and reverse project-membership verification requirements. Full contract:
[project creation](project-creation.md), [Stage 3 report](tranche-32-stage3-report.md).
Persistent writes remain disabled; source support, authorization, registered
acceptance and live acceptance are separate.

## Native tags — Tranche 33

`things_create_tag` is the twenty-first tool. `create.tag` replaces the old
`unsupported.create_tag`, so the descriptor count remains **59**. Its supported
implementation, preview availability, process-local write policy and synthetic
acceptance remain separate. `constraints.backend=applescript_make_tag` and
`top_level=true` describe the subset; `organization=unsupported` excludes global
rename, deletion and reparenting. All unlisted operations remain unsupported.

`discover.collections.constraints.tag_hierarchy=checked;live_roots` describes
bounded graph validation with positive live top-level coverage only. Children and
anomalies are synthetically tested. Tranche 33 added no extra tag getter; Tranche 34 adds the scoped usage tool below.
Tag-related evidence/provenance strings are compacted to retain the existing
40,000-byte diagnostic bound; no bound is increased. Observed name sets retain
unestablished direct/inherited provenance. Full contract: [native tags](tag-creation.md).

Registered `tranche32.1` and all three Tranche 32 live controls passed after their
source reports. Those historical reports and receipts are preserved. Tranche 33 subsequently passed registered and one separately approved live native
tag creation control, including production and independent readbacks. A fresh
registered `tranche34.0` runtime subsequently passed bounded controls. For v0.1.0
the owner accepts [Classification B evidence equivalence](v0.1.0-release-gate.md);
raw same-connection declaration parity remains unavailable. Historical creation descriptors
retain their earlier evidence labels; they are not new health probes.

## Scoped observed tag usage — Tranche 34

`things_tag_usage` adds one descriptor, `read.tag_usage`: **22 tools / 60
operations**, schema `tranche34.0`. Authorization is explicitly read-only,
independent of write opt-in and recurrence. The selected tag must resolve by exact
ID to one genuine `tstg` application member. Complete bounded tag metadata and
native Foundation collision checks bind its current name/hierarchy to the scan.
Unknown/wrong-kind IDs, conflicting names, invalid hierarchy or unavailable
properties return errors before task counts.

The operation reuses workspace scope validation, status/deadline/Logbook windows,
ordinary-task identity, ordering and the same five-minute cursor engine. Two
notes-free scope scans bracketed by tag evidence detect observed changes, without
claiming an atomic snapshot. Summary is default; optional pages contain only ID
and status. Counts and coverage never imply global usage, direct assignment,
UI-filter equivalence or hierarchy expansion. Area means direct tasks only;
Logbook excludes unlogged completed items. Overlapping builtin counts cannot be
summed into a unique global total. No cache, index, listener or background scan.
See [tag usage](tag-usage.md) for exact contracts, limits and acceptance plan.

## Schema and interpretation

The model has `version: 1`, `tools` (tool name to operation-key array), and
`operations` (operation key to descriptor). Each descriptor has three independent
dimensions, plus `evidence_scope`, `preview_supported`, `execution_blockers` and
operation-specific `constraints`:

| Dimension | Bounded values | Interpretation |
| --- | --- | --- |
| `implementation` | `supported`, `preview_only`, `blocked`, `unsupported`, `experimental_not_installed` | Production implementation, independent of current write policy. `blocked` operations may still support previews. |
| `authorization` | `read_only`, `explicit_user_action`, `process_local_write_opt_in`, `blocked_regardless_of_write_policy` | Requirement, not evidence that a user approved anything. |
| `acceptance` | `live_verified`, `synthetically_tested_only`, `implemented_live_unverified`, `not_implemented` | Evidence bounded by `evidence_scope`; never every field combination or every scope. |

`synthetically_tested_only` marks behavior established by synthetic controls
without a positive live control for that claim. `implemented_live_unverified`
highlights an implemented production path whose live placement/detail acceptance
is explicitly incomplete, such as a direct area. Both retain their acceptance gaps.
Historical receipts are descriptive evidence, not probes performed on each call.

For example, `create.project` is `supported` / `process_local_write_opt_in` /
`live_verified`, with evidence restricted to one title-only and one combined-fields
request. With disabled writes its `execution_blockers` contains `READ_ONLY`;
`preview_supported` remains true. A write-enabled process removes only that policy
blocker. The agent still needs a separate, explicit user-authorized request and
`execution="execute"`. There is deliberately no aggregate `can_write` boolean.

Read `tools[tool_name]` and select the applicable operation and constraints before
acting. Do not infer that every variant is available from one successful variant.
An unlisted operation is unsupported. An empty blocker list describes known policy
gates, not a health check, eligible destination, lock, approval or execution receipt.
`backend_probe` explicitly says operation health was not probed. App detection is
separate from Automation access and per-operation runtime errors. An empty area
collection is valid data and does not make other reads or creation unsupported.

## Creation

| Operation key | Backend and fields | Notes limit | Execution and acceptance |
| --- | --- | --- | --- |
| `create.inbox` | AppleScript; required title, optional notes/existing tags/date-only deadline | 20,000 Unicode characters | Preview supported; authorized process-local execution required. Historical Inbox acceptance preserved. |
| `create.project` | Official Things URL; required title, optional notes/existing tags/date-only deadline | 10,000 Unicode characters | Preview supported; separate execution authorization required. One title-only and one combined-fields request live-verified. |
| `create.area_title` | Things URL; supplied title only | 10,000 URL backend limit, no supplied notes in this profile | Implemented execution requiring authorization; positive live placement incomplete because no eligible area existed. |
| `create.area_optional` | Things URL preview; title and any optional field | 10,000 Unicode characters | Preview-only; `AREA_FIELDS_UNVERIFIED` persists with write opt-in. Execute rejects with `UNSUPPORTED_CREATION_COMBINATION` after policy validation. |

Supplied empty notes/tags still count as supplied optional fields in an area
request. `create.scheduled` separately describes preview-only `fields.when` (`today`
or YYYY-MM-DD), URL routing and `SCHEDULING_UNVERIFIED` under both write policies.
No executable creation profile accepts scheduling, checklist, heading,
repeat rules, deadline clearing or new tag names. Not all permitted combinations
are live-verified. URL creation uses a correlated callback, exact stable-ID
content read-back and direct placement checks. Inbox uses stable-ID content and
Inbox placement verification. These checks do not justify retrying uncertain writes.
Diagnostics neither discover destinations nor validate current tag existence.

## Existing tasks and manual fallback

`existing.rename`, `existing.replace_notes`, `existing.change_deadline`,
`existing.replace_tags` and `existing.complete` support previews. Automatic
execution is `blocked` / `blocked_regardless_of_write_policy` with
`RECURRENCE_UNSAFE`, even under a separately constructed write-enabled policy.
Preview constraints report `preview_notes_fetch=false`; previews require identity
and recurrence metadata, not original notes. Execute-mode full baselines and
verification are unchanged. Production AppleScript cannot establish safe nonrepeating eligibility. No
capability descriptor bypasses the existing safety checks.

The supported manual operations are rename, replace notes, change deadline, clear
deadline, complete, cancel and project movement. The workflow is **prepare → approved reveal → human edit → verify**.
Preparation reads a bounded process-local snapshot. Reveal requires separate
explicit user approval and changes navigation only. The human edits in Things;
verification compares the exact ID without dispatching an edit. It does not prove
who made the change or establish recurrence eligibility. Sessions expire and are
consumed according to the existing [handoff contract](manual-handoff.md).
The three existing `manual.*` descriptors list `clear_deadline`, `cancel` and `move` and
separate their synthetic verification evidence from historical live handoffs.
The deadline-clearing contract is:
value must be omitted, the original deadline must be observed present, an absent
deadline returns inconclusive without a session, and verification expects null
while preserving title, full notes, observed tags and status. Their historical
live evidence does not cover a completed clear-deadline handoff; this variant is
synthetically tested only. `unsupported.clear_deadline` describes automatic
clearing only. Manual cancellation requires omission of `value` (including null)
and an observed initial open status. Already canceled returns `ALREADY_CANCELED`
without a session; completed returns `INITIAL_STATUS_NOT_OPEN`. Verification
requires explicit canceled status on the same typed ID through the existing
guarded active/Logbook reader, preserving title, full notes, observed tags and
deadline. Completed, disappearance, deletion, unavailable reads, a date or Logbook
membership alone cannot satisfy it. No cancellation date is required. Fresh-source
read-only preparation passed; positive live canceled verification remains absent.
`unsupported.cancel` describes automatic cancellation only.

Movement requires an omitted `value` and an exact typed
`destination:{"kind":"project","id":"EXISTING_PROJECT_ID"}`. Only open projects
are eligible. Other operations reject destination, including explicit null.
Preparation privately snapshots the full supported task fields and direct parent;
typed source/destination membership must agree. Two bounded complete observations
must agree, without claiming atomicity. An already-matching direct project is
`ALREADY_IN_DESTINATION`, inconclusive without a session. Reveal revalidates
contents, parent and destination before its one separately approved show attempt.
Verification consumes before reading and reports `placement_verified`,
`content_fields_preserved`, `observed_tags_changed` and `overall_verification`.
Observed tag differences are explicit and block a complete `verified` outcome;
the reader cannot establish direct/inherited provenance. Full title, notes,
deadline and open status are required. No movement dispatch exists.
`manual.prepare.constraints.move` records project-only support, synthetic move
verification, non-atomic revalidation and inconclusive changed tags. Historical
`manual.*.acceptance=live_verified` is scoped to earlier handoffs, not a live move.
`unsupported.move` now describes automatic movement only. Read-only source
preparation passed; live human movement and fresh registered acceptance remain
pending. See [manual movement](manual-handoff.md#manual-project-movement-tranche-30).

At Tranche 33 the descriptor count stayed 59 because manual operations share preparation, reveal
and verification descriptors. No public tool or automatic mutation is added.
Manual tag changes remain deferred. Deletion is unsupported. Automatic cancel, reopen,
move, automatic deadline clearing, appended notes and other unimplemented changes remain
unsupported; they are not automatic alternatives to the blocked operations.

## Reads and discovery

Operation descriptors cover Today/Inbox, legacy open-title search, exact-ID
ordinary task details, optional parent IDs, typed project and area details,
collection discovery, scoped AND queries, notes search, tags, deadlines, Logbook,
lifecycle projection/windows, historical parents and pagination. `read.tasks`
adds ordered 1–25-ID read-only batches, notes off by default, optional direct
parents, explicit item-local/batch-level errors and bounded non-atomic consistency.
Its descriptor exposes request/record/notes/data/result/time/parent bounds; see
[batch reads](batch-reads.md). Live evidence covers registered Tranche 21 open,
project and Logbook controls; direct-area positives remain incomplete.

Important bounds are reported at the corresponding operation rather than as a
global availability verdict:

- Legacy calls default to 50 results, maximum 100, without cursors. Notes are
  omitted from list/search output and backend reads by default; exact task details
  include notes by default. `include_notes=false` on task details excludes source
  notes reads, including with `include_parent=true`. The constraints report
  `notes_output_default`, `notes_fetch`, combined parent projection and fail-closed
  projected duplicate behavior. See [read projections](read-projections.md).
- Project details omit notes unless requested. Area details are implemented,
  but lack positive live-area acceptance; area notes are unsupported.
- Notes search requires an explicit scope and case-sensitive Unicode substring.
  It searches after summary filtering and before pagination: at most 100 notes,
  20,000 characters each, 512 KiB UTF-8 aggregate. Output notes stay omitted by
  default. Live evidence covers Upcoming controls, not every scope/continuation.
- Tags match all exact observed names without inherited expansion; deadline
  bounds are inclusive local dates. Positive filter acceptance is synthetic.
- History and lifecycle dates require explicit Logbook. Paired local-date
  windows are start-inclusive/end-exclusive and require matching completed or
  canceled status. Completion has positive/negative live controls; a positive
  canceled control remains unavailable. Unlogged completions are excluded.
- Historical parent filters match exact observed project or direct-area IDs,
  not original assignment. Positive historical parent retention is unverified.
- Pages default to 25, maximum 100; 500 native candidates, 2 MB summary envelope,
  eight active walks and five-minute single-use process-local cursors. Native
  lifecycle selection precedes the candidate cap; other filters follow it.
  Reads rescan and reject detected changes; they are non-atomic. Overflow is an
  explicit error, not a successful partial or empty result.

See [workspace reads](workspace-reads.md) for the full query contract. Scheduling,
reminders, checklists, headings and recurrence-rule operations are unavailable
through this production bridge, irrespective of vendor interfaces elsewhere.

## Experimental boundary and derivation

`experimental.recurrence_inspector` describes the historical isolated Tranche
14.3 experiment only: experimental, not installed in this production MCP,
disabled by default, no live database validation, unresolved WAL compatibility
and no editing authorization. Its synthetic evidence is historical, not a new
inspection or retest. No database opt-in setting is added. Ordinary reads and
supported creation are independent of that experiment.

The model derives creation routing/blockers from `validation.creation_support`,
notes limits from the shared `creation_notes_limit`, current policy blockers from
`WritePolicy.require`, tool fields/manual operations/defaults from existing tool
schemas, and workspace budgets/scopes/lifecycle names from existing constants.
Acceptance scope is explicit historical evidence, not inferred from support.
Regressions compare claims against all 24 creation field/destination combinations
under both policies, production recurrence rejection, manual synthetic edits,
history validation, limits, privacy and every pre-existing definition, excluding only the authorized batch addition and read projection changes.

Diagnostics perform no task read, UI operation, URL dispatch, private database
access or mutation. They retain instance/start identity and return fresh metadata
on repeated calls. Source disk hashes remain startup disk evidence and do not
prove loaded-code identity. Production capability metadata also remains
descriptive when a test injects a synthetic adapter.

## Verification and release

`scripts/check_capabilities.py --fake` and `--live` use fresh SDK stdio sessions,
call only `things_server_info` twice, compare the 22 schemas and verify
model semantics. They also construct a local immutable synthetic enabled policy;
they never enable the live process or change environment/registration settings.
Existing synthetic MCP/workspace/lifecycle checkers remain separate.

Registered Tranche 24B acceptance passed before Tranche 25 development. At that
checkpoint the connection remained `tranche24b.0` with seventeen tools and 55
descriptors while source `tranche25.0` had eighteen tools / 57 descriptors.
These historical states do not describe the accepted v0.1.0 candidate.
Neither a standalone SDK check nor a disk hash establishes registered acceptance.
No persistent registration change is needed. Historical reports remain intact:
[Tranche 19](tranche-19-report.md), [Tranche 20](tranche-20-report.md),
[Tranche 21](tranche-21-report.md), [Tranche 22](tranche-22-report.md).

Navigation and selected-context evidence: [Tranche 23](tranche-23-report.md).

## Activation observation

`read.activation_date` maps to `things_get_task`, `things_get_tasks` and
`things_query_tasks`. It describes the opt-in public AppleScript property, local
ISO timestamp format, explicit missing state, error-on-unavailable contract, and
independent notes projection. Live evidence covers source property/projection
agreement on existing tasks and registered Tranche 24A projection acceptance;
it does not claim UI Start/When equivalence, automatic rollover, reminder support or recurrence
identification. Filtering and mutation are false. Existing `unsupported.schedule`
still describes existing-task scheduling as unsupported. `create.scheduled` is
a separate preview-only new-task profile; existing executable fields stay unchanged. See [scheduling observations](scheduling-observations.md).

## New project containers (Tranches 26 and 31)

`things_create_project` maps to `create.project_container_title`,
`create.project_container_fields` and `create.project_container_area`. Title and
optional-field profiles are implemented and synthetically tested, with only the
disabled-policy `READ_ONLY` blocker. All eight title/notes/existing-tags/date-only
deadline subsets are supported, including explicitly empty notes/tags. The Area profile supports supplied title only. Its optional-field blocker
remains `PROJECT_AREA_UNVERIFIED` under both write policies. Shared unfiled
constraints refer to the title descriptor. `unsupported.create_project` is removed; existing project
renaming, deletion and other mutations are not added. Current source inventory: 22 tools and 60 descriptors, including scoped tag usage and native Area/tag creation.

Historical title-only live acceptance remains preserved; unfiled combined-field execution passed Tranche 31 live acceptance; Area-project
acceptance remains explicitly synthetic.
Area absence and zero children
are observed postconditions, not promises inferred from omitting URL parameters.
The title duplicate scan covers bounded application projects and typed project
references among Logbook entries; it does not include Trash or all-device history.
Batch acceptance metadata now records only the separately approved Tranche 25
two-project-item combined/defaults control. It does not establish Inbox, scheduling
or area batch acceptance. See [project creation](project-creation.md).

## Tranche 35 release hardening

Public schema remains `tranche34.0`: 22 tools, 60 descriptors. Current manifests
include exact descriptions, input schemas, annotations and operation descriptors
with canonical hashes. Native read children receive writes disabled even from an
opted-in parent; callback framing and missing-resource diagnostics are hardened.
No mutation/navigation scope is added. [Release gates](release-readiness.md),
[historical report](tranche-35-report.md) and [registered checklist](tranche-35-acceptance.md)
keep historical source compatibility, current standalone parity and unavailable
historical registered declarations distinct. Historical receipts retain their
original evidence scope.
The [current release-gate record](v0.1.0-release-gate.md) records the owner's
Classification B decision without claiming exact raw registered parity.

| Operation group | Current boundary and evidence |
| --- | --- |
| Inbox/project task creation | Explicit approval and process-local opt-in; historical accepted controls retained, execution paths rechecked synthetically. |
| Direct-Area tasks / project-in-Area | Supported title-only combinations; optional fields remain guarded where unverified. Historical exact controls are not repeated. |
| Native Area / native tag creation | Exact typed ID, unique membership and independent receipt checks; current diagnostics may retain older acceptance labels. No new live creation in Tranche 35. |
| Task batches | Small sequential Inbox/project batches; all-item preflight, stop-on-uncertainty, no rollback/retry. |
| Scoped query / sorting / Logbook lifecycle | Explicit scopes, stable ties, matching history/status/date windows, bounded non-atomic reads; canceled positives remain synthetic where unavailable. |
| Exact-ID / batch / hierarchy discovery | Typed membership and bounded notes projection; notes must be explicitly disabled on default exact single-task reads when not needed. |
| Tag usage | Exact tag plus explicit supported scope; observed-name matching, no global count/hierarchy expansion/provenance claim; positive cursor controls synthetic without a natural live fixture. |
| Existing task changes | Guarded human handoffs; automatic edits remain blocked by RECURRENCE_UNSAFE. |
| UI context | Read-only previews/selection supported; navigation independently requires explicit user intent. No navigation in this tranche. |
| Scheduling | Optional activation date is observed metadata; scheduled creation remains preview-only under SCHEDULING_UNVERIFIED. |

## L1 lifecycle and L2 exact-ID membership evidence

The L1 personal-library run created three owned fixtures and closed its ledger
after moving each fixture to Things Trash through the native UI. The exact IDs
were confirmed from Things links and are kept in the external fixture ledger,
not this capability record. L1 read evidence and the L2 follow-up are classified
separately:

| Behavior | Evidence class | Result |
| --- | --- | --- |
| Create one project and two duplicate-title ordinary tasks; exact IDs differ and project placement agrees | Native-verified and registered MCP-verified | Accepted in L1. |
| Read each task and both as a batch; read the project’s children and the two Logbook lifecycle states | Registered MCP-verified | Accepted in L1; completion and cancellation remained associated with the original exact IDs. |
| Complete task A and cancel task B; inspect and move only those fixtures and their project to Trash | Native-verified | Accepted in L1 through exact-ID Things UI actions; Trash was left intact. |
| Project-filtered Logbook query with `include_notes=false` | Registered MCP-verified | L2 returned zero candidates scanned for the exact fixture project in 2.6 seconds. This does not establish Trash membership. |
| Exact-ID `include_membership` positive Trash projection | Synthetic-only | Projection tests cover `trash: present`; L2 returned `not_observed` for all three known trashed controls and the fabricated ID. |
| Exact Trash membership for tasks or projects through the public AppleScript bridge | Unsupported / unverified | The task reader could not observe Trash membership. The membership tool does not inspect trashed project containers. |
| Distinguish a trashed task from unsupported type using `things_get_task` alone | Unsupported | The existing active/Logbook lookup reports `ITEM_KIND_UNSUPPORTED` for trashed task IDs. This is a scope/error-mapping limitation, not proof of entity kind or deletion. |
| Nonexistent fabricated task ID | Registered MCP-verified within active/Logbook lookup | `NOT_FOUND`; membership remained `not_observed` in each queried scope, so it is not an all-store absence claim. |

`not_observed` is not absence, deletion, or a Trash classification. Inconclusive
membership and unavailable observations must stay distinct from known absence.
See [the L2 native-read review](l2-native-read-review.md) for exact probe
outcomes, the dictionary boundary, and the bounded L3 plan.
