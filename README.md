[![Things3 Everywhere v0.1.0 in development](https://img.shields.io/badge/Things3_Everywhere_v0.1.0-in_development-blue)](./docs/release-readiness.md)
[![Offline checks on Linux and macOS](https://img.shields.io/badge/offline_checks-Linux_%7C_macOS-555?logo=githubactions&logoColor=white)](https://github.com/gongahkia/things3-everywhere/actions/workflows/offline.yml)

# `Things3 Everywhere`

<p align="center">
<img src="./asset/logo/icon_with_words.png" width="50%" alt="Things3 Everywhere in pixel art, with a paper plane orbiting the blue Things tray">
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
> Open Things 3 on your Mac and install Python 3.11+ and a recent version of [uv](https://docs.astral.sh/uv/getting-started/installation/). **Writes are off by default.**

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

3. For a new Codex connection, register the launcher from the repository root. For an existing connection, follow the [update guide](./docs/operations.md#registration-and-updates).

```sh
codex mcp add things3-everywhere --env THINGS_ALLOW_WRITES=false -- "$PWD/scripts/run_mcp.sh"
codex mcp get things3-everywhere
```

4. Reconnect Codex and ask it to call `things_server_info` with `{"compact":true}`. Check that `writes_enabled` and `approved_creation.enabled` are both `false` before trying these prompts. Your client may send returned task details to its model provider.

```txt
What's on my Today list? Put the earliest deadlines first and skip notes.

Which projects have the most open tasks? Show just the project names and counts.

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
        Agent[Codex or another MCP client] <-->|MCP over stdio| Server[MCP server]
        CLI --> Service[Shared Things service]
        Server --> Service
        Service -->|Read and verify| Script[AppleScript]
        Service -->|Preview| Draft[Proposed task]
        Service -.->|Separate approval and write opt-in| Create[Create task]
        Create -->|Inbox| Script
        Create -->|Project or direct Area| URL[Things URL scheme]
        Script <--> Things[Things 3]
        URL --> Things
    end
```

Schema `tranche39.1` exposes [23 tools and 63 operation descriptors](./docs/mac-setup.md#tool-contract). This checkout still needs [Mac and client verification](./docs/release-readiness.md).

Task creation defaults to a preview. Execution requires separate approval and a write-enabled process. If the outcome is uncertain, [check the exact task ID in Things](./docs/mac-setup.md#write-safety) before retrying. The [per-request approval form](./docs/approved-creation.md) is disabled in production.

Scheduling is preview-only. Automatic edits and completion are blocked because the bridge can’t reliably detect repeating tasks. Remote synchronization is on hold. The [iPhone and Telegram workflows](./docs/mac-setup.md) are optional and independent.

## Contributors

<table>
    <tbody>
        <tr>
            <td align="center">
                <a href="https://github.com/gongahkia">
                    <img src="https://avatars.githubusercontent.com/u/117062305?v=4" width="100" alt="gongahkia"/>
                    <br/>
                    <sub><b>gongahkia</b></sub>
                </a>
            </td>
        </tr>
    </tbody>
</table>

This independent project uses the [MIT license](./LICENSE) for its code. The logo reimagines [Cultured Code’s Things 3 icon](https://culturedcode.com/things/).
