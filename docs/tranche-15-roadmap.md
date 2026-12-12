# Tranche 15 — ranked expansion roadmap

## Active roadmap — local Things MCP (2026-12-04)

The immediate product is a reliable local stdio MCP for Things 3 on the personal
Mac, usable from local Codex through the existing launcher. Things is the
authoritative task store. Once dependencies are installed, stdio startup and
local tools work independently of VPS services, remote authentication,
replication and ingestion. Authorized URL-based creation uses its existing
bounded loopback callback. Remote synchronization is on hold. Keep the
[M4A–M5C infrastructure and tests](observation-tranches.md) for reference.
The [cloud architecture](architecture.md) describes deferred work.

### P0 · Runtime, registered Codex and fixture operations

M6A.1 verified macOS 26.5.2 build 25F84 on arm64, Things 3.24.1 build 32401504,
the locked CPython 3.11.16 environment, and the installed AppleScript dictionary.
`doctor` and `health` passed with writes disabled. The CLI established Automation
for its launcher and returned the expected misses for generated task and project
IDs. Exact-ID count probes reached Logbook and Trash for to-dos. Typed project
filters in those lists returned errors. All 83 dictionary-dependent tests and
76 targeted offline tests passed, as did a synthetic fixture-ledger CLI smoke.
Live fixture creation, cleanup and registered Codex on this checkout remain open.

First accept a fresh local Codex stdio connection using the repository launcher
with `THINGS_ALLOW_WRITES=false`. Check the loaded schema, advertised tools and
operations, and two consistent `things_server_info` responses. Reconnect to a fresh
instance and verify Automation through that launcher with a generated exact-ID miss. Compare
the available registered declarations with the local manifest and record any
schema details the host does not expose. Use a separately approved fixture run
for ownership, cleanup and a ledger reopen during an interrupted workflow.
[Mac setup](mac-setup.md) · [Registered acceptance baseline](tranche-35-acceptance.md)

### Local capability acceptance matrix

P1 establishes reliable reads. P2 covers UI context, human changes and creation.
P3 covers restricted or missing capabilities. Each tool receives a current local
Codex disposition for its supported operations, with explicit gaps where a live
control is unavailable. Historical native evidence applies to the recorded route
and conditions. A dictionary term, preview, synthetic pass and a live exact-ID
readback each provide different evidence. The current [runtime contract](operations.md)
includes historical Area and tag receipts with their original scope. Fresh
client acceptance and the outstanding [interactive checks](approved-creation.md)
remain separate.
[Current tool declarations](../src/things3_everywhere/tools.py) · [Capability evidence](capabilities.md)

| Priority and tools | Evidence and current boundary | Next local acceptance |
| --- | --- | --- |
| P0 · `things_server_info` | Historical registered metadata and current task-free CLI diagnostics. Current Codex registration pending. | Checks above, including writes disabled and sanitized errors. |
| P1 · `things_get_task`, `things_get_tasks`, `things_get_collection` | Historical ordinary task, batch and typed project positives. Current CLI misses confirmed. Positive current Area lookup remains open. | Use known fixture IDs for positive, missing and wrong-kind results, parent IDs, notes projection and status across lifecycle changes. Verify exact Area details during a later Area tranche. |
| P1 · `things_query_tasks`, `things_list_collections` | Historical registered scoped reads, pagination, sorting, notes and completed Logbook windows. Positive canceled history, historical parent filters, and several tag/deadline combinations have synthetic evidence. Project open-count discovery is bounded and non-atomic. | Run a fixture-project query across two pages and verify order, scope, status and continuation. Probe completion and cancellation in Logbook if the fixtures log naturally. Use a disposable library for discovery that would expose unrelated names. Cover Area, notes, tag and deadline combinations with later shared fixtures. |
| P1 · `things_search`, `things_today`, `things_inbox` | Historical native reads. Search is open-task title matching. The convenience lists return bounded slices of real views. | Search by the fixture run label and compare exact IDs. Exercise populated Today/Inbox in a disposable library or with an explicitly approved bounded scope. |
| P1 · `things_tag_usage` | Historical empty native scope; positive matching and nonempty cursor continuation have synthetic coverage. Observed tag names carry no direct/inherited provenance. | Reuse a later tagged fixture for a positive, an unmatched control and continuation. |
| P2 · `things_get_selected_tasks`, `things_show_item` | Historical native single selection. Multi-selection and standalone `show` still need live controls. | Select the exact fixture pair and check both IDs. Exercise task and project show once each with explicit UI intent and check the selected ID. Check Area show when a fixture Area exists. |
| P2 · `things_prepare_manual_change`, `things_reveal_manual_change`, `things_verify_manual_change` | Historical rename, notes and deadline handoff evidence. Cancellation and movement lack full current native verification. | Reuse a planned lifecycle transition for a separately approved handoff. Check one reveal, exact-ID before/after, unrelated fields and one-use verification. Reopen or restart only at a planned boundary and verify an expired or lost session fails closed. |
| P2 · `things_create_task`, `things_create_tasks` | Historical Inbox/project task creation, title-only direct Area placement and a two-task project batch. Execution requires per-run authorization and write opt-in. Optional Area fields and scheduled execution remain blocked. | After teardown is proven, prefer one exact title-only request through an existing route. Independently verify the returned ID and placement. Reuse later fixtures to cover optional fields and batch order; exercise uncertainty and recovery failures synthetically. |
| P2 · `things_create_task_approved` | Historical physical Codex form controls used synthetic Things data. Production integration is disabled. | Finish registered form, field display, refusal, cancellation, expiry and timeout evidence with synthetic backing. A single Inbox task is the first production control after a separate activation decision and physical approval. |
| P2 · `things_create_project`, `things_create_area`, `things_create_tag` | Historical unfiled project, supported title-only Area placement, empty Area and top-level tag receipts. Project-in-Area optional fields remain blocked. | Review existing receipts before selecting new controls. When a later tranche needs a container or tag, use it to verify typed creation, empty defaults, exact location and a supported cleanup path. |
| P3 · `things_update_task`, `things_complete_task` | Preview and refusal have synthetic coverage. Native task and parent recurrence eligibility remains unknown. `RECURRENCE_UNSAFE` blocks automatic execution. | Check previews and guarded refusal on owned fixture IDs. Establish a positive, supported exact-ID eligibility method before any automatic existing-task write. Keep manual handoffs available. |
| P3 · Capabilities without a supported MCP execution path | Start/When scheduling, reminders, headings, checklists, recurrence rules and classification, direct/inherited tag provenance, automatic move/cancel/reopen/delete, and logged-project discovery remain restricted, unsupported or experimental. Observed activation date has historical read evidence; scheduled creation remains `SCHEDULING_UNVERIFIED`. | Audit the installed version per operation and test documented interfaces with dedicated controls where warranted. Use a disposable library for recurrence or destructive experiments. Keep Things database writes out of scope. |

