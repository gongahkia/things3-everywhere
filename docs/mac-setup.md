# Things3 Everywhere

Use this guide for setup and verification on a Mac.

Install
Things 3 and the locked Python dependencies, configure an MCP client with the
absolute launcher path, and grant normal Automation access when needed.

A local bridge to Things 3 through supported automation interfaces. Version
`0.1.0` provides a reusable Python adapter, a CLI, and a local stdio MCP server for Codex.
It is not an independent task manager or an official Cultured Code product.

**New MCP connections start Interactive by default.** Reads and previews run
without a confirmation. Live execution needs server authorization. An explicit
`THINGS_ALLOW_WRITES=false` keeps an existing registration locked read-only.
The original Tranche 01 development Mac
intentionally lacked Things; `APP_NOT_FOUND` was expected in that environment.
Later Mac verification established read-only access and the tests recorded in
[manual handoffs](manual-handoff.md). Dedicated fixture runs supplied separate
native evidence for ordinary task mutations on Things 3.24.1, build 32401504.

The [current server](operations.md) covers Today, Inbox, title search, exact-ID single/batch reads,
collection discovery/details, scoped queries, navigation/selection, task/batch/project
creation, native Area/tag creation, tag usage, guarded updates/completion, diagnostics and prepare/reveal/verify for
[manual handoffs](manual-handoff.md). Write tools default to preview or require
separate approval. Live ordinary task changes require write opt-in, exact-ID
readback and the build-scoped eligibility checks below.
The owner accepts Classification B registered evidence equivalence for the
historical v0.1.0 candidate; exact raw declarations from the embedded client remain
inaccessible. See [release policy and testing limits](release-readiness.md) and
[MIT license scope](license-dependencies.md). Historical live acceptance does not
establish current object availability. No publication is authorized by this guide.

## Local setup and read-only use

