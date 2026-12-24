# Assistants that load MCP servers

Some assistants can load a local MCP server on this Mac, such as Claude Code,
Claude Desktop and Codex. If yours can't, use the
[command line](command-line-assistants.md) or a
[shared folder](shared-folder-assistants.md) instead.

You need the bridge [installed](../README.md#usage) first.

## One-time setup

Run one of these from the repository root. For an existing connection, follow the [update guide](operations.md#registration-and-updates).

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

## Tools

Your client sees six tools. Three do the work, and they combine freely:

| Tool | What it does |
| --- | --- |
| `things_find` | Search tasks, projects, headings, areas and tags with any mix of filters, or count them by group. |
| `things_get` | Read items in full: notes, checklists and what is inside a project or area. |
| `things_change` | Make up to 25 kinds of change at once, on up to 100 items, under one approval. Later steps can use what earlier ones create. |

The others show an item in Things, manage permissions and report status. To list the older single-purpose tools instead, set `THINGS_TOOLSET=detailed` in the server environment. See [the tool design](general-tools.md).

MCP clients see [six general tools](general-tools.md) by default. Underneath, schema `tranche39.2` has [35 tools and 75 operation descriptors](mac-setup.md#tool-contract). This checkout still needs [Mac and client verification](release-readiness.md).

## Things to ask

Once connected, try:

```txt
What's on my Today list? Put the earliest deadlines first and skip notes.

Which projects have the most open tasks, and which have none left?

Plan a weekend in Lisbon as a project with sections, and move my passport
task into it.

Search for "database migration". If there's no match, preview a new Inbox
task called "Review the database migration". Stop at the preview.
```

## Making changes

Writes default to a preview. To run them, approve each change, or a short session, with [Touch ID](permissions.md#touch-id-approval) or your client’s [approval form](permissions.md). If the outcome is uncertain, [check the exact task ID in Things](mac-setup.md#write-safety) before retrying.

You can create, edit, schedule, copy, complete, delete and put back tasks and projects. Some edits, such as ticking a checklist item, need [your Things token](general-tools.md#edits-that-need-the-things-token). Edits check the local Things database first, never change a [repeating schedule](general-tools.md), and run only on a [reviewed Things build](build-review.md). Deleting moves items to Things’ Trash.

## Project queries and pagination

Get [open task counts by project](project-summaries.md) without reading task titles or notes. The result includes project names and IDs. `--all-pages` follows the result pages in one process within the [workspace limits](operations.md#workspace-reads-in-local-codex).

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

## Offline checks

For [offline verification](operations.md#verification), run the following from the checkout. Some checks require the installed Things scripting dictionary.

```sh
uv sync --frozen
export THINGS_ALLOW_WRITES=false
.venv/bin/python scripts/test_offline.py -q
.venv/bin/python scripts/test_offline.py --checkers
```