### Recommended next live tranche — Mac-only identity, lifecycle and cleanup

After fresh read-only Codex acceptance and explicit approval, create **at most
three Things objects** in the Mac UI. Create one top-level project named
`<run-id> Identity and Lifecycle` with two ordinary to-dos, both named
`<run-id> Duplicate "雪"`. Leave all optional fields unset. Use the existing
private `personal` fixture ledger and record each creation intent, exact copied
ID, kind and parent before continuing. Record the first to-do's ID before
creating the second. Cross-device comparison follows local acceptance.

1. Use the same registered Codex connection for exact-ID single/batch reads,
   typed project details, fixture title search and a two-page project query.
   Record the positive results, item order, the deliberate miss and project-ID
   rejection as a task. Keep notes off.
2. Complete only the first to-do in the Mac UI and read both original IDs. The
   second to-do is the open control for this phase. Then cancel the second and
   read both again, with the first as the completed control. This sequence gets
   both terminal states and an open comparison without a third to-do. If the
   app logs the fixtures naturally, capture the explicit Logbook windows and
   observed parent separately. Record unobserved lifecycle or history as such.
3. On success, failure or interruption, inspect the same ledger. Verify each
   task's identity, parent and active/Logbook membership before recording
   `begin(move_to_trash)`. The owner uses the Mac UI to move each exact task
   to Trash once. Verify both scopes with a new capture and check the same ID
   in Trash. Reopen the ledger after one verified leaf cleanup and confirm that
   it has retained the attempt and remaining candidates. Use synthetic tests
   for failures between dispatch and receipt.
4. Recheck the project is empty across active and logged contents before moving
   it to Trash last. For the project, corroborate the supported typed lookup
   with Mac UI Logbook and Trash checks because the typed list filters failed
   preflight. Confirm candidates by exact ID and leave Trash intact. If an ID,
   scope or child is unresolved, record the blocker and retain the container.
   After interruption, reconcile pending creations and cleanup attempts by
   fresh evidence before any new action. Never replay a possible dispatch.

