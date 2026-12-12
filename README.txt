Things3 Everywhere
==================

A local CLI and Model Context Protocol (MCP) server for Things 3 on macOS.
It uses AppleScript and the Things URL scheme. Use it from a terminal, Codex
or another local stdio client. No custom Shortcut or remote service is needed.

Writes are off by default. The current checkout exposes 23 tools and 63
operation descriptors under schema tranche39.1. The older v0.1.0 candidate
used tranche34.0. The current checkout still needs Mac and client acceptance.

Set up on a Mac
---------------

Install Things 3, Python 3.11 or later and a recent uv (CI uses 0.13.12).
Open Things, then run these commands from the checkout. Setup uses the
Python pin in .python-version and the dependencies in uv.lock.

  python3 scripts/setup.py
  python3 scripts/setup.py --apply
  .venv/bin/things3-everywhere health --compact

The first command checks prerequisites. The second prepares .venv, checks
the Things dictionary and runs a synthetic MCP check. Neither reads tasks
or changes client settings. macOS may ask for Automation access on first use.

Try it from the terminal
------------------------

  export THINGS_ALLOW_WRITES=false
  .venv/bin/things3-everywhere call things_today --summary </dev/null
  printf '%s\n' '{"kind":"project","include_open_counts":true,"page_size":100}' |
    .venv/bin/things3-everywhere call things_list_collections --all-pages
  printf '%s\n' '{"scope":{"kind":"project","id":"PROJECT_ID"}}' |
    .venv/bin/things3-everywhere call things_query_tasks --summary
  printf '%s\n' '{"fields":{"title":"Buy milk"},"execution":"preview"}' |
    .venv/bin/things3-everywhere call things_create_task --summary

Use the exact project ID from discovery. Full results can include private
content. --summary prints counts and outcomes without item names, IDs or
notes. It limits output only. To avoid fetching notes, request the appropriate
projection. In particular, things_get_task includes notes by default.
things_get_tasks reads up to 25 exact IDs and omits notes by default.

Use --all-pages on things_list_collections and things_query_tasks. For
things_tag_usage, also set include_items=true. The CLI starts a fresh read,
follows the cursors in one process and prints one result. Add --summary for counts.
For Today or Inbox pagination, pass that built-in scope to things_query_tasks.

Connect Codex
-------------

For a new registration, use the absolute launcher path and keep writes off.

  repo_root="$(git rev-parse --show-toplevel)"
  codex mcp add things3-everywhere --env THINGS_ALLOW_WRITES=false -- "$repo_root/scripts/run_mcp.sh"
  codex mcp get things3-everywhere

After reconnecting, call things_server_info with {} for the full capability
catalog. Repeat with {"compact":true} for a smaller status check. Check
for the same instance_id, the current schema, writes_enabled=false and
approved_creation.enabled=false. A CLI call starts a new process. Keep one
MCP connection for manual paging and handoffs. Cursors expire after five
minutes and handoffs after fifteen. Finish them before restarting.

How to use the bridge
---------------------

* For project totals, use include_open_counts. For details, query one built-in
  list, project or direct Area at a time. Most pages return up to 100 items.
  The scan limit is 500 candidates. Logbook requires an explicit scope.
  See docs/workspace-reads.md, docs/project-summaries.md and docs/tag-usage.md.
* For creation, start with a preview. Omitted destination means Inbox for an
  unscheduled task. Execution needs separate approval and a process-local
  write policy. An uncertain creation needs exact-ID review before any retry.
  See docs/destination-creation.md and docs/project-creation.md.
* The separate things_create_task_approved form is disabled in production
  pending an interactive client check. Chat or tool permission cannot replace
  the form. See docs/approved-creation.md.
* Automatic edits and completion remain blocked because recurrence is unknown.
  Scheduling is preview-only. Use docs/manual-handoff.md for human changes.
  Showing or revealing an item can change focus and needs explicit permission.
* Remote synchronization is on hold. The optional Telegram digest and phone
  workflows are independent. See docs/telegram-setup.md and docs/mac-setup.md.

Offline development
-------------------

  uv sync --frozen
  THINGS_ALLOW_WRITES=false .venv/bin/python scripts/test_offline.py -q
  .venv/bin/python scripts/test_offline.py --checkers

CI covers Linux and macOS. Some tests need the installed Things dictionary.
The offline suite supplies synthetic task data. Routine live MCP, workspace,
batch and projection checks omit notes unless given --include-notes. Live
tests and cleanup have separate requirements in docs/native-acceptance.md.

For setup and recovery, see docs/operations.md. Current capability details
are in docs/capabilities.md. For release evidence and limits, see
docs/release-readiness.md and docs/v0.1.0-release-gate.md.
Project-owned code is MIT licensed. See LICENSE and docs/license-dependencies.md.
