Things3 Everywhere
==================
A local-first Things 3 MCP server for Codex CLI and compatible MCP clients on a Mac. Python >=3.11;
development and installation pin Python 3.11.16 and locked dependencies via uv.
Current source 0.1.0 uses schema tranche37d.0: 23 MCP tools and 63 operation descriptors.
New things_create_task_approved prepares one task, requests trusted-host form confirmation,
then revalidates and reuses the existing creation/verifier with a single-use native permit.
Production activation is gated until production-style synthetic interactive acceptance.
True + Enter authorizes, False + Enter rejects, Esc cancels. Ordinary writes stay disabled.
See docs/approved-creation.md and docs/tranche-37d-report.md.
Tranche 38A adds read-only per-task migration planning: scripts/preview_migration.py.
Native recurrence remains unknown; no automatic movement or write eligibility is enabled.
See docs/tranche-38a-report.md for evidence, scoped inventory limits and the Quotes preview.
New project summaries: things_list_collections({"kind":"project","include_open_counts":true}).
Inbox preview needs only fields.title and execution=preview; omit destination.
Historical Tranche 37 retained the separate CLI fallback. The current integration trusts
server-initiated elicitation through the local Codex host; chat approval and outer tool
permission do not authorize. It does not independently authenticate a physical gesture.
Fresh registered tranche37d.0 acceptance is pending; existing release artifacts remain
the previously accepted tranche34.0 candidate. See docs/tranche-36-report.md and
docs/tranche-36-acceptance.md before rebuilding the release candidate.
Requires Things 3 for live use. No remote listener or task database.
No manually constructed Apple Shortcut is required.
Project-owned source is MIT licensed; see LICENSE and docs/license-dependencies.md.

Quick start (inside a checkout; install Python >=3.11 and uv first):

  python3 scripts/setup.py
  python3 scripts/setup.py --apply
  .venv/bin/things3-everywhere health

Setup syncs the local environment, detects Things and checks its dictionary,
then verifies synthetic MCP. It does not read tasks, register MCP, or send messages.
Use --apply --live explicitly to add bounded read-only Things checks.

Optional manual registration:

  repo_root="$(git rev-parse --show-toplevel)"
  codex mcp add things3-everywhere --env THINGS_ALLOW_WRITES=false -- "$repo_root/scripts/run_mcp.sh"
  codex mcp get things3-everywhere

