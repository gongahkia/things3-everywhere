# Installation and operations

Things3Everywhere runs locally over stdio with Things 3 as the task store.
MCP clients see [six general tools](general-tools.md) by default, or the detailed
set with `THINGS_TOOLSET=detailed`. The checkout provides **35 tools and 75 operation descriptors** under schema
`tranche39.2`. Inspect the actual client connection after each update. The
historical v0.1.0 candidate used `tranche34.0`. Its [release evidence](v0.1.0-release-gate.md)
covers that candidate only. Keep its artifacts separate from new builds.

New connections start Interactive: reads and previews run freely, and each write
needs Touch ID or a trusted client form. A deliberate read-only startup
configuration stays locked. Neither chat nor outer tool permission authorizes a
write. See [permissions](permissions.md), [Mac setup](mac-setup.md) and
[architecture](architecture.md). Use [project summaries](project-summaries.md)
for counts without fetching task content.

Use macOS with Things 3 installed and open. Install Python >=3.11 and uv first;
`python3 scripts/setup.py` validates these prerequisites without changes.
`python3 scripts/setup.py --apply` runs `uv sync --frozen --python 3.11.18`, health
and synthetic verification. uv may download the pinned interpreter/dependencies
and changes only the checkout environment and normal uv caches. It does not
register MCP, create services, enable writes or read tasks. It stops on failures.
The lockfile is authoritative; do not regenerate it just to bypass an install error.

