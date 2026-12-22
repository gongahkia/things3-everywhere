[![Things3 Everywhere v0.1.0 in development](https://img.shields.io/badge/Things3_Everywhere_v0.1.0-in_development-blue)](./docs/release-readiness.md)
[![Offline checks on Linux and macOS](https://img.shields.io/badge/offline_checks-Linux_%7C_macOS-555?logo=githubactions&logoColor=white)](https://github.com/gongahkia/things3-everywhere/actions/workflows/offline.yml)

# `Things3 Everywhere`

<p align="center">
<img src="./asset/logo/icon.png" width="50%" alt="Things3 Everywhere mascot, a 3D Things tray running in orange sneakers and white gloves">
</p>

A local CLI and [Model Context Protocol (MCP) server](https://modelcontextprotocol.io/docs/getting-started/intro) for [Things 3](https://culturedcode.com/things/) on macOS.

## Rationale

Halfway through a code review, you spot a database migration that needs a second look. Before adding a reminder, you want to know if it’s already in Things.

With `Things3 Everywhere`, you can search from the terminal or ask your coding agent to check. Look up the deadline if the task exists, or preview a new Inbox item if it doesn’t.

The bridge talks directly to Things on your Mac. You don’t need a custom Shortcut or a hosted service.

## Stack

* *Runtime* · [Python 3.11+](https://www.python.org/)
* *Automation* · [AppleScript](https://culturedcode.com/things/support/articles/2803572/) and the [Things URL scheme](https://culturedcode.com/things/support/articles/2803573/)
* *MCP* · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) over stdio
* *Package management* · [uv](https://docs.astral.sh/uv/)

## Usage

> [!NOTE]
> Open Things 3 on your Mac and install Python 3.11+ and a recent version of [uv](https://docs.astral.sh/uv/getting-started/installation/). **Every write needs your approval.** Reads and previews don’t.

1. Clone the repository and run setup. The first setup call checks prerequisites. `--apply` installs the locked dependencies in `.venv`, checks the installed Things dictionary and runs a synthetic MCP check.

```sh
git clone https://github.com/gongahkia/things3-everywhere
cd things3-everywhere
python3 scripts/setup.py
python3 scripts/setup.py --apply
export THINGS_ALLOW_WRITES=false
.venv/bin/things3-everywhere health --compact
```

2. Read a summary of Today and preview an Inbox task. macOS may ask for Automation permission on this first live read.

```sh
.venv/bin/things3-everywhere call things_today --summary </dev/null
printf '%s\n' '{"fields":{"title":"Review the database migration"},"execution":"preview"}' |
  .venv/bin/things3-everywhere call things_create_task --summary
```

`--summary` prints counts and outcomes. It doesn’t limit what the CLI reads. For example, `things_get_task` reads notes by default unless you set `include_notes` to `false`.

3. Set up Touch ID approval, once. This builds a small helper with the Xcode command line tools. Without it, changes need a client that can show an approval form. Step 1 locked this Terminal window to read-only; `unset` lifts that.

```sh
unset THINGS_ALLOW_WRITES
.venv/bin/things3-everywhere approval setup
```

### Connect an assistant

Pick the first row your assistant supports. Your client may send the tasks it reads to its model provider.

| Your assistant | How it connects |
| --- | --- |
| Loads local MCP servers, such as Claude Code, Claude Desktop and Codex | [MCP](#mcp) |
| Runs commands on your Mac | [Command line](./docs/command-line-assistants.md) |
| Only reads and writes files, such as the Muse Mac app | [Shared folder](./docs/shared-folder-assistants.md) |

#### MCP

Run one of these from the repository root. For an existing connection, follow the [update guide](./docs/operations.md#registration-and-updates).

```sh
claude mcp add things3-everywhere -- "$PWD/scripts/run_mcp.sh"
```

```sh
codex mcp add things3-everywhere -- "$PWD/scripts/run_mcp.sh"
```

For Claude Desktop, open **Settings → Developer → Edit Config**, add this with your own path, then restart the app:

```json
{
  "mcpServers": {
    "things3-everywhere": {
      "command": "/path/to/things3-everywhere/scripts/run_mcp.sh"
    }
  }
}
```

To keep a connection read-only, set `THINGS_ALLOW_WRITES=false` in its server environment. Leave it out to allow changes, each with your approval.

Your client sees six tools. Three do the work, and they combine freely:

| Tool | What it does |
| --- | --- |
| `things_find` | Search tasks, projects, headings, areas and tags with any mix of filters, or count them by group. |
| `things_get` | Read items in full: notes, checklists and what is inside a project or area. |
| `things_change` | Make up to 25 kinds of change at once, on up to 100 items, under one approval. Later steps can use what earlier ones create. |

The others show an item in Things, manage permissions and report status. To list the older single-purpose tools instead, set `THINGS_TOOLSET=detailed` in the server environment. See [the tool design](./docs/general-tools.md).

Then try:

```txt
What's on my Today list? Put the earliest deadlines first and skip notes.

Which projects have the most open tasks, and which have none left?

Plan a weekend in Lisbon as a project with sections, and move my passport
task into it.

Search for "database migration". If there's no match, preview a new Inbox
task called "Review the database migration". Stop at the preview.
```

<details>
<summary>Project queries, pagination and offline checks</summary>

Get [open task counts by project](./docs/project-summaries.md) without reading task titles or notes. The result includes project names and IDs. `--all-pages` follows the result pages in one process within the [workspace limits](./docs/operations.md#workspace-reads-in-local-codex).

```sh
printf '%s\n' '{"kind":"project","include_open_counts":true}' |
  .venv/bin/things3-everywhere call things_list_collections --all-pages
```

Replace `PROJECT_ID` with an ID from that result to count open tasks whose titles contain `migration`. The first page’s `matched_count` covers the whole query.

```sh
printf '%s\n' '{"scope":{"kind":"project","id":"PROJECT_ID"},"filters":{"status":"open","title_contains":"migration"}}' |
  .venv/bin/things3-everywhere call things_query_tasks --summary
```

Keep manual paging and handoffs on one MCP connection. Cursors expire after five minutes and handoffs after fifteen. Restarting the server clears both.

For [offline verification](./docs/operations.md#verification), run the following from the checkout. Some checks require the installed Things scripting dictionary.

```sh
uv sync --frozen
export THINGS_ALLOW_WRITES=false
.venv/bin/python scripts/test_offline.py -q
.venv/bin/python scripts/test_offline.py --checkers
```

</details>

## Architecture

```mermaid
flowchart TD
    subgraph Mac["Your Mac"]
        Terminal[Terminal] --> CLI[Things3 Everywhere CLI]
        Agent[Claude, Codex or another MCP client] <-->|MCP over stdio| Server[MCP server]
        Files[File-only assistant] <-->|Shared folder| CLI
        CLI --> Service[Shared Things service]
        Server --> Service
        Service -->|Read and verify| Script[AppleScript]
        Service -->|Preview| Draft[Proposed task]
        Service -.->|Touch ID or client approval| Create[Approved change]
        Create -->|Edits, deletes and Inbox tasks| Script
        Create -->|New items in projects or Areas| URL[Things URL scheme]
        Script <--> Things[Things 3]
        URL --> Things
    end
```

MCP clients see [six general tools](./docs/general-tools.md) by default. Underneath, schema `tranche39.2` has [35 tools and 75 operation descriptors](./docs/mac-setup.md#tool-contract). This checkout still needs [Mac and client verification](./docs/release-readiness.md).

Writes default to a preview. To run them, approve each change, or a short session, with [Touch ID](./docs/permissions.md#touch-id-approval) or your client’s [approval form](./docs/permissions.md). If the outcome is uncertain, [check the exact task ID in Things](./docs/mac-setup.md#write-safety) before retrying.

You can create, edit, schedule, copy, complete, delete and put back tasks and projects. Some edits, such as ticking a checklist item, need [your Things token](./docs/general-tools.md#edits-that-need-the-things-token). Edits check the local Things database first, refuse repeating tasks, and run only on a [reviewed Things build](./docs/build-review.md). Deleting moves items to Things’ Trash.