In Codex, call things_server_info twice: the instance ID should stay the same.
There are twenty-three source tools; capability schema is tranche37d.0 (63 operation descriptors).
Historical registered tranche32.1 and all three separately approved Tranche 32 live controls
passed: native Area, direct-Area task and title-only project inside that Area.
Historical reports and receipts remain unchanged. Tranche 33 registered and native
top-level tag creation acceptance passed with production and independent tstg
readbacks. Source Tranche 34 adds read-only things_tag_usage: exact tag identity,
counts in one explicit scope, coverage and optional ID/status pages. Observed
tag sets do not establish direct/inherited provenance or UI-filter equivalence.
The fresh registered tranche34.0 runtime and observable declarations passed the
bounded acceptance controls. For v0.1.0, the owner accepts Classification B
evidence equivalence: full source and standalone wire parity plus corroborated
registered provenance and observable parity. Raw schemas and annotations from
the actual embedded connection remain inaccessible; exact same-connection raw
parity is unverified. Persistent MCP writes stay disabled. No helper setup is
required. Policy: docs/v0.1.0-release-gate.md. Contracts: docs/tag-creation.md
and docs/tag-usage.md. Historical receipts do not imply those objects still exist.
things_server_info adds operation-specific implementation, authorization and
acceptance descriptors. They describe support and evidence, never grant permission.
Creation combinations, recurrence blockers, manual fallback and read constraints:
docs/capabilities.md. Read projections and compatibility: docs/read-projections.md.
Batch task reads accept 1–25 distinct exact IDs, omit source notes by default and
optionally include direct parents. Singular details still include notes by default.
Ordered outcomes, errors and bounds: docs/batch-reads.md.
Scoped queries support optional sort: stable_id_asc (default), title_asc/desc,
deadline_asc/desc, completed_asc/desc and canceled_asc/desc. Stable-ID ties ascend;
missing dates sort last. Lifecycle sorts require explicit Logbook/matching status.
Contracts and pagination: docs/workspace-reads.md. Registered Tranche 24A accepted;
optional include_activation_date is available on details, batches and queries. It observes AppleScript activation_date, not authoritative UI Start/When.
No activation filter or scheduling write is available. See docs/scheduling-observations.md.
Logbook reviews support paired half-open local completion/cancellation date windows,
matching status, optional lifecycle dates and exact observed parent IDs. Results
cover Logbook only; see docs/workspace-reads.md and docs/tranche-18-report.md.
fields.when accepts today or YYYY-MM-DD in previews; Tranche 24B was registered-accepted.
Every scheduled execution is blocked; no authoritative Start reader is integrated.
The abandoned Tranche 27/27B helper integration has been removed. Manual clear_deadline
requires an omitted value and an existing deadline, proposes null and verifies
unchanged other supported fields. There are now
twenty-three source tools and 63 descriptors. Historical source tranche29.0 added manual cancel: omit value,
require an open ordinary task, propose canceled status, then verify the same exact ID
through the guarded active/Logbook reader with unchanged title, full notes, tags and
deadline. Already canceled creates no session; completed, missing or deleted is not
successful cancellation. Reveal requires separate approval; only the human cancels.
Source tranche30.0 adds manual project movement through the same preparation tool:
operation=move with exact task ID and destination={kind:project,id:EXISTING_PROJECT_ID}.
Omit value entirely. Only open ordinary tasks and open typed projects are eligible.
Direct parents, full supported contents and membership are revalidated non-atomically;
already in destination is inconclusive without a session. Separate reveal approval
and a human move precede one-use verification. Changed observed tags block full
verification while placement/content results remain explicit. Source read-only
preparation passed; no live reveal or movement verification was performed.
See docs/manual-handoff.md and docs/tranche-30-report.md.
No automatic movement, cancellation or deadline clearing is supported. Checklist,
heading, authoritative Start/When and direct/inherited tag provenance reads remain
unsupported. They are deferred until a supported native method needs no user-built
helper. Removal evidence and next native priority: docs/native-mcp-restoration.md.
Finish handoffs before
reconnecting; sessions last fifteen minutes and are lost with their server instance. health uses its own fresh instance.

Live verified: reading, approved creation, manually observed iPhone sync,
manual title/notes/deadline editing, independent completion and Logbook lookup.
The user-confirmed Tranche 10 formal completion handoff passed on 2026-11-15,
with a separate exact-ID Logbook check. Historical failed Test C remains failed.
Arbitrary Codex reconnection continuity is unverified. Automatic existing-task editing/completion
remain blocked by unknown recurrence. Creation retains explicit opt-in and its
single-dispatch safeguards. Telegram replies and remote ChatGPT MCP are absent.

Operational setup, updates, diagnostics and recovery: docs/operations.md
macOS details: docs/mac-setup.md
Manual approvals, session lifecycle and comparison limits: docs/manual-handoff.md
Verification evidence and limits: docs/tranche-09-report.md
Historical reliability checks and subsequent completion addendum: docs/tranche-10-report.md

Workspace browsing (read only)
------------------------------
things_list_collections({"kind":"project","page_size":25})
things_list_collections({"kind":"project","include_open_counts":true,"page_size":100})
things_list_collections({"kind":"area"})
things_get_collection({"kind":"project","id":"DISCOVERED_ID","include_notes":false})
things_get_task({"id":"TASK_ID","include_parent":true,"include_notes":false})
things_get_tasks({"ids":["TASK_ID_1","TASK_ID_2"],"include_notes":false})
things_query_tasks({"scope":{"kind":"project","id":"DISCOVERED_ID"}})
things_tag_usage({"tag_id":"EXACT_TAG_ID","scope":{"kind":"area","id":"EXACT_AREA_ID"}})
things_tag_usage({"tag_id":"EXACT_TAG_ID","scope":{"kind":"project","id":"EXACT_PROJECT_ID"},"include_items":true,"page_size":25})
things_query_tasks({"scope":{"kind":"builtin","id":"Upcoming"},"filters":{"status":"open"}})
things_query_tasks({"scope":{"kind":"project","id":"DISCOVERED_ID"},"filters":{"notes_contains":"PostgreSQL"}})