The tranche closes when the registered evidence and ledger capture the observed
states and every owned fixture is accounted for. This plan requires approval
for the project, two tasks, two UI transitions and exact fixture moves to Trash.
MCP writes stay disabled. [Fixture ownership and teardown](native-acceptance.md#fixture-ownership-and-recovery)

## Historical priorities — core task-management MCP (2026-11-20)

At this point the priority was **Tranche 37D individually approved task creation**.
That source used `tranche37d.0`, **23 tools / 63 descriptors**. Verification then recorded **1,185 passing tests, zero skips**, with 18 established synthetic
MCP checkers passing; the earlier 37D-only verification counted 1,164 tests.
Production integrated creation remains disabled and persistent registration
remains `THINGS_ALLOW_WRITES=false`. This roadmap update activates nothing.

### Priority 1 — finish Tranche 37D acceptance

Preserve completed evidence in the [37D report](tranche-37d-report.md): synthetic
implementation/security regressions, human-confirmed integrated False rejection
with zero fictional actions, and human-confirmed integrated True acceptance with
exactly one verified fictional action. The older 37C physical UI evidence remains
historical context, not a substitute for outstanding production-style controls.
Do not repeat successful controls without a specific verification need.

Gate status and remaining controls; each new physical test is separately requested:

1. **Esc cancellation — accepted.** Attempt
   `c5a3d9cdf7fc4a2c8283bee884d98e76` returned client `action=cancel`, canceled
   outcome, zero fictional dispatches and one invocation with no production
   access. The owner confirmed physically pressing Esc on the server form.
   Exact displayed title and Inbox destination remain **unverified**; acceptance
   of cancellation does not establish that presentation evidence. Do not rerun.
2. **Fresh request after acceptance — human verified.** Existing runtime evidence
   shows accepted precondition `ed80aa014c694427853c35a95060589b` / elicitation `0`,
   then identical new request `478c7b2735284331aa6a9aa74ea9de3a` / elicitation `1`.
   The second returned `accept/confirm=false`, `rejected`, zero additional actions
   and cumulative fictional count one. The owner confirmed seeing a new server
   form and physically choosing False → Enter. Exact displayed fields/prompt
   counts and the first request's physical True choice remain unconfirmed here.
   No test was rerun to inspect this evidence; no prior grant was imported.
3. **Next: supported destinations and optional fields.** Exercise the existing project
   route and supported notes, existing tags and date-only deadline combinations
   through the integrated synthetic client, including natural-language selection
   and complete exact-request display. Each physical control needs a new human
   request. Inbox/project scope and title-only Area restrictions stay unchanged.
   An isolated project control with synthetic notes, existing tag `Pending` and
   date-only deadline `2030-12-10` is prepared but not launched. Separate Inbox
   tag/deadline checks are also prepared, each requiring a later explicit request.
   Fixture previews are not human acceptance; none of these controls has run.
4. **Final registered-client acceptance.** Establish fresh same-connection schema,
   tool/descriptor parity, process identity, read-only policy and actual client
   approval/timeout behavior. Standalone diagnostics are not full client
   acceptance. Do not change global registration or activate production creation
   as part of preparing the synthetic tests.
5. **Separate live acceptance.** Only after prerequisites and a separately
   authorized activation decision, obtain new explicit authorization and the
   exact physical server-form approval for one Inbox task. Require production
   and independent exact-ID/content/status/Inbox verification. Follow the
   [37D acceptance plan](tranche-37d-acceptance.md); no live creation is authorized
   by this roadmap or current test preparation.

### Priority 2 — guarded existing-task editing, after 37D acceptance

Investigate natural rename, deadline, notes and existing-tag requests using the
same exact-request, per-write host confirmation boundary, exact IDs, fresh state
checks and independent postcondition verification. Reuse existing tools and
manual-handoff mechanisms before adding redundant interfaces. Positive supported
eligibility must precede any automatic existing-task write; approval alone is
insufficient. [38A research](tranche-38a-report.md) found no reliable current public
task/parent non-recurrence classifier. Keep unknown tasks blocked by
`RECURRENCE_UNSAFE`; improve human-assisted editing if no safe supported mechanism
exists. One unsupported task must not invalidate independently eligible siblings.

### Priority 3 — convenient task completion

Plan exact-ID, explicitly approved completion only after recurrence-safe
eligibility can be established. Preserve unrelated fields and verify the same
ID's completed status through supported active/Logbook reads; disappearance is
not completion evidence. Keep automatic completion blocked meanwhile and retain
human-assisted completion as the fallback. No automatic retry, replacement or
compensating mutation follows uncertainty.

### Priority 4 — supported Start/When scheduling

Investigate Today, Tomorrow and a specific future Start/When date. Require an
authoritative supported readback contract; deadline and observed AppleScript
activation date are not interchangeable with UI Start/When. Preserve
`SCHEDULING_UNVERIFIED` until that evidence exists. Do not automatically unlock
scheduled execution or introduce a manually built Shortcut/private-data helper.

Across these priorities preserve installation/CLI compatibility, default read-only
registration, per-operation authorization and separate source, registered and
live acceptance. No private database, Things Cloud credentials, background service,
telemetry, global write enablement or corrective mutation is authorized. Preserve
all existing files/history and run appropriate synthetic/regression checks for
subsequent implementation changes. Editing, completion and scheduling are planned
workstreams here; they have not been started by this update.

## Deferred indefinitely — Tranche 38B

**Tranche 38B — Reusable Human-Assisted Project/Area Migration**

Status: **deferred indefinitely; not an active priority; implementation not
started** (2026-11-20, explicit user reprioritization). Project-to-Area migration
is no longer the next planned tranche. Retain this entry and Tranche 38A research
as historical planning evidence; resume only after a new explicit user request.

The current **Quotes migration is canceled**. Preserve Project
`G1DzPKiETa1HBJsd2yHsVm` and all its contents. Do not create a Quotes Area, move
tasks, delete/modify the Project, resume its prepared inventory/verification, wait
for “created”/“moved”, or run a pending migration handoff. Prior preparation is
historical evidence only and does not authorize future action.

Goal: support a natural request such as “Codex, help me convert my Quotes Project
into an Area” through a reusable prepare → human action → verify workflow.
Build on [Tranche 38A's read-only planning](tranche-38a-report.md) and investigate
reusing the existing manual-handoff architecture. Automatic movement remains a
separate blocked track; this tranche plans human movement with read-only MCP
preparation and verification.

### Intended workflow

1. **Prepare:** Resolve a genuinely typed source Project by exact stable ID.
   Resolve the destination Area by exact ID, or explain manual creation if no
   suitable Area exists; never automatically create or duplicate one. Inventory
   supported task IDs, titles, statuses, observed tags, deadlines and direct
   parents without notes by default. Present a bounded plan with explicit active
   versus logged-only coverage, scan limits, unknown recurrence, headings,
   checklists and unsupported project metadata/structure.
2. **Human action:** Explain Things' native bulk Move dialog. Let the human
   choose any subset of tasks; complete migration of the source is not required.
   Record the intended moved IDs for reconciliation. The MCP performs no task
   movement, editing, completion or source-Project deletion. Unknown recurrence
   is never presented as non-repeating.
3. **Verify:** After the human reports movement, re-read original stable IDs in
   bounded batches. Compare supported before/after identity, title, status,
   observed tags and deadline. Intended moved tasks must have the exact direct
   Area parent and no old Project parent. Report moved, unchanged, missing,
   conflicting and unverified tasks separately, including incomplete coverage.
   Never infer identity from titles, claim notes or unsupported structure were
   preserved without evidence, or automatically retry or repair a migration.

### Implementation direction and acceptance

Prefer a cohesive prepare/verify contract over a large collection of new MCP
tools; tool names and schema changes are not decided by this backlog entry.
Use bounded process-local state, explicit expiry and safe handling of inventories
larger than one read batch. Expired, restarted or stale sessions must be handled
explicitly without silently reconstructing an approval or preservation claim.
Partial human-selected migrations must remain supported.

Acceptance requires reuse across arbitrary supported Projects and Areas,
exact stable-ID and typed-parent validation, read-only preparation/verification,
notes opt-in, explicit inventory/structure limitations and no automatic mutations.
Add synthetic tests for partial moves, missing tasks, changed fields, incomplete
inventories and stale sessions. Run fresh registered **read-only** acceptance
after any MCP contract change; source verification alone is insufficient.

### Motivating case and boundaries

Historical planning observation: Quotes Project, exact ID
`G1DzPKiETa1HBJsd2yHsVm`, had 40 supported open tasks with unknown recurrence;
no destination Quotes Area was found at the last inventory. These are historical
observations, not permanent assumptions or defaults. Refresh identity, status,
membership, coverage and destination discovery for each preparation.

This deferred entry authorizes **no migration action**. Do not start implementation,
create an Area, move tasks, delete/complete the source Project, enable integrated
production writes, remove `RECURRENCE_UNSAFE`, bypass scheduling/authorization
guards, alter Git history or publish a release. No private database or Shortcuts
dependency is introduced by this plan. Human operation and verification must not
be described as automatic migration or complete preservation of unsupported data.

Original audit recommendation: **Tranche 16 — bounded, scoped notes search** through
the existing `things_query_tasks` tool. This delivers a direct Codex improvement
using public AppleScript, with no mutations, database permission or recurrence dependency.
No implementation in this document was performed during the audit.

Current native MCP direction (2026-11-18): a local-first, plug-and-play Things 3
MCP for Codex CLI and compatible clients. No manually constructed Apple Shortcut
is required. Use official AppleScript, official Things URL routes and verified
native interfaces within the existing installation. The Tranche 27/27B helper
integration and its G19 setup track are abandoned and privately archived.
Registered native restoration passed with `tranche26.0`, nineteen tools and
59 descriptors. Fresh registered Tranche 28 acceptance passed on 2026-11-18.
Registered Tranches 29 and 30 acceptance also passed on 2026-11-18. Source is now
`tranche34.0`, twenty-two tools and 60 descriptors. Registered `tranche33.0`
and one separately approved native tag creation passed production and independent
verification. Tranche 34 adds explicitly scoped observed tag usage with exact
identity, complete bounded counts and unresolved provenance. Fresh registered
Tranche 34 acceptance remains required; no global index or mutations are added. See [native tags](tag-creation.md)
and [Tranche 33](tranche-33-report.md).

Historical Tranche 25 batch and Tranche 26 registered/title-only project live
acceptance remain preserved. No historical creation is repeated. Checklist,
heading, authoritative Start/When and direct-tag provenance reads are deferred
until a supported native reader requires no user-built helper. Scheduling stays
blocked by `SCHEDULING_UNVERIFIED`; activation_date is not Start/When.

**Original Tranche 27 / G14 direct-Area control passed in Tranche 32 Stage 2**
after separately approved native Area creation. The abandoned helper track did
not establish this evidence. No historical creation is repeated; recurrence
remains independent.

Tranche 28 / G20 implements **manual clear-deadline verification** using the
existing exact-ID snapshots and three handoff tools. Omit `value`; preparation
requires a present deadline and proposes null. No deadline means inconclusive
without a session. Conflict detection, full unrelated-field comparison, one-use
verification, expiration and explicit reveal approval remain. Source verification
and live limitations are recorded in [Tranche 28](tranche-28-report.md).
Registered Tranche 28 is accepted. Positive human-clearing acceptance remains
incomplete: both earlier deadline controls are now unavailable by supported
exact-ID reads. This gap does not block the independent cancellation feature.

Tranche 29 / G20 implements **manual cancellation only**: omit `value`, require an
open ordinary task, propose canceled status and verify the same typed exact ID
through the existing active/Logbook reader. Already canceled creates no session;
completed is ineligible. Full unrelated fields, conflict handling, expiry and
one-use semantics remain. Disappearance, deletion, completed status, lifecycle
dates and Logbook membership alone cannot establish cancellation. Fresh-source
read-only preparation and registered Tranche 29 acceptance passed; live canceled
verification remains pending. See [Tranche 29](tranche-29-report.md).

Tranche 30 / G20 implements **manual project-only task movement** through the
existing prepare/reveal/verify tools. Exact active open ordinary-task identity,
typed open-project eligibility, full supported fields, direct parent and agreeing
membership are revalidated with two bounded non-atomic observations. Same-project
no-ops create no session. Changed observed tags are explicit and block full
verification; direct/inherited provenance remains unresolved. Fresh-source
project-to-project preparation passed without reveal or movement. Registered
Tranche 30 acceptance passed; a separately approved human movement control remains pending.
See [Tranche 30](tranche-30-report.md).

Tranche 31 expands the existing `things_create_project` path to every subset of
title, notes, existing tags and date-only deadline. Previews preserve all supplied
fields; the offline execution path retains one correlated `add-project` URL,
exact typed project identity, complete content/default/organization verification
and private recovery. Area placement stays blocked. No live creation is authorized.
Evidence and the exact future proposal: [Tranche 31](tranche-31-report.md).

Tranche 31 subsequently passed registered and combined-field live acceptance;
the initial independent-reader failure and dated read-only recovery remain intact.
Tranche 32 registered acceptance, native Area creation (Stage 1) and title-only
direct-Area task creation (Stage 2) subsequently passed production and independent
verification under separate exact approvals. Those private receipts remain intact.

Tranche 32 Stage 3 source `tranche32.1` adds **title-only project creation inside
an existing exact-ID Area** through the existing `things_create_project` and
`add-project` route. Direct `area-id`, typed `tspt`/`tsaa` identity, content/defaults,
zero children and a second bounded reverse-membership scan are required. Supplied
optional Area-project fields remain gated by `PROJECT_AREA_UNVERIFIED`; all
unfiled combinations persist. Source implementation, authorization and live
acceptance remain distinct. See [Stage 3](tranche-32-stage3-report.md).

Tranche 32 Stage 3 subsequently passed registered and separately approved live
acceptance for one exact project. A repeated request was blocked by the duplicate
preflight without another dispatch. No earlier creation is repeated.

Tranche 33's native top-level tag creation is registered and live accepted. Its
original source report and private receipts remain intact. Tranche 34 reuses the
workspace query engine through one read-only `things_tag_usage` tool: exact tag
identity, explicitly scoped observed matches/counts, optional ID/status pages,
coverage and provenance limitations. No all-scope scan or persistent index.
See [tag usage](tag-usage.md) and [Tranche 34](tranche-34-report.md).

Recommended Tranche 35 scope only: release hardening with a reproducible macOS
source/registered acceptance matrix, CLI packaging/startup checks and bounded
error/timeout documentation. No new mutations, private backend or helper track.
Tranche 35 is not begun. Manual movement and other deferred controls require
separate authorization.

Historical Tranche 26 addendum (2026-11-17): **Tranche 25 registered and live acceptance
passed**, including one separately approved two-task project batch with exact-ID
content/placement checks and independent verification. Persistent writes stayed
disabled. Historical source-only statements below describe earlier checkpoints.

Source `tranche26.0` adds `things_create_project`: nineteen tools, 59 descriptors.
The title-only unfiled candidate uses the documented `add-project` callback route
and typed project verification. Notes/tags/deadline and area combinations validate
in preview but remain execution-blocked. No new project has been created. Next:
fresh registered Tranche 26 acceptance, then the exact proposed title-only live
control only after separate approval. These were earlier checkpoints; the current
native direction above supersedes the former helper investigation recommendation.
See [project creation](project-creation.md) and the [report](tranche-26-report.md).

Historical Tranche 25 addendum (2026-11-17): **REGISTERED TRANCHE 24B ACCEPTED**:
actual Codex MCP `tranche24b.0`, seventeen tools, 55 descriptors, stable identity
and disabled writes. Valid scheduling previews, separate deadline, Inbox conflict,
unsupported inputs and unchanged default Inbox routing passed. No write was made.

Source **`tranche25.0`** adds `things_create_tasks`: eighteen tools, 57 descriptors.
Up to five items use full preflight and unchanged singular creation/verification
sequentially. Every nonverified result stops, preserving private receipts and an
unattempted remainder; no retry/rollback/repair. Inbox and project combinations
are supported; scheduling and areas block batch execution. Recurrence and the
missing Start verifier do not block ordinary batches. Source previews passed
read-only checks; all execution tests are synthetic. A future registered session
and separately approved exact batch are still required. See the
[Tranche 25 report](tranche-25-report.md) and
[batch contract](destination-creation.md#small-sequential-batches-tranche-25).
Next: accept registered Tranche 25, then consider the proposed bounded live batch
only after separate approval. Tranche 26 remains the next implementation tranche;
it was not started. The public Start verifier remains an independent track.

Historical Tranche 24B addendum (2026-11-17): **REGISTERED TRANCHE 24A ACCEPTED** in the actual
client: `tranche24a.0`, seventeen tools, 54 descriptors, disabled writes, stable
identity, and matching activation projections across queries/details/batches.
Six existing read-only controls covered dated and missing values and independent
notes/defaults. Raw activation still does not establish authoritative Start/When.

Source `tranche24b.0` retains seventeen tools and adds one `create.scheduled`
descriptor (55 total). Optional creation `fields.when` accepts `today` or an exact
calendar date for previews and pure URL construction. Every scheduled execution
remains blocked by `SCHEDULING_UNVERIFIED`; omitted destination is preserved as
no URL `list-id`, not an Inbox promise. Explicit Inbox conflicts with scheduling.
The original control used a custom native `make ... at beginning of list "Today"`,
with no URL or `when` parameter. Its read-back did not establish Today placement.
It remains unchanged. Historical reports and receipts are preserved.

Readiness is **B — partially ready**: syntax, encoding, routing and synthetic
verification dimensions exist; no validated supported Start reader is integrated.
An exact-ID authoritative Start verifier remains deferred until a supported native
method works within the existing installation. No helper setup or live scheduled
creation test is proposed.
See [Tranche 24B](tranche-24b-report.md) and
[scheduling observations](scheduling-observations.md). Recurrence remains an
independent restriction on existing-task changes. No later tranche is started.

The [capability audit](tranche-15-capability-audit.md) and
[roadmap](tranche-15-roadmap.md) retain the original ranked plan. Priorities are
engineering judgments **[Inference]**, not promised durations.

## Ranked gaps and tradeoffs

Rank is within each priority band. Value and frequency are H/M/L. Complexity is
S/M/L. Safety is risk of the proposed change, not permission to execute it.
Verification is difficulty of establishing live acceptance. Performance and
maintenance are incremental cost. Public API availability is separate from whether
our bridge already implements it. Dependencies are explicit; recurrence is absent
from P0 and ordinary read work.

| Gap / priority rank | Value | Frequency | Public API availability | Complexity | Safety risk | Verification | Performance cost | Maintenance | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G01 P0-1 Scoped notes search | H | H | AS notes | M | Low, privacy-bounded | Medium | Medium, bounded notes | Low | Existing workspace only |
| G02 P0-2 Guarded task + project/area details | H | H | AS typed properties | M | Low | Easy/medium | Low | Low | Shared public kind checks |
| G03 P0-3 Completed-work date windows | H | H | AS lifecycle dates | M | Low | Medium, date semantics | Low/medium | Low | Selective history reads, G05 |
| G04 P0-4 Operation-specific capabilities | H | H | Local metadata | S | Low; never authorizes | Easy | Low | Low if policy-derived | Existing validation/policy |
| G05 P0-5 Selective large-scope queries | H | H | AS native predicates | M | Low | Medium | Reduces transfer; measure app time | Medium | No blanket cap increase |
| G06 P0-6 Consistent projections/no unnecessary notes | H | H | AS projected properties | M | Low | Easy/medium | Reduces work | Medium | Preserve legacy contracts |
| G07 P1-1 Exact-ID batch reads | H | H | AS guarded references | M | Low | Medium | Bounded per-ID work | Low | G02/G06 |
| G08 P1-2 Useful stable sorting | H | H | Local projected fields | S | Low | Easy | Low | Low | Cursor request/digest updates |
| G09 P1-3 Explicit navigation/selected context | H | H | AS show/selection, URL show | M | UI side effects only | Medium | Low | Low | Typed identity, explicit UI request |
| G10 P1-4 Scheduling-date read/filter contract | H | H | AS activation observations supported; authoritative Start deferred | M | Low | Harder semantic controls | Low | Medium | Distinguish activation/Start/deadline; no user-built helper |
| G11 P1-5 Date-only scheduled creation | H | H | URL when / AS schedule new ID | M | Medium, new object | Medium/hard | Low | Medium | G10 independent read-back |
| G12 P1-6 Small sequential creation batches | H | M | Existing verified add path | M | Medium, partial outcomes | Hard | Bounded, serial | Medium | Existing creation verifier |
| G13 P1-7 New project containers | H | M | AS/URL project creation | M | Medium, new object | Medium | Low | Medium | G02 typed project verifier |
| G20 P1-8 Manual cancel/clear-deadline/move | H | M | AS status/parents/date reads | M | Human change only | Medium/hard | Low | Medium | Expand snapshots explicitly; G10 for reschedule |
| G25 P1-9 Logged-project discovery/review | M | M | AS history/project collections | M | Low, explicit history | Medium | Medium | Low | G02/G03/G05 |
| G18 P1-10 Observed-tag usage/coverage | M | M | Public scoped reads | M | Low | Medium | Medium, scope-dependent | Medium | Explicit coverage; no inheritance claims |
| G14 P1-11 Direct-area creation acceptance | M | M | Existing AS discovery/URL path | S/M | Medium, new object | Blocked on eligible area + approval | Low | Low | Existing area sample; independent verifier |
| G23 P1-12 Loaded-release/client diagnostics | M | H | Local tool/runtime evidence | S | Low | Medium | Low | Low | Not a disk-hash equivalence claim |
| G24 P1-13 Localized built-in scopes | M | M | Public localized list names | M | Low if fail-closed | Hard, other locales | Low | Medium | Verified explicit mapping, not guessed IDs |
| G17 P1-14 New tag/area organization | M | L/M | AS make | M | Medium, new global objects | Medium | Low | Medium | Typed verification, duplicate names; not global rename/reparent |
| G15 deferred Checklist creation | H | M | URL creation parameters; native checklist readback missing | M | Medium, new object | Hard | Low | Medium | No execution delivery claim without supported native verification |
| G16 deferred Heading placement/new-project structure | H | M | URL placement parameters; native typed heading readback missing | L | Medium, structural scope | Hard | Medium | Medium | Exact project/heading identity proof; no helper dependency |
| G26 P2-2 Cross-scope aggregation/richer OR filters | M | M | Public bounded queries | M | Low with scope consent | Medium | High unless capped | Medium | Core single-scope search first; explicit history/dedup |
| G27 deferred Reminder/evening creation | M | M | URL parameters; native readback unverified | M/L | Medium | Hard | Low | Medium | Reliable native readback before execution |
| G21 P2-4 Automatic existing-item field/status/move operations | H | H | Public mutation routes exist | L | High | Hard | Medium | High | Separate recurrence/conflict/transport/authorization track |
| G22 P2-5 Destructive deletion | M | L | AS | L | Highest, possible cascades | Hard | Medium | High | Independent destructive policy and Trash verification; not just G21 |
| G28 P2-6 Repeat-rule creation/editing | M | M | No supported rule API demonstrated | L/unknown | High | Not currently establishable | Unknown | High | Explicit supported vendor contract, not heuristics |
| G29 P2-7 Explicit Trash browsing | M | L | AS Trash | M | Read-only but sensitive | Medium | Medium | Low | Opt-in scope; current exclusion preserved by default |
| Separate 14.3 recurrence experiment | Potential H | Unknown | Unsupported SQLite, AX diagnostic | L | Private-access/isolation risk | Hard | WAL currently rejected | High | Separate review/approval; never P0 dependency |

Checklist/heading execution remains unavailable without a supported native verifier.
It must not add a user-built helper to ordinary reading or creation. New
container creation does not authorize changing an existing project's structure,
renaming global tags, moving tasks or deleting containers.

## Concrete incremental tranches

Each row is a separately scoped change with synthetic regressions, complete suite
and established checks. Live writes always require a separately reviewed request
and process-local authorization; none is authorized by this roadmap. Preserve
historical receipts and existing arguments/defaults. Any newly loaded schema or
description requires a client reconnect, without silently changing registration.

| Proposed tranche | Objective / visible result | Tool/schema change | Likely files | API dependency | Required tests | Live acceptance / safety boundary |
| --- | --- | --- | --- | --- | --- | --- |
| **16** | Find a topic inside notes of a selected scope | Optional `filters.notes_contains` on `things_query_tasks`; no new tool | tools.py, workspace.py, adapter.py, workspace.applescript only if needed, tests/test_workspace.py, checkers/docs | Public AS notes | Before-pagination filtering, Unicode, combined filters, privacy, byte/candidate budgets, note-sensitive cursor changes, errors/races | Existing user-recognized note + negative control; read-only, no manufactured task. See exact contract below. |
| 17 | Correctly typed task/project/area details and parent context | Preserve `things_get_task(id)`; add cohesive `things_get_collection(kind,id,include_notes=false)` rather than misuse task getter | model.py, adapter.py, transport.py, things.applescript, service.py, tools.py | Public typed collections/properties | `tstk`/`tslt`, wrapped-project rejection, exact IDs, active/Logbook lookup, unavailable versus unfetched values; project/area property differences | One existing task and project; area positive control may remain incomplete. No mutations. |
| 18 (registered accepted) | Answer “what did I finish this week?” | Optional lifecycle date projection/window and history parent filters on query; explicit Logbook only | workspace.py/.applescript, validation.py, tools.py, adapter.py | Public completion/cancellation dates | Old-created/newly-completed cases, canceled distinct, half-open timestamp/date contracts, DST/local week boundaries, missing dates, >500 historical population with selective predicate | Known existing completed items and empty period; no task completion to make fixtures. Predicate/response budgets remain. |
| 19 (registered accepted) | Agent sees why each operation is available or blocked | Extend `things_server_info` per-operation descriptors; no permission arguments | diagnostics.py, validation.py, service.py, tools.py, tests/test_diagnostics.py | Local existing policy/support facts | Field/destination combinations, write-disabled/recurrence-blocked/manual/empty/unavailable states; no task reads or UI action | Two registered information calls after reconnect; no configuration/writes. Include explicit implementation marker, not source-hash claims. |
| 20 (registered accepted) | Thin, consistent read responses with no unnecessary notes | Optional projection on detail; preserve legacy Today/Inbox/search output/defaults while avoiding backend notes reads | adapter.py, model.py, service.py, transport.py, things.applescript, tools.py | AS requested property reads | Missing versus empty, notes-not-requested spy, old argument compatibility, byte limits, no accidental changes to creation verifiers | Bounded existing task reads; keep original 100-result convenience behavior rather than routing it blindly through 500-cap workspace. |
| 21 (registered accepted) | Efficient retrieval of several known IDs | One justified `things_get_tasks(ids,projection)` tool, max 25 IDs; retain singular tool | service.py, tools.py, adapter.py, transport.py, guarded read script | Public exact references | Duplicate/invalid IDs, per-ID missing/error states, project rejection, budget/ordering, partial read failures, no title fallback | A few already discovered IDs; no unrequested notes. One MCP call does not imply one Apple Event. |
| 22 (registered accepted) | Useful review order within bounded queries | Optional sort enum with deterministic ID tiebreaker; default stable-ID order unchanged | workspace.py, tools.py, tests/test_workspace.py | Existing fields; lifecycle fields from 18 | Null dates, ties, cursor request binding, reordering/change detection | Existing bounded queries; no claim of exact UI order without separate evidence. |
| 23 (registered accepted) | “Open this project/task” and “read my selection” | Cohesive typed show tool and bounded explicit selected-context read; do not abuse handoff preparation | adapter.py, transport.py, things.applescript, service.py, tools.py | AS show/selection; URL show for built-ins | Exact target kind/ID, empty/ambiguous selection, project wrappers, no auto-reveal/retry | User-approved navigation on an existing object, separately from read acceptance; no task data mutation. |
| 24A (registered accepted) | Expose activation facts honestly | Optional activation-date projection only; no semantic filter or Start alias | model.py, workspace.py/.applescript, validation.py, tools.py | Installed AS activation date | Today versus future start versus deadline, missing date, templates/copies treated unknown, date boundaries | Existing known scheduled/unscheduled controls; no rescheduling. If semantics remain ambiguous, label raw observation and defer semantic filter. |
| 24B (source preview-only; readiness B) | Prepare new-task scheduling; all executions blocked | Optional date-only scheduling field on create, gated by verified support | validation.py, url_creation.py, adapter.py, service.py, tools.py | URL when; separate verified When/placement read-back beyond raw 24A | Separate schedule/deadline, encoding, false/omitted/empty, exact-ID placement and read-back, existing creation regressions | One separately approved new-task request; never create then move/reschedule as an unapproved repair. |
| 25 (source-ready; registered/live batch acceptance pending) | Add five tasks with clear partial outcomes | `things_create_tasks`, max five; `tranche25.0`, eighteen tools, 57 descriptors | batch_creation.py, service.py, tools.py, existing create pipeline | Existing one-item verified creation | All-item preflight, duplicate titles/returned IDs, acknowledged/unverified item, stop-on-uncertainty, unattempted remainder, no retry/rollback | Read-only preview passed. Future exact batch needs separate approval; no batch creation performed. Not atomic. |
| 26 | Create a new empty project | Distinct project creation command; typed preview/receipt | service.py, tools.py, validation.py, AS/URL routing, typed project verifier | AS make project or URL add-project | New-project ID, kind, notes/deadline/tags/area defaults, duplicate names, uncertainty, no task-container confusion | One approved new project; no completion/movement of existing children. |
| 27 (original, pending) | Finish direct-area acceptance and optional fields | Existing create tool only; unlock combinations individually after evidence | validation.py, diagnostics.py, tests/test_project_creation.py, docs | Existing URL backend/public area reads | Field combinations, no project parent, one area/zero Inbox membership, uncertain outcomes | Requires an eligible existing area and separately approved request. No automatic area creation to manufacture acceptance. |
| 28 (registered accepted; live clearing incomplete) | Verify a human-cleared deadline | Existing manual enum for explicit deadline clearing | handoff.py, guarded read model, tools.py, handoff tests/docs | Exact-ID before/after deadline reads | Snapshot completeness, unrelated fields, conflicts, one-use/expiry/concurrency; no automatic dispatch | Missing deadline controls do not block independent features. Human change and explicit reveal remain separate. |
| 29 (source-ready; registered/manual live acceptance pending) | Verify a human-canceled ordinary task | Add cancel to existing manual enum; retain 19 tools / 59 descriptors | handoff.py, tools.py, diagnostics.py, capabilities.py, synthetic tests/docs | Guarded exact-ID active/Logbook status and unchanged snapshot fields | Open-only preparation, canceled no-op, completed distinct, identity, overlap, missing/unavailable, full notes/conflicts/expiry/consumption | Existing open-task read-only preparation passed. No reveal/cancellation. No live canceled Logbook control or chosen manual target. |
| Later independent public organization | New tags/areas, observed tag usage, logged-project review and localization | Each a small typed/read or new-object operation, not one broad organizer | Collection/validation/query paths and per-feature tests | AS collections/properties | Duplicate names, ancestry, scope coverage, locale controls, typed receipts | Separate per-feature controls; destructive/global reparenting remains excluded. |
| Separate recurrence/deletion tracks | Review private inspector or supported future eligibility; deletion separately | None enabled by this roadmap | Isolated worktree or separately approved future changes | Explicit contracts and access approval | Live identity, schema/WAL/isolation and mutation eligibility remain distinct | No live database reads, private merge or destructive execution authorized. |

No automatic existing-task edit tranche is inserted ahead of this core sequence.
Moving a task through a manual handoff is an independent human workflow. Creating
new projects/tags and reading organization do not depend on proving old tasks
nonrepeating. Conversely, an official update parameter or opt-in never makes an
existing-item mutation eligible by itself.

## Exact Tranche 16 contract

Deliver one immediate Codex request: “Find the task in this project where I wrote
about this topic.” Reuse explicit scope and the existing AND filter semantics.

1. Add `notes_contains` as a nonblank, bounded Unicode string. Existing requests
   and default response projection remain unchanged; no private backend is used.
2. Scan the existing bounded scope, apply summary filters first, then fetch notes
   for **all remaining search candidates before pagination**. Proposed initial
   note budget: at most 100 candidate notes, 20,000 characters per note and
   512 KiB aggregate UTF-8 text. Exceeding a bound returns a structured limit
   result with narrowing guidance, not “no matches” or hidden partial coverage.
3. Match case-sensitive Unicode substrings consistently with workspace title
   filtering. Keep legacy native title-search semantics unchanged. No regex,
   fuzzy search, automatic history expansion or unbounded global OR scan.
4. Return matching summaries only unless notes were separately requested.
   Searching notes authorizes bounded backend note reads, not returning all note
   content. Report searched candidate count/coverage and distinguish searched
   notes from notes included in output. Excerpts can wait for a separate request.
5. Bind cursors to query/projection/budgets and a digest including relevant note
   observations. Rescan/revalidate note-sensitive membership on continuation;
   a note-only change can change search membership even if a timestamp is absent.
   Store digests/local cursor state, not persistent notes. Keep expiry and
   one-use continuation rules. Detectable changes invalidate the walk.
6. Reuse public scope/kind guards and bounded notes reader; extend its internal
   envelope only if needed for budgets. Retrieval failure is unavailable, not a
   negative match. Preserve all creation, manual-handoff and recurrence guards.

Tests must distinguish a match outside the first result page, Unicode/empty
input, prefilter versus note budget, combined status/tag/title/deadline filters,
unrequested-note output, limits, missing/oversized notes, per-scope ID mismatches,
note-only changes, continuation/restart/expiry and zero mutation dispatch. Run
the full suite and synthetic MCP checks. Live acceptance uses only existing
user-recognized notes and a negative query, with sanitized receipts. If no positive
control exists, say live acceptance incomplete; do not create a fixture task.

After implementation, a new Codex process must load the updated tool schema;
verify actual registered behavior. A standalone check is not that acceptance.
The client deployment step does not justify changing persistent write settings.

## Five concrete Codex workflows

Counts below assume IDs already known unless discovery is specified and one page
fits. Each extra page adds one query call; no fixed count promises global
completeness. User requests authorize relevant bounded reads; UI reveals and all
mutations have their separate approval requirements.

| Workflow | Current tools / expected calls | Data exposed | Approval / current support | Improvement |
| --- | --- | --- | --- | --- |
| Morning planning with project context | `things_query_tasks(Today)` + project `things_list_collections`: typically 2, plus discovery pages | Task summaries/deadlines/parent IDs and project names; notes off | Read-only; works today within caps. Legacy Today alone lacks parent IDs. | 17/20 give project detail and consistent projections; no recurrence dependency. |
| Review a project and find topic notes | Discovery 1 if needed + project query pages; Tranche 16 source supports notes_contains with filtering before pagination | Matching summaries by default; optional matched-page notes | Outstanding-work summary works within cap. Notes filter is source-ready and live checked in Upcoming; registered acceptance pending. Heading coverage remains unverified. | Finish 16 reconnect/acceptance; 17 adds project context. |
| Add five tasks to a known project | Today: five create previews, then five execute calls **only in a separately authorized write-enabled session**; discovery +1 if needed | Proposed new content, per-task IDs and verification receipts | Registered writes disabled: previews only here. Execution does not depend on recurrence classification of existing tasks. | 25 reduces agent round trips to one batch preview + one authorized batch execute while retaining per-item dispatch/verification and partial outcomes. |
| What did I finish this week? | Logbook query pages, status=completed | Task summaries now; no completion dates available | Read-only; current tool cannot truthfully apply “this week.” It must explain that limit, not filter by creation/deadline. | 18 provides one selective date-window query page under normal bounds, plus pages as needed; no recurrence prerequisite. |
| Change this task's deadline safely | Source-ready prepare → approved reveal → user edit → verify: 3 MCP calls if ID known, discovery +1 as needed | Current/proposed deadline and comparison field names; no unrelated notes in source preview | Human edit; no write opt-in or token. Registered old preparation may need an extra current-value read until reconnect. Verify once; failure does not authorize a retry or corrective mutation. | Preserve current fallback; 28 adds other individually verified human operations without waiting for automatic writes. |

Do not abandon a mixed request because one sub-operation is blocked. Read and
summarize the supported parts, preview new creations, and offer the existing
manual deadline/title/notes/completion handoff for the blocked edit. Report each
sub-operation's outcome; no implied all-or-nothing transaction or hidden retry.

## Stop boundary

This audit implements none of these tranches. The only changes are three focused
documents. No live task mutation, navigation, private database read, token retrieval,
permission/configuration change, service installation, commit, push or merge was
performed. The isolated recurrence work remains untouched. The original next step
was Tranche 16; its subsequent source and acceptance status is recorded above.

## Tranche 35 — installation, reliability, security and release readiness

The final planned hardening tranche preserves public `tranche34.0` (22 tools /
60 descriptors). It adds declaration/release verification, isolated source/wheel
install checks, setup isolation, native read-child write-policy hardening and
callback framing guards. No new Things operation, recurrence classification,
scheduling unlock or persistent service is introduced.

[Current findings](tranche-35-report.md) separate source, isolated install, fresh
standalone, actual registered, live-read and historical live-write evidence. The
[final registered prompt](tranche-35-acceptance.md) remains a separate new-client
gate. Source readiness alone is not public release readiness. A release license
decision belongs to the owner. No publication or additional feature tranche is
authorized by completing this roadmap implementation.