Requires macOS and Things 3 for live access. The locked development runtime is
Python 3.11.18 (`.python-version`); the package supports Python >=3.11. Install
[uv](https://docs.astral.sh/uv/) with a [current Python catalog](operations.md)
and run these commands from the repository.

```sh
uv sync --frozen
THINGS_ALLOW_WRITES=false .venv/bin/things3-everywhere doctor
THINGS_ALLOW_WRITES=false .venv/bin/things3-everywhere call things_today --summary </dev/null
THINGS_ALLOW_WRITES=false .venv/bin/things3-everywhere call things_inbox --summary </dev/null
```

`doctor` checks app metadata and the scripting dictionary without reading tasks.
It exits nonzero if unavailable. `--summary` prints only counts/outcomes. Omit it
only when you want task content displayed. Task content returned through MCP is
available to its client/model; keep diagnostics and transcripts private.

The adapter looks for `Things3.app` or `Things.app` in `/Applications` and
`~/Applications`. For another location, set `THINGS_APP_PATH` to the absolute app
bundle path. It checks the bundle ID. No `.env` file is loaded automatically.

On the first live read, macOS may request **Automation → Things** permission for
the app launching the server. Grant only that permission if you want live access.
No Full Disk Access, Accessibility permission, URL token or Cloud credentials are
needed. Permission denial is an error; there is no fallback or permission bypass.

Before a first live integration test, inspect the installed dictionary in Script
Editor → File → Open Dictionary → Things, or run `sdef` on its app bundle. The
diagnostic checks required term names; it does not prove operational semantics.

## APP_NOT_FOUND and other runtime outcomes

Source review: `find_app` reads `Contents/Info.plist` at a configured absolute
`.app` path, or at four combinations of system/user Applications and
`Things3.app`/`Things.app`. It requires bundle ID `com.culturedcode.ThingsMac`.
It does not use Spotlight, inspect a process list, or require an already running
app. A configured path replaces the default candidates. Only after metadata
matches does the transport check the dictionary and invoke `osascript`.

| Outcome | Meaning and next action on the target Mac |
| --- | --- |
| `APP_NOT_FOUND` | No candidate with readable, matching metadata was found. This code alone is not proof of absence everywhere: missing/unreadable/malformed metadata is skipped. On the development Mac, the user's confirmation establishes intentional absence. Use a Mac with Things installed for live checks. |
| `INVALID_CONFIG` | The explicit app path is not an absolute `.app` path; correct that process's configuration. |
| `MACOS_REQUIRED` | Live AppleScript needs macOS; use synthetic checks on other platforms. |
| `DICTIONARY_UNAVAILABLE` / `UNSUPPORTED_INTERFACE` | Dictionary extraction failed or expected terms were absent; inspect the installed dictionary manually. Do not substitute database access. |
| `PERMISSION_DENIED` | macOS denied Automation access. Review only the launching app's Things permission; do not reset permission databases or request Full Disk Access. |
| `TIMEOUT` / `APP_UNAVAILABLE` | A subprocess/event exceeded its timeout, or Things was unavailable at execution. Stop and inspect the target Mac before a deliberate retry. |
| `SCRIPT_FAILED` / `INVALID_RESPONSE` | Execution or response validation failed; this is not evidence that the app is absent. Keep output private and investigate the specific interface. |

No detection repair was justified by the development Mac's expected absence.
Offline tests use a deliberately absent fixture path to verify production errors
without searching actual app locations, launching Things, or prompting for access.
There is no automatic fake-data fallback.

## Portable verification on a Mac with Things installed

Start **inside an existing checkout** of `gongahkia/things3-everywhere` on that
Mac. These commands discover its root; they do not transfer files or select a
revision:

```sh
repo_root="$(git rev-parse --show-toplevel)" || exit 1
cd "$repo_root"
git remote -v
git rev-parse HEAD
git status --short
test -f scripts/check_mcp.py
```

Check the remote identity before continuing. The intended reviewed code must
actually be present on this Mac, including `scripts/check_mcp.py` and its tests.
A commit hash does not describe uncommitted changes. Tranche 04's report records
its baseline revision and changed files; those changes were **not committed or
pushed by the agent**. Do not assume GitHub or another checkout contains them.
Arrange your own reviewed revision/transfer separately, preserving local changes;
this runbook performs no checkout, reset, commit, push, or file transfer.

Use the repository's pinned environment rather than whichever Python the shell
prompt displays. With `uv` available:

```sh
uv sync --frozen
.venv/bin/python --version
uv pip check
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen python scripts/check_docs.py
uv run --frozen python scripts/check_mcp.py --fake
```

`--fake` explicitly uses synthetic Things data through the production server's
main/SDK/stdio path, with only the service's adapter replaced. It is an offline
transport check, not a Things integration test. The test-only fixture has a
fail-on-write adapter in read-only mode. It is not selectable through production
server configuration. No credentials are needed. To check digest behavior too:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/things3-everywhere digest preview --fake
```

This prints a synthetic local preview.

**On the target Mac only**, inspect the Things dictionary manually as described
above. Then run the diagnostic and the bounded MCP read check:

```sh
(
  export THINGS_ALLOW_WRITES=false
  .venv/bin/things3-everywhere doctor &&
  .venv/bin/python scripts/check_mcp.py --live
)
```

If the app is in a nonstandard location, supply its known absolute bundle path
through `THINGS_APP_PATH` inside this subshell; do not copy a path from another
Mac. The subshell's write restriction does not change persistent configuration.
The first actual read may request normal Automation consent. The user must grant
it manually for the launching application if desired. A denial stops the check;
there is no repeated prompt, permission bypass, or automatic retry.

The script launches the actual production MCP entry point and performs initialize,
tool discovery, Today, Inbox, a synthetic unlikely-to-match title search, and
get-by-ID for one item from those bounded results. The live check excludes
notes by default. Add `--include-notes` only to check that one detail's notes.
Each list is limited to **3**
items. With no item available, lookup is explicitly **SKIPPED**, not fabricated.
It formats the returned Today subset locally in memory; the usual partial-list
notice applies if capped. The checker is read-only.

Only counts, schema-check outcomes, and allowlisted error codes are printed.
Task titles, requested notes, IDs, and digest text stay in local memory. No response
files are saved. Child stderr and unexpected exception details are suppressed.
Each tool wait is bounded, and the child process ends when the check exits.
Exit 0 means the requested checks passed (lookup may be skipped); exit 1 means
blocked/failed. The output identifies `synthetic` versus `live_read_only` and
never changes mode after failure.

A live PASS establishes successful reads and validated structure, not equality
with the Things UI. Compare privately in Things and record that separately.
Things determines Today using the target Mac's local state/day; the digest's
date heading uses Asia/Singapore by default. Run native writes separately with the fixture ledger.
The [controlled write test](manual-write-test.md) is user-invoked and is not part
of this runbook. No Codex registration is required to run the MCP check.

## Codex registration

After `uv sync --frozen`, from the repository root:

```sh
codex mcp add things3-everywhere -- "$PWD/scripts/run_mcp.sh"
codex mcp list
```

The shell expands `$PWD` to an absolute executable path. This syntax was checked
against [official OpenAI MCP documentation](https://developers.openai.com/codex/mcp)
and local CLI help. Registration is a command for you to run; development did not
change global Codex configuration. Restart the client/session after configuration
changes; `/mcp` shows active MCP servers in the Codex terminal UI.

For a direct stdio launch:

```sh
THINGS_ALLOW_WRITES=false scripts/run_mcp.sh
```

This waits for MCP protocol messages on stdin. Startup, reads and previews open no
network listener. Authorized URL-based task and project creation use a bounded
loopback callback receiver. See [creation routing](destination-creation.md).
Stdout contains only protocol traffic; redacted diagnostics use stderr.

## Tool contract

These are the detailed tools, listed when `THINGS_TOOLSET=detailed`. By default a
client sees the [general tools](general-tools.md), which run on top of them.

| Tool | Input and behavior |
| --- | --- |
| `things_server_info` | Task-free runtime, policy and session counts. Use `compact=true` to omit the capability catalog. |
| `things_today` | Actual Things Today list; `limit` 1–100, default 50; `include_notes` default false. |
| `things_inbox` | Actual Inbox, same result options. |
| `things_search` | Required `query`; matches open task titles with Things' AppleScript `contains` semantics. Same result options. No notes, completed-task or Logbook search. |
| `things_get_task` | One exact ID. Notes default to included. Set `include_notes=false` for a notes-free read. |
| `things_get_tasks` | 1–25 distinct exact IDs, ordered results. Notes, parent IDs and membership checks are opt-in. |
| `things_get_collection` | One typed project or Area. Only projects support optional notes. |
| `things_tag_usage` | Observed counts in one scope for an exact tag. Item IDs and statuses are opt-in. |
| `things_get_selected_tasks` | Read up to 25 selected ordinary tasks without changing selection. |
| `things_show_item` | Preview a typed task, project or Area. Showing it requires explicit UI approval. |
| `things_create_task` | `fields` with required title; optional top-level destination and execution. Inbox retains existing fields; project execution supports title, notes (10,000 characters), existing tags and date-only deadline; direct Area execution supports title only. With `when` (`today`, `evening`, `anytime`, `someday` or a date from today on) or `checklist` (1–100 item titles), any field works in every destination, including an Area. Defaults to preview. |
| `things_create_task_approved` | Create one task after approval of the exact request. Used when `approved_creation.enabled` is true. |
| `things_create_tasks` | Preview 1–5 requests. A separately approved batch stops on the first unverified item. |
| `things_create_project` | Preview a new unfiled project or a title-only project in an exact Area. |
| `things_create_area` | Preview an empty Area with an exact title. |
| `things_create_tag` | Preview one top-level tag. |
| `things_update_task` | Preview or execute one change for an eligible task ID: title, notes, tags, deadline, `when`, status, or a move to a project, an Area or the Inbox. |
| `things_complete_task` | Preview or complete one eligible open task by exact stable ID. |
| `things_update_project` | Preview or execute one change for an exact project ID: title, notes, tags, deadline, `when`, status or Area. |
| `things_update_area` | Rename one Area or replace its tags. |
| `things_update_tag` | Rename one tag or put it under another tag. |
| `things_delete_task` | Move one task to Things' Trash. Never empties the Trash. |
| `things_delete_project` | Move one project to Things' Trash. Its tasks go with it. |
| `things_restore_task` | Put back one trashed task where the original place can be verified. |
| `things_restore_project` | Put back one trashed project where the original place can be verified. |
| `things_get_checklist` | Read a task's checklist items in order with their status. Read-only. |
| `things_get_headings` | Read a project's headings in order. Read-only. |
| `things_create_task_under_heading` | Create one task under an existing heading by exact heading ID. |
| `things_create_project_with_headings` | Create one project with ordered headings and tasks. No tags. |
| `things_permissions` | Request, narrow or end a session's approved capabilities. See [permissions](permissions.md). |
| `things_prepare_manual_change` | One stable ID, operation and replacement value; private 15-minute snapshot, no UI or task mutation. |
| `things_reveal_manual_change` | Explicitly approved UI reveal using the returned session ID; no task mutation. |
| `things_list_collections` | Bounded project/area/tag/built-in discovery; stable IDs and process-local pagination. |
| `things_query_tasks` | One bounded explicit scope; title/notes/status/tag/deadline AND filters. Notes searched before pagination, summaries returned by default; see [workspace reads](workspace-reads.md). |
| `things_verify_manual_change` | Consume the snapshot and compare the same stable ID in the active to-do collection or Logbook after the human edit. Ambiguous records are inconclusive. |

Today, Inbox and title search return `tasks`, `count`, `limit` and `has_more`.
Workspace pages return `page_size` and cursor metadata. Use
[`--all-pages`](workspace-reads.md#pagination-and-consistency) to collect
workspace results in one CLI invocation, or keep one MCP connection for manual
paging. A new CLI process cannot continue a previous cursor. Things selects
matching task references before the cap is applied. Each page holds at most 100 records. Large
libraries can time out. Use a narrower search; no automatic retry occurs. Order
and text matching follow Things, not a separately implemented search index.

Task fields: `id`, `title`, `notes` when requested, `tags`, `deadline` (ISO date or
null), `status` (`open`, `completed`, `canceled`), and `recurrence` (`unknown` for
this live adapter). A missing start-date field means unsupported, not unscheduled.

| Writable field | Semantics |
| --- | --- |
| `title` | Nonblank text, at most 500 characters. Replacement only; cannot clear. |
| `notes` | Text, at most 20,000 characters. Replacement only; `""` explicitly clears. |
| `tags` | Up to 25 distinct existing names, each at most 80 characters. Updates replace the task's tags, and `[]` clears them. |
| `deadline` | A local date in `YYYY-MM-DD`. On update, `null` clears the due date. |
| `when` | On update, schedule an open task without a reminder for a local date in `YYYY-MM-DD`. On creation, also `evening`, dates from today on, and a reminder time (`2030-05-01@14:00`). |
| `checklist` | On creation only: 1–100 item titles in order. |
| `status` | Use `canceled` or `completed` on an open task and `open` on a completed or canceled task. |
| `project_id` | Move an open task into an open ordinary project, in an Area or not. It keeps its start, dates and checklist. Supply the exact destination ID. |
| `destination` | Move an unheaded, open, unscheduled project task to Inbox with `{"kind":"builtin","id":"Inbox"}`. |

Executed updates take one field at a time and verify the exposed unchanged
fields. These single-purpose tools do not change reminders, existing checklists or headings;
`things_change` does, [with the Things token](general-tools.md#edits-that-need-the-things-token). Recurrence changes are unavailable.
Destination is a separate top-level creation
argument. Project notes are capped at 10,000 characters, retaining the 20,000
Inbox limit. One combined project request passed live acceptance. Direct areas
share the URL route with title-only execution; additional area fields remain
preview-only until separately accepted. [Destination semantics](destination-creation.md)

## Write safety

Live execution needs a permit for the exact operation and
`execution: "execute"` on that call. See [permission setup and migration](permissions.md)
for scoped sessions, forms and compatibility modes. The standalone task CLI
retains its legacy environment opt-in. Native eligibility and verification apply
to both surfaces.

Results distinguish `preview`, `verified`, `accepted_unverified` and `unknown`.
Errors include a fixed code/message and outcome. A creation preview resolves the destination and requested existing tags, and
reports route/policy blockers. It does not establish future eligibility, human
approval or the ability to execute later.
The service reads the affected stable ID after dispatch and compares the
expected state, including unchanged exposed fields for updates. It does not
claim verified success from a subprocess exit code alone.

No write is retried automatically. A timeout, process failure, invalid receipt,
partial write or failed read-back can leave an uncertain result. Inspect Things
before a manual retry; this bridge offers no rollback or transaction with Things.
Other apps and Cloud sync can change tasks between calls. Cloud sync was not
tested and is not a success criterion for local verification.

Use `things_server_info` to check the effective permission profile. Find the
task, inspect its exact ID, and preview the change before requesting execution.
Existing-task mutations are reviewed on Things 3.24.1 build
32401504. They use a bounded, read-only SQLite snapshot of the exact target and
project relationships, followed by an exact-ID AppleScript mutation and readback.
For an ordinary task under a heading, the gate resolves the exact heading and
project and checks the resulting project against AppleScript. Moving headed
tasks and moves involving areas remain outside the supported scope. The gate
rejects recurring, ambiguous and mismatched observations, and unreviewed builds
or schemas. These checks are sequential with respect to other Things clients and
Cloud sync.

### Browser behavior

Reads, previews, ordinary task updates and Inbox creation use AppleScript.
Project creation and task creation in a project or directly in an area use
Things URLs. The launcher automatically checks the compatible background
callback app in `~/Applications/Things3Everywhere Callback.app`.
Building it requires Apple's Swift command line tools. It runs on demand and
exits after two seconds. It handles only its own callback scheme and hands
acknowledgments to the waiting bridge over a private local socket. The default
browser assignment and normal Codex registration stay intact.

```sh
.venv/bin/python scripts/install_callback_app.py
```

The installer is idempotent. Pass `--repair` to rebuild a recognized incompatible
bundle. Set `THINGS_CALLBACK_APP` only for a nonstandard location. Start a fresh
server after installation or repair. If `things_server_info` reports an
unavailable helper, fix it or explicitly configure `THINGS_CALLBACK_MODE=http`
for browser callbacks. HTTP acknowledgment preserved Helium's exact tab set in
acceptance and briefly brought the browser to the foreground.
The bridge independently reads back the native object on either route and
never switches routes or retries after dispatch. If creation is uncertain,
inspect its returned ID when available before any new attempt.

On macOS 26.5.2 and Things 3.24.1 (32401504), the background app delivered
verified project and task receipts without either it or Helium coming to the
foreground. Helium's exact window and tab IDs stayed the same. Things itself
can still come forward when opening a Things URL.

Call `things_server_info` on the current connection and start a fresh client
session if `disk_changed_since_start` is true.

## Architecture and verification

| Location | Responsibility |
| --- | --- |
| `src/things3_everywhere/adapter.py`, `transport.py`, `things.applescript` | Supported AppleScript adapter; fixed source, JSON data on stdin, bounded subprocess timeouts, sanitized errors. |
| `model.py`, `validation.py`, `safety.py`, `service.py` | Reusable task model, validation, policy, preview/execute handling and read-back verification. |
| `tools.py`, `server.py` | 24 MCP tool declarations and stdio transport using the official MCP SDK. |
| `cli.py`, `runtime.py` | Local diagnostics, calls, and environment wiring. |
| `tests/` | Synthetic adapter, subprocess and MCP protocol tests. Never real Things tasks. |

The MCP SDK is pinned to `mcp==1.30.0`; all resolved dependencies and hashes are
in `uv.lock`, and the build backend is pinned. The SDK brings transitive web
packages. The bridge starts stdio and uses an ephemeral localhost callback receiver for URL creation. Things Cloud handles synchronization.

```sh
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen python -m compileall -q src/things3_everywhere tests
```

See [the upstream review](upstream-review.md) for exact inspected revisions,
licence findings and the decision to write an original adapter. Neither upstream
is a dependency and no upstream source or database fixture was copied. The owner
subsequently selected MIT for v0.1.0; see [license scope](license-dependencies.md).
The [Tranche 01 report](tranche-01-report.md) remains historical evidence of
checks actually performed and the integration gaps at that time.

## Disable or remove

Keep `THINGS_ALLOW_WRITES=false` and restart the server/client to ensure a
previous process with opt-in has exited. To disable the MCP entry without
removing it, set `enabled = false` under its existing `mcp_servers` entry in your
Codex configuration. To remove it:

```sh
codex mcp remove things3-everywhere
```

Stop any manually launched stdio process with Ctrl-C. If desired, revoke the
launching app's Things Automation permission in System Settings. There is no
daemon to uninstall and no task database to migrate.

Tranche 08 adds bounded session diagnostics and exact five-field comparisons;
notes and deadline handoffs passed live verification. Completion and Logbook
membership were independently verified, but the formal completion handoff failed
its active-collection kind check. [Tranche 08.1](manual-handoff.md#tranche-081-completed-task-verification)
adds a verification-only active/Logbook lookup. Preparation and reveal remain
active-only; completion preparation requires open status. A fresh read of a
completed item does not restore a consumed snapshot or establish a formal pass.
Reconnect the existing MCP process after loading these source changes; leave its
registration and `THINGS_ALLOW_WRITES=false` unchanged. Sessions do not survive
that reconnection.

## Tranche 09 installation and diagnostics

The historical Tranche 09 tool count was eleven, including task-free `things_server_info`.
The Tranche 09 runtime tool adds no task-editing capability.
Use [installation and operations](operations.md) for the reproducible setup,
checkout-relative launcher, health checks, reconnect instructions and recovery
codes. Existing write restrictions and manual approval requirements still apply.

## Tranche 35 installation baseline

Verified host: macOS 26.5.2, Apple Silicon, Things 3.24.1, CPython 3.11.16 and uv
0.9.21. The installed Things bundle declares macOS 13.3 minimum: a prerequisite
floor, not bridge acceptance on every OS. Intel and other Python 3 versions are
unverified. Package metadata allows >=3.11; bootstrap/setup accept 3.11 through
3.x. Setup now installs 3.11.18. A new native check is pending. Intel Macs
need a source build of the locked cryptography package. See the
[architecture limits](release-readiness.md#requirements-and-installation).

[Release readiness](release-readiness.md) records isolated installation and real
permission scenarios that remain unexercised. Health does not launch Things or
request Automation; an explicitly requested native read may trigger normal consent
or start the app. Opening Things yourself first keeps its lifecycle under your
control. No Full Disk Access, Accessibility or Cloud credentials are required.