Tag usage never reads notes or returns task titles. Summary-only calls return no
task contents. Explicit item projection returns stable IDs and statuses only.
Counts distinguish inspected candidates, observed-tag matches, filtered totals
and returned page entries. No global scan, inherited-tag expansion or index.
Full contract, limits, examples and fresh registered plan: docs/tag-usage.md.

Today/Inbox/legacy search omit backend notes by default; include_notes=true
fetches and returns them. Task details retain complete notes by default and
support include_notes=false, including with include_parent=true. Project notes
remain opt-in; area notes remain unsupported. See docs/read-projections.md.

Repeat the original arguments plus returned next_cursor as cursor to continue.
Collections: builtin, project, area, tag. Built-ins: Inbox, Today, Anytime,
Upcoming, Someday, Logbook. History requires explicit Logbook scope; no Trash.
Without notes_contains, notes are not fetched by default; include_notes=true
fetches only that page. notes_contains searches case-sensitive Unicode substrings
across all summary-filtered candidates before pagination: max 100 notes, 20,000
characters each and 512 KiB UTF-8 total. Limits fail explicitly with narrowing
guidance. Search returns summaries by default; include_notes returns matching-page
notes only. notes_search reports bounded coverage, not an atomic/global snapshot.
Page sizes 1–100 (default 25); candidate scan cap 500, with an explicit error
above the cap. Five-minute process-local cursors reject detected scope changes
and, for notes searches, candidate note changes even without modification stamps.
Reads are sequential and non-atomic. Built-in names support English only and
fail closed on unresolved locales. Direct area tasks exclude project children.
For exact filter, identity, pagination and projection semantics: docs/workspace-reads.md
Implementation, capability matrix and current evidence: docs/tranche-11-report.md
Notes-search implementation and acceptance status: docs/tranche-16-report.md

The primary product is the local MCP. Other compatible clients can launch the
absolute scripts/run_mcp.sh path with THINGS_ALLOW_WRITES=false using stdio.
Setup needs Things 3, the documented Python/dependencies, ordinary macOS Automation
permission and an MCP client. No Shortcuts authoring, export or review file is needed.
Earlier optional phone/Telegram workflows remain independent; no Telegram, remote
service, frontend or phone is needed for MCP.
Automatic existing-task writes remain blocked by RECURRENCE_UNSAFE.

Explicit navigation and selection (Tranche 23)
--------------------------------------------
things_show_item({"kind":"project","id":"DISCOVERED_ID","execution":"preview"})
things_get_selected_tasks({"include_notes":false})

Navigation supports exact typed task/project/area IDs. Preview reads only;
execution=show requires explicit user intent and makes one UI navigation attempt.
It may change selection/focus, never enters edit mode or modifies task data.
Write access and recurrence do not grant navigation approval. No real show was
executed during this tranche. Selected-task inspection reads zero to 25 ordinary
tasks without changing UI; notes are not read unless requested. Project wrappers,
duplicates, oversized and inaccessible selections fail explicitly. Empty selected
to-dos does not mean no project/area is selected. Selection observations are
non-atomic. Full contracts and acceptance limits: docs/ui-context.md and
docs/tranche-23-report.md. No selection watcher or private database access.

Destination-aware creation (Tranche 12.6)
-----------------------------------------
things_create_tasks adds small sequential batches (1–5 distinct titles), defaulting
to preview. Each entry has its own fields and optional destination. Full preflight
rejects the whole batch on any invalid item. Execution supports Inbox and project
IDs through the unchanged single-task creation/verifier; any when or area blocks
batch execution. Separate exact-batch approval and process-local write opt-in are
required. The batch stops at the first nonverified item, preserves private receipts
and marks the remainder not_attempted. No retry, rollback, repair or automatic
restart. Execution is non-atomic. One separately approved two-project-task batch
passed integrated and independent live verification; other batch combinations remain unverified live.
Limits, output/recovery contract: docs/destination-creation.md
Synthetic checks: .venv/bin/python scripts/check_batch_creation.py --fake