Each uv release has its own [Python download catalog](https://docs.astral.sh/uv/concepts/python-versions/).
The older Mac baseline used uv 0.9.21, whose catalog lacks Python 3.11.18.
If setup cannot find the pinned interpreter, check `uv python list --all-versions`.
CI uses uv 0.13.12 with downloads for both Apple Silicon and Intel Macs. For a
Homebrew installation, use `brew upgrade uv` to refresh the catalog.

Run `.venv/bin/things3-everywhere health` for task-free runtime metadata and app/
dictionary compatibility. This command always runs with `writes_enabled=false`.
`configured_writes_enabled` reports what the environment requested. Neither
field describes an already running client. Detection alone does not test
Automation consent.
macOS requests Automation permission for the launching app to control Things on
first actual access. Ordinary reads require no database access. Existing-task
writes use the local read-only observer. Explicit
`python3 scripts/setup.py --apply --live` adds bounded
production reads without notes. A missing Things app
blocks installation verification even if dependencies installed successfully.
No data is deleted to repair failed installation.

No manually constructed Apple Shortcut is required. The local MCP uses its
bundled AppleScript and verified Things URL routes directly. No user-authored
automation, helper installation, export, review record or Shortcuts permission
is part of setup. Other compatible MCP clients use the same absolute launcher
command and false write-policy environment over stdio.

## Registration and updates

From the checkout:

```sh
repo_root="$(git rev-parse --show-toplevel)" || exit 1
codex mcp add things3-everywhere --env THINGS_ALLOW_WRITES=false -- "$repo_root/scripts/run_mcp.sh"
codex mcp get things3-everywhere
codex mcp list
```

Registration changes persistent Codex configuration and must be run deliberately
by the user. The setup script never executes it. Existing registrations need not
change to load the new tools: reconnect the existing server after finishing handoffs.
To adopt the launcher later, deliberately replace the registered command with the
absolute launcher path while retaining the false write policy.

The absolute launcher path works across working directories; the launcher finds
its own checkout and executes the checkout bootstrap using `.venv/bin/python`.
It does not install dependencies on server startup. Missing executables and
incompatible/missing dependencies produce sanitized startup errors on stderr.
Only protocol messages go to stdout. The bootstrap also rejects a virtualenv
that resolves the bridge to a different checkout. Paths and raw exceptions are
not included in diagnostic errors.

The previous absolute console-script path remains supported, but its shebang
can become invalid when a checkout moves or `.venv` is recreated. The wrapper
avoids that console-script shebang and re-resolves the local interpreter at every
start. Neither approach makes a running interpreter adopt a recreated virtualenv.
Running `uv run` on every connection adds environment resolution and possible
installation to startup; it was not selected. No new packaging system is needed.

Finish active handoffs before updating files or syncing/recreating `.venv`.
Choose the intended revision yourself; setup does not pull, reset or clean.
Rerun setup, restart/reconnect the intended Codex client/server, and call
`things_server_info` on that connection. In the terminal UI, `/mcp` shows active
servers. The installed CLI has no `codex mcp restart` command. Use a client restart
when no supported reconnect action is available. Do not kill unidentified servers.
To disable, deliberately set the existing entry's `enabled=false`; to remove,
run `codex mcp remove things3-everywhere`. These are manual configuration changes.
See the [official MCP configuration guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

## Runtime evidence and stale connections

For routine checks use `things_server_info({"compact":true})` or
`things3-everywhere health --compact`. These skip building and returning
`capabilities` while retaining runtime identity, both write gates, app detection,
source evidence and handoff counts. Health also checks the scripting dictionary.
Use the full response when inspecting operations and their blockers.

`things_server_info({})` reads no tasks and performs no UI action. It returns the
installed package version, explicit bridge schema version, Python version,
platform, non-secret instance ID, UTC service start time, monotonic uptime, write
policy, app detection, capability categories and bounded session counts/limits.
The ID is a diagnostic namespace, not an authentication token or session secret.
`capabilities.operation_capabilities`, introduced in `tranche19.0`, describes
implementation, authorization and scoped acceptance states for the current 35 tools.
Select the applicable operation/creation combination; the metadata grants no
permission and does not probe backend operation health. See the
[capability contract](capabilities.md) and [Tranche 19 report](tranche-19-report.md).

Source revision and dirty status are captured at service startup, separately
from the installed package version. Source hashes describe files on disk at
startup, **not proof of imported code**. `disk_changed_since_start=true` means
restart is needed before trusting correspondence with the checkout. A false
value does not prove all imported code equals disk (an edit could precede service
creation). Unknown source evidence is null. Revisions/hashes never include paths.

Repeated calls on one retained service have the same instance ID. A fresh service
has a new ID. Compare IDs on the actual Codex connection; a standalone health
command or checker creates a different process and cannot diagnose routing of a
historical conversational call. Missing current tools or an older schema can
indicate older code or cached discovery. On the actual connection check for
the schema and inventory above, and that `permissions` reports the profile you
expect. With `THINGS_ALLOW_WRITES=false`, `writes_enabled` and
`approved_creation.enabled` are both false and the three `approved_create.*`
entries list `APPROVAL_INTEGRATION_DISABLED`. Inspect the client-visible tool schemas
for diagnostic `compact`, project `include_open_counts` and batch `include_membership`. Both manual
reveal and show should have `readOnlyHint=false` because they can affect the UI.
Record any unobservable declarations as unavailable. A restart loses cursors
and handoffs.

## Recovery

| Code or observation | Action |
| --- | --- |
| `APP_NOT_FOUND`, `MACOS_REQUIRED` | Use a compatible Mac with Things installed; check an explicit `THINGS_APP_PATH`. No database fallback. |
| `PERMISSION_DENIED` | Review Automation permission for the actual launching app; do not reset permission databases. |
| `EXECUTABLE_MISSING`, `PYTHON_INCOMPATIBLE`, `DEPENDENCIES_MISSING` | Run setup with the pinned runtime in the correct checkout, then reconnect. Inspect local prerequisites if setup fails. |
| `STARTUP_FAILED` or transport failure | Check launcher, installation and client diagnostics privately; raw errors can contain paths. No automatic retry. |
| `SESSION_EXPIRED`, `SESSION_CONSUMED` | Stop; a new baseline requires user authorization and new reveal approval. |
| `SESSION_INSTANCE_MISMATCH` | Different namespace; restart, different routing and fabricated handles cannot be distinguished. Check actual connection info. |
| `SESSION_UNKNOWN`, legacy `SESSION_UNAVAILABLE` | Cause unknown: lost state, unknown input or aged/evicted evidence. Do not diagnose a restart from this alone. |
| `SESSION_HANDLE_INVALID` | Unsupported format; do not reconstruct handles. |
| `ITEM_KIND_UNSUPPORTED`, `TASK_LOOKUP_AMBIGUOUS` | Stop and inspect the exact ID manually. Do not bypass project/type guards or substitute a title. |
| `NOT_FOUND`, unavailable logged task | Absence does not prove completion. Only bounded supported ID lookups are permitted. |
| `TIMEOUT`, uncertain write | Inspect Things manually before any deliberate retry; never convert an uncertain outcome into success or failure. |

15-minute TTL, 32 active snapshots and 128 bounded tombstones remain unchanged.
Expired/consumed diagnostics are available only while corresponding evidence is
retained. Diagnostics count unexpired sessions without consuming them. Reconnects
lose snapshots; approvals and baseline state do not transfer to a new session.

## Verification

Plan every live native integration run with a dedicated fixture scope, a durable
creation ledger, and exact-ID teardown and recovery. Start from the
[fixture ownership procedure](native-acceptance.md#fixture-ownership-and-recovery).

The [target architecture](architecture.md) records the planned boundaries for
remote deployment. The current runtime remains local.

Current CLI connection observations, the source-drift experiment and exact pending
desktop/restart steps are recorded in [Tranche 10](tranche-10-report.md).
Do not treat a successful standalone stdio checker as a Codex restart test.

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/test_offline.py -v
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/test_offline.py --checkers
.venv/bin/python -m compileall -q src tests scripts
.venv/bin/python scripts/check_docs.py
sh -n scripts/run_mcp.sh
git diff --check
```

The opt-in production check is:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_mcp.py --live
```

It discovers 35 tools, checks repeated diagnostic identity and read-only
policy, then reads at most three records per list or search and one exact ID.
This check and the workspace, projection and batch checkers omit notes in
`--live` mode. Add `--include-notes` to one of those commands to allow its
note checks. For the command above, that requests notes on one task detail
only. The `--fake` checks always exercise synthetic note projections.
Only counts and statuses are printed. Task content remains in memory. A lookup
may be explicitly skipped when bounded pages are empty. Health never reads tasks;
the live checker does. Guarded Logbook lookup
is separately read-only verified as recorded in the tranche report.

The Ubuntu and macOS CI jobs use the interpreter in `.python-version` and the
frozen uv lockfile. Both run the offline suite and 18 synthetic MCP checkers.
The offline test launcher resolves imports from the checkout and
accepts unittest discovery options such as `-k NativeAreaContractTests`. On macOS,
app-free AppleScript helpers run without Things. The suite still discovers
dictionary-dependent compile and synthetic-event controls and skips them with an
explicit reason when the Things dictionary is absent. The availability probe
only compiles an inert script. These tests do not require personal task data,
Automation consent or credentials. The full production scripts still require
the installed dictionary to compile.

### Outstanding projection test timeout

The M5B comprehensive offline run reported three 20-second subprocess
timeouts in one [app-free AppleScript projection stress test](../tests/test_projections.py).
All six subcases passed in isolation with their original limits. The full-run
timeouts remain an open test reliability issue. Keep the 601-candidate fixture,
assertions and timeout intact while investigating timing under suite load.

## Workspace reads in local Codex

The local Codex CLI is the primary client. Things Cloud handles cross-device
synchronization. See [workspace reads](workspace-reads.md) for tool arguments, filters,
English-only list resolution, projection and cursor errors. The installed backend
uses AppleScript for reads/Inbox creation and the official URL scheme for
project creation with title, notes, existing tags and date-only deadline. A
title-only project inside an Area passed historical acceptance. Direct-area task
placement remains live untested. See [creation routing](destination-creation.md).
Diagnostics describe implemented capability; app detection
does not establish permission, dictionary or scope availability.

Finish handoffs, reconnect the existing server after these schema changes, and
call info twice on the registered connection. Require matching identities, writes
disabled and the [current runtime checks](#runtime-evidence-and-stale-connections). Check the operation capability model, `things_get_collection`, optional
`things_get_task.include_parent` and `things_query_tasks.filters.notes_contains`. Then discover projects and query one
by its returned stable ID. Do not alter global registration or enable writes.
Standalone checker processes validate their own connection, not client discovery.

The local CLI can [follow all pages](workspace-reads.md#pagination-and-consistency)
in one read-only invocation. For example, to count the returned rows without
printing task content, run

```sh
printf '%s\n' '{"scope":{"kind":"builtin","id":"Today"}}' |
  .venv/bin/things3-everywhere call things_query_tasks --all-pages --summary
```

For just the number of matches, a single page's `matched_count` already
covers the bounded scope. Each additional page rescans that scope.

For notes search, follow the [bounded filter contract](workspace-reads.md#bounded-notes-content-search).
Searching notes reads all summary-filtered candidates before pagination but does
not return them unless `include_notes=true`; candidate/character/UTF-8 limits fail
explicitly. [Tranche 16 acceptance](tranche-16-report.md) distinguishes tested
source behavior, bounded live acceptance, remaining controls and stale registered-client behavior.

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --fake
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_workspace.py --live
```

The live workspace checker returns at most two records per scope and one
continuation page. With `--include-notes` it also requests notes for the
Today pages and one available project. It scans up to 500
summaries per selected scope without notes, discovers small container pages,
selects one project and one area if present, and prints only counts, timings and
validation outcomes. It never reveals or mutates. Notes requests additionally
rescan summaries to detect changes during projection. Use synthetic mode in CI.

The standalone workspace and scheduling checkers sample multiple scopes.
If eight unfinished walks occupy the first process, the checker opens one
additional read-only process for new samples. It checks the schema, source
evidence and write gates and reports `checks.sampling.read_only_sessions=2`.
Each continuation stays on its original connection. The checker closes both
processes on exit. This does not change the registered client's cursor limit.

Production scans above the cap fail; they are not reported as empty or truncated
successes. Read failures do not trigger repair or retries. `PROPERTY_UNAVAILABLE`
means a required workspace property failed; no absence value is fabricated.

Pagination positions are single use. `CURSOR_INVALID`, `CURSOR_UNAVAILABLE`,
`CURSOR_INSTANCE_MISMATCH` and `CURSOR_INCOMPATIBLE` are distinct structured
failures. Unavailable includes expiry, exhaustion and a previously used position.
`COLLECTION_CHANGED` requires discarding prior pages and starting a new query.
`CURSOR_LIMIT` requires finishing an existing walk or waiting for its five-minute
expiry. No approval state is created or transferred by pagination.

The user's 2026-11-15 live Tranche 10 test returned formal `verified` completion,
with only status changed and a separate one-match exact-ID Logbook lookup. This
new result supplements [the historical report](tranche-10-report.md); the failed
Test C and its consumed session remain recorded accurately.


### Reconnect a stale registered CLI connection

Current-session tools expose no MCP restart action, and the installed
`codex mcp --help` offers list/get/add/remove/login/logout, not reconnect. Do not
remove/re-add registration or terminate an active server to force a refresh.
A separate SDK/CLI checker is evidence only about its own fresh process.

Finish active manual handoffs first. Their private snapshots belong to the server
instance. Exit the current CLI with `/quit`, then from this checkout's root run:

```sh
THINGS_ALLOW_WRITES=false codex --no-daemon
```

The installed CLI help and [official command reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli)
document `--no-daemon` as running without the shared background server and
`/quit` as exiting the CLI. This changes no persistent registration. In that
new session, `/mcp` displays active servers, as documented in the
[official MCP guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

Perform the registered-client check there: inspect actual tool schemas; call
`things_server_info` twice and check the [runtime evidence](#runtime-evidence-and-stale-connections). Inspect `filters.notes_contains` on the registered query tool,
then run bounded positive/negative queries using an existing known notes example.
Tranche 16 registered acceptance is recorded in its
[report](tranche-16-report.md#registered-client-acceptance). Registered Tranche 18
lifecycle-window acceptance passed before Tranche 19 development. Registered
Tranche 19 capability acceptance passed before Tranche 20. Registered Tranche 20
projection acceptance passed before Tranche 21; batch acceptance requires a fresh client; a standalone
`scripts/check_capabilities.py --live` check tests fresh source diagnostics only.
For the historical creation checks, preview title-only and full-field project requests explicitly
with `execution="preview"`; discover areas in one bounded page, and preview an
area only if a real returned ID exists. Verify no mutation and exact normalized
fields. Do not declare the registered connection updated from a standalone check
or a startup disk hash alone. Private copyable requests are saved under ignored
`.local/tranche12-6/`; no add URL or execute request is part of this check.

## Typed detail release

Tranche 17 added `things_get_collection` and optional task
`include_parent`. See [detail contracts](workspace-reads.md#typed-details-and-direct-task-parents-tranche-17)
and [acceptance evidence](tranche-17-report.md). Registered Tranche 17 acceptance passed before Tranche 18 source changes.
Registered Tranche 18 and Tranche 19 acceptance subsequently passed. Source
Tranche 21 then needed its own fresh registered acceptance; do not infer loaded code from disk
hashes or standalone SDK checks.
No persistent registration change or forced reconnection is required by this work.

## Logbook lifecycle release

Tranche 18 introduced lifecycle windows, optional date projection and observed
parent filters on `things_query_tasks`. These remain unchanged in source
`tranche20.0` with fourteen tools.
Require the new `completed_from`/`completed_before` and
`canceled_from`/`canceled_before` fields on the actual registered schema after a
fresh client loads it. Both bounds and matching status are mandatory. Run
`THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_lifecycle.py --fake`
and the explicitly read-only `--live` mode for standalone verification. These
are fresh SDK checks, not registered-client acceptance. See the
[contract](workspace-reads.md#logbook-lifecycle-dates-tranche-18) and
[report](tranche-18-report.md). No registration or write-setting change is needed.

## Notes projection release

Source `tranche20.0` keeps fourteen tools and adds `things_get_task.include_notes`
with default true. Lists fetch notes only when requested; task details can omit
source notes, including with parents. Read the [projection contract](read-projections.md)
and [Tranche 20 evidence](tranche-20-report.md). Run
`THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_projections.py --fake`
or use `--live` for existing-data checks. Comparing the two note projections
requires `--live --include-notes`. Registered Tranche 20 acceptance subsequently passed. Source SDK checks do not
reload a retained registered process. The historical Tranche 21 gate required
a fresh Codex client to inspect the actual schema before acceptance.
Do not change persistent registration or write settings to satisfy acceptance.

## Exact-ID batch release

Source `tranche21.0` adds `things_get_tasks`; fifteen public tools retain every
existing contract. Supply 1–25 unique stable IDs; notes and direct-parent context
default off. Review ordered per-item outcomes as well as `found_count`; batch-level
errors return no partial results. See [batch reads](batch-reads.md) for identity,
source projections, error semantics, budgets and non-atomic consistency.

Run `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_batch.py --fake`
for synthetic MCP verification. Explicit `--live` uses bounded existing workspace
controls and prints only sanitized counts, timings and sizes. Add
`--include-notes` for comparisons with notes enabled. It never creates
a fixture. This is fresh-source SDK evidence, not registered-client acceptance.
The historical Tranche 21 gate required fifteen tools, `tranche21.0`, stable
repeated identity and disabled writes; current v0.1.0 requirements are above.
No persistent registration, authorization setting or existing recurrence gate changes.

## Tranche 28 manual deadline clearing

Registered native restoration passed on 2026-11-18 with `tranche26.0`, nineteen
tools, 59 descriptors, stable identity and disabled writes. Fresh registered
Tranches 28, 29 and 30 acceptance passed on 2026-11-18. At that checkpoint source
was `tranche31.0`, with the same tool and descriptor counts. Current v0.1.0
evidence is recorded separately; do not change persistent registration or enable writes. Existing
process-local handoffs cannot move between clients or server instances.

Use the existing [manual workflow](manual-handoff.md#manual-deadline-removal-tranche-28):
prepare `clear_deadline` with no `value`, separately approve reveal, manually
remove only the deadline, then verify once in that same process. An absent
original deadline returns `NO_DEADLINE_TO_CLEAR` without a session. Failed reads
are not absence. Snapshots expire after 15 minutes; verification consumes even
on mismatch or read failure. Before-reveal conflicts retire the session. Preserve
Start/When; it is not part of the comparison. Non-atomic observations cannot
attribute the edit or establish scheduling/recurrence safety. Never automatically
retry, correct, compensate or create another handoff after a failed verification.
Registered Tranche 28 acceptance and live human-clearing acceptance are separate
from source verification. No helper application or Shortcuts setup is required.

## Tranche 29 manual cancellation

Use the existing [manual cancellation workflow](manual-handoff.md#manual-cancellation-tranche-29).
`things_prepare_manual_change({"id":"USER_CHOSEN_STABLE_ID","operation":"cancel"})`
is read-only; omit `value` entirely, including null. Exact typed active membership
and initial open status are required. Already canceled is `ALREADY_CANCELED`
without a session; completed is ineligible. Review the proposal, separately
approve its one reveal, then cancel the task yourself in Things. The agent must
not issue a status-changing command. No live reveal/cancellation is authorized by
read-only preparation or earlier test-task IDs.

After the human reports the action, verify once in the originating process within
15 minutes. Explicit canceled status on the same supported exact ID is mandatory;
title, full notes, observed tags and deadline must remain equal. The guarded reader
checks active/Logbook membership, rejects projects/ambiguity and compares agreeing
overlap. Missing/deleted/Trash-only, failed reads, a cancellation date or location
alone do not establish success. No cancellation date is required. Mismatch or
unavailable evidence consumes the session. Conflicts before reveal retire it.
Stop; do not retry, reconstruct the snapshot, correct, compensate or automatically
prepare another session. Preserve Start/When; scheduling is outside comparison.

At the Tranche 29/31 checkpoint, source retained 19 tools and 59 descriptors and
the registered process remained accepted Tranche 30. These are historical states;
current release evidence is recorded separately. Keep registration and write settings
unchanged. No eligible target has been explicitly chosen for manual cancellation;
the exact future test is conditional on that input. Positive live canceled-Logbook
verification remains incomplete. Evidence: [Tranche 29 report](tranche-29-report.md).

## Tranche 30 manual project movement

Use the existing [manual movement workflow](manual-handoff.md#manual-project-movement-tranche-30):

```json
{"id":"USER_APPROVED_TASK_ID","operation":"move","destination":{"kind":"project","id":"DESTINATION_PROJECT_ID"}}
```

Only an exact open ordinary-task ID and exact existing open project ID are
accepted. Omit `value`; supplied nulls, other destination kinds, titles as lookup
requests and extra fields are invalid. Preparation reads full supported contents,
direct parent and typed source/destination membership with two bounded
observations. Detected conflicts fail closed; sequential reads are not atomic.
Same-project no-ops are inconclusive without a session. Source notes remain private.

Separately approve reveal before its one UI attempt. Changed task fields, source
parent or destination details retire the snapshot. Only the user moves the task
in Things. After their completion report, verify once with the original session
in the same process, within 15 minutes. The exact ID must remain an active open
ordinary task directly in the intended valid project with agreeing membership.
Title, complete notes and deadline must match. Observed tag changes are reported
as added/removed names: placement may be confirmed while overall verification
is inconclusive because direct/inherited tags cannot be distinguished. Do not
compensate by editing tags. Equal observed tags do not establish provenance.

Expiry, failed reads, contradictions, missing/logged tasks or mismatches require
stopping. Verification consumes even on failure. Do not automatically retry,
replace the session, repair, compensate or infer success from source disappearance.
Revalidation does not attribute the actor or exclude every intervening change.
The server cannot prove conversational approval. No move endpoint, raw URL route,
write opt-in, recurrence exception or scheduling change was added. Existing
creation routes, `RECURRENCE_UNSAFE` and `SCHEDULING_UNVERIFIED` remain unchanged.

Fresh-source and registered read-only preparation and no-op controls passed.
Registered `tranche30.0` acceptance passed without changing persistent
registration. Read-only control IDs are
not approved movement targets; old preparation sessions were discarded on process
exit. Live reveal/human movement verification remains pending separate approval.
Evidence and the conditional future acceptance proposal: [Tranche 30](tranche-30-report.md).

## Tranche 31 expanded project creation

`things_create_project` supports title plus any subset of notes, existing tags
and date-only deadline through `things_url_add_project`. Explicit empty notes/tags
are retained; unknown tags and unsupported fields fail before dispatch. The original
Tranche 31 Area gate is superseded by the title-only Stage 3 subset below. No scheduling, child creation,
fallback, repair or automatic existing-data change is added.

Keep normal registered writes disabled. Previews read only and bind no callback.
The original Tranche 31 control required `tranche31.0`, 19 tools and 59 descriptors
on a fresh registered connection with stable identity and writes false. Then review
the exact request and obtain separate approval; only a separately authorized
process-local opt-in plus explicit execute can dispatch. Persistent registration
does not change. After the one callback ID, both integrated and independent
verification must establish genuine typed identity, all content/defaults, open
status, direct area absence and zero children. Stop on unknown or
`accepted_unverified`; retain the private receipt and do not retry or compensate.
Tag equality does not establish inherited/direct provenance. Contract:
[project creation](project-creation.md). Current source evidence, registered-client
status and the unexecuted exact proposal: [Tranche 31](tranche-31-report.md).


## Native area creation — Tranche 32

The Tranche 32 baseline `tranche32.1` exposes twenty tools and 59 operation descriptors. Stage 3
changes only the project tool description/execution subset; other tools persist. `things_create_area` accepts only
`fields.title` and default `execution=preview`; titles map to native area names.
No helper setup, database access, URL area-creation command or Shortcuts bridge
is required. An empty typed areas collection is valid.

Before any future live operation, accept the newly loaded registered interface
and approve the exact request separately. A single authorized CLI invocation may
opt in with `THINGS_ALLOW_WRITES=true` for itself and its children; persistent MCP
registration must stay false. Preview is neither approval nor a reservation.
Creation dispatches one fixed `make new area`, captures its returned ID and reads
that exact typed ID. No callback, retry, fallback, repair or deletion is used.
Preserve private receipts on every outcome. Missing IDs or lost Apple Events do
not authorize recreation or title-based identity recovery.

The independent `scripts/check_created_area.applescript` accepts
`{"area_id":"RETURNED_NATIVE_ID","fields":{"title":"EXACT_APPROVED_TITLE"}}`
on JSON stdin. It independently checks one genuine `tsaa` area, name, empty tags,
zero area-collection to-dos and zero assigned projects. It is read-only. Production
also distinguishes direct to-dos from project children; the independent zero-total
condition is deliberately stronger for a newly empty area. Both project counting
paths scan at most 500 application projects because area does not declare a
`projects` collection in the installed dictionary. Failed counts are unavailable,
never zero. See the [staged proposal](tranche-32-report.md#staged-future-acceptance).

No live area creation or placement is authorized by implementation. Direct-area
task optional fields and optional-field project-Area placement retain their blockers;
automatic existing-item edits and scheduled creation retain recurrence/scheduling
restrictions. Do not reconnect clients or alter registration during a handoff.


## Project creation inside an existing Area — Tranche 32 Stage 3

Source `tranche32.1` supports title-only `things_create_project` with an exact
existing `area_id`. Keep normal registration read-only. First accept the new
schema/tool description in a fresh Codex client; the older registered process
cannot establish new-contract acceptance from a disk hash. No registration edit
or additional setup helper is required. Retain private receipts before reconnecting.

Preview the exact request and confirm one typed `tsaa` destination, the exact
Area ID/name, zero duplicate project names and only `READ_ONLY`. Optional supplied
notes, tags or deadline remain blocked by `PROJECT_AREA_UNVERIFIED`, including
explicit empties. Unfiled combinations remain supported. Preview must dispatch
no URL, bind no receiver and navigate nowhere.

Only new separate exact-request approval permits one production CLI invocation
with `THINGS_ALLOW_WRITES=true` scoped to it and its children. The existing
`add-project` route sends exact `area-id`, never creates unfiled then moves.
After the correlated callback, require genuine unique `tspt` identity, exact
contents/defaults, open status, zero children, exact direct Area parent, unique
`tsaa` Area and one matching reverse project membership. Run the independent
`scripts/check_created_project_container.applescript` read-only with JSON stdin:
`{"project_id":"ACTUAL_CALLBACK_ID","fields":{"title":"EXACT_APPROVED_TITLE"},"area_id":"EXACT_AREA_ID"}`.
Keep the Tranche 31 date comparison correction; a verifier error is not approval
to change a postcondition or recreate the project.

A lost dispatch/callback is `unknown`; an acknowledged ID with failed placement
or unavailable evidence is `accepted_unverified`. Preserve every receipt and
valid ID, inspect only that ID read-only, and stop. No retry, fallback, assignment,
repair, replacement, deletion, cleanup or automatic progression is authorized.
The reverse scan uses bounded public relationships, not an independent database;
reads are non-atomic. The separately approved project-in-Area control subsequently passed both verifiers.
See [project contract](project-creation.md) and [source report](tranche-32-stage3-report.md).


## Native top-level tags — Tranche 33

Source `tranche33.0` exposes 21 tools and 59 descriptors. `things_create_tag`
accepts only `fields.title` and optional `execution` (default preview). Native
`name` preserves the exact 1–80-character Unicode title. Commas, line breaks,
surrounding whitespace, unknown fields and parent/item assignment are rejected.

Complete typed application-tag discovery is capped at 500 objects / two megabytes
of names. Exact, case and compatibility-normalization collisions block creation.
The existing native transport carries fixed JSON operations, one process-local
attempt and the shared service write lock. Separate exact approval, process-local
write opt-in and explicit execution remain mandatory. One `make new tag` result
supplies the ID; production and independent readers require unique genuine `tstg`
membership, exact name and observed parent absence. No callbacks or UI actions.

Discovery retains IDs/names/parent IDs, stable ordering, cursor expiry and change
checks. Missing ancestors, cycles and conflicting identities fail without repair.
No notes are accessed. Observed item tags do not establish direct/inherited
provenance. No global usage index, rename, deletion, reparenting or implicit
unknown-tag creation is added. Registered Tranche 33 and one separately approved native tag control subsequently
passed both readbacks. That checkpoint's registered MCP was `tranche33.0` with
writes disabled. The later v0.1.0 gate accepts Classification B evidence for
`tranche34.0`; historical tag identity does not imply current availability.
Contract, verifier stdin and recovery: [native tags](tag-creation.md).


## Scoped tag usage — Tranche 34

The historical registered `tranche34.0` runtime passed the bounded controls with writes disabled. The owner
accepts Classification B evidence equivalence for v0.1.0; full raw declarations
from the embedded connection remain inaccessible. Source CLI/SDK evidence remains
separate from actual registered evidence. Keep persistent registration unchanged.

`things_tag_usage` requires exact `tag_id` and one explicit builtin/project/Area
scope. It never reads notes, creates tags, assigns items or navigates. Default
summary returns no task contents; explicit ID/status pages reuse workspace cursors.
Tag identity/name/hierarchy and scope digests invalidate detected changes. All
candidate/response caps fail without partial totals. See the complete
[contract and read-only registered acceptance plan](tag-usage.md).

Verification commands (execution-path checks use synthetic data):

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
.venv/bin/python scripts/check_tag_usage.py --fake
.venv/bin/python -m compileall -q src tests scripts
.venv/bin/python scripts/check_docs.py
git diff --check
```

Run every established synthetic MCP checker with `--fake`, compile every native
AppleScript source with `osacompile` without executing mutation scripts, and check
`run_mcp.sh` using `sh -n` and `zsh -n`. Source/registered counts, live coverage and
verification logs are recorded in [Tranche 34](tranche-34-report.md).

## Tranche 35 installation and release gates

[Release readiness](release-readiness.md) is the current installation, Automation,
security/privacy, lifecycle and verification guide. Setup retains --apply/--live,
checks complete resources and launcher permissions, isolates uv to checkout .venv
and keeps writes disabled. Preflight changes nothing. Health reads no tasks.

For removal, finish handoffs and exit the client, inspect `codex mcp get
things3-everywhere`, then deliberately run `codex mcp remove things3-everywhere`
yourself. Setup never removes registrations. Removing .venv or the checkout is a
separate deliberate filesystem action; preserve private receipts first. Things
data and Automation settings need no reset.

Use the [fresh registered prompt](tranche-35-acceptance.md) after updates. The
unchanged schema name does not prove a running process loaded transport hardening.
Exit the old CLI and start a fresh `THINGS_ALLOW_WRITES=false codex --no-daemon`
client; verify process start time and actual declarations. Standalone checks are
evidence only about their own new processes.
For this v0.1.0 candidate the owner accepts the documented Classification B
evidence equivalence. Raw same-connection declaration parity remains unavailable;
the original strict requirement and historical acceptance prompt are preserved.