things_create_task keeps optional top-level destination and defaults to preview.
Without fields.when, Inbox (or omitted destination) retains AppleScript creation and existing fields.
With fields.when, previews select URL routing; omitted destination supplies no list-id
and does not promise Inbox membership. Explicit Inbox conflicts with scheduling.
Scheduled notes max 10,000; scheduling remains blocked even with write opt-in.
An explicit project ID routes internally to the official Things URL mechanism;
title, notes, exact existing tags and date-only deadline are implemented. Project
notes are limited to 10,000 Unicode characters; Inbox retains 20,000. One combined
project request passed live acceptance. Direct areas use the same URL route,
initially title only; optional area fields remain preview-only. A separately approved synthetic Area and title-only direct-Area task have
passed production and independent live acceptance; optional Area-task fields
remain blocked.
Previews report the backend limit and write-policy blockers without opening a
URL or binding a receiver. Registered writes stay disabled.

Each authorized project execution uses one correlated, bounded loopback callback
receiver on a dynamic port, one URL dispatch and exact-ID AppleScript read-back.
Content and direct project placement are verified separately, including one
direct destination collection match and zero Inbox matches. Direct-area
verification also requires no project parent. No fallback, retry or move.

Three AppleScript project experiments failed placement and remain failed. The
separately approved title-only URL control passed content and placement on this
Mac. A later separately approved integrated title-only creation passed placement;
read-only reconciliation verified the same task independently after correcting
an overly strict selected-to-do class check. Its original accepted-unverified
report is preserved. A later combined project request passed both verifiers.
Historical title-only direct-Area placement passed separately approved controls;
optional Area fields retain their live-verification limitations.
A reconnect is required to load new code;
source disk hashes alone do not establish loaded-code equivalence.
Contract, evidence and uncertain-outcome recovery: docs/destination-creation.md

New project containers (Tranches 26 and 31)
-----------------------------------------
things_create_project({"fields":{"title":"Synthetic project"},"execution":"preview"})

Creates a project container rather than a task inside a project. Preview validates
title, notes (10000 Unicode characters), existing tags and date-only deadline;
exact area_id supports supplied title only. Optional Area-project fields remain
preview-only under PROJECT_AREA_UNVERIFIED, including explicit empty notes/tags.
Unfiled execution retains every title/notes/tags/deadline subset. No children or
scheduling are supported.
Explicit empty notes/tags retain their presence in the URL. Existing exact project names block execution
within bounded application-project/Logbook coverage; this is not a reservation.
One things:///add-project URL uses the existing correlated callback receiver.
Verification requires the exact returned ID, unique typed project membership and
actual project class, content/defaults, exact direct Area or observed absence,
zero child tasks and one bounded reverse Area-project membership when targeted. Unknown and acknowledged-unverified results retain private recovery evidence;
no retry, fallback, compensation or existing-project mutation is available.
Historical title-only, combined-field and title-only Area-project live controls
passed under separate approvals. Other field combinations retain their stated evidence limits. No creation is authorized by that evidence. Every new
request needs separate approval. Contract: docs/project-creation.md
Synthetic integration: .venv/bin/python scripts/check_project_creation.py --fake
Tranche 31 evidence and exact future proposal: docs/tranche-31-report.md

Tranche 35 release hardening
---------------------------
Historical Tranche 35 preserved tranche34.0. Current source is tranche37d.0,
23 tools and 63 descriptors; fresh acceptance is required.
Install/upgrade, Automation, security/privacy and release checks: docs/release-readiness.md
Current v0.1.0 owner decisions and evidence: docs/v0.1.0-release-gate.md
Preserved implementation report and acceptance checklist: docs/tranche-35-report.md
and docs/tranche-35-acceptance.md. Later owner policy does not rewrite their history.
Source-ready and install-ready are distinct from registered-ready and public release.
The tested Mac is macOS 26.5.2 arm64 with Things 3.24.1 and Python 3.11.16.
Intel, other macOS/Python versions, first-run/denied Automation permission and
positive live tag pagination remain unverified. Abrupt-parent-death cleanup is
qualified. These are disclosed release limitations, not broader compatibility claims.
Supported creations need separate exact-request approval, explicit execution and
process-local write opt-in; previews grant no approval. Existing-task changes use
guarded human workflows; automatic edits/completion remain recurrence-blocked.
Scheduling remains preview-only. No publication is authorized by local acceptance.
