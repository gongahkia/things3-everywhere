[![Things3 Everywhere v1.0.0, release](https://img.shields.io/badge/Things3_Everywhere_v1.0.0-done-brightgreen)](https://github.com/gongahkia/things3-everywhere/releases/latest)
[![CI/CD status](https://img.shields.io/github/actions/workflow/status/gongahkia/things3-everywhere/offline.yml?branch=main&label=CI%2FCD&logo=githubactions&logoColor=white)](https://github.com/gongahkia/things3-everywhere/actions/workflows/offline.yml)

# `Things3 Everywhere`

<p align="center">
<img src="./asset/logo/icon.png" width="50%" alt="Things3 Everywhere mascot, a 3D Things tray running in orange sneakers and white gloves">
</p>

Local CLI and [Model Context Protocol (MCP) server](https://modelcontextprotocol.io/docs/getting-started/intro) for [Things 3](https://culturedcode.com/things/) on MacOS.

## Stack

* *Runtime*: [Python 3.11+](https://www.python.org/)
* *Automation*: [AppleScript](https://culturedcode.com/things/support/articles/2803572/), [Things URL scheme](https://culturedcode.com/things/support/articles/2803573/)
* *MCP*: [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
* *Package management*: [uv](https://docs.astral.sh/uv/)

## Usage

> [!NOTE]
> `Things3 Everywhere` needs Things 3 *(duh)*, Python 3.11+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).

1. Clone the repository and run setup.

```sh
git clone https://github.com/gongahkia/things3-everywhere
cd things3-everywhere
python3 scripts/setup.py
python3 scripts/setup.py --apply
export THINGS_ALLOW_WRITES=false
.venv/bin/things3-everywhere health --compact
```

2. Read a summary of Today and preview an Inbox task.

```sh
.venv/bin/things3-everywhere call things_today --summary </dev/null
printf '%s\n' '{"fields":{"title":"Review the database migration"},"execution":"preview"}' |
  .venv/bin/things3-everywhere call things_create_task --summary
```

3. Set up Touch ID approval once.

```sh
unset THINGS_ALLOW_WRITES
.venv/bin/things3-everywhere approval setup
```

### Connect an assistant

`Things3 Everywhere` currently supports the below assistants.

| Your assistant | How it connects |
| --- | --- |
| Loads local MCP servers, such as Claude Code, Claude Desktop and Codex | [MCP](./docs/mcp-assistants.md) |
| Runs commands on your Mac | [Command line](./docs/command-line-assistants.md) |
| Only reads and writes files, such as the Muse Mac app | [Shared folder](./docs/shared-folder-assistants.md) |

## Architecture

<picture>
<source media="(prefers-color-scheme: dark)" srcset="./asset/architecture/architecture-dark.svg">
<img src="./asset/architecture/architecture-light.svg" width="100%" alt="How Things3 Everywhere works on your Mac. MCP apps such as Claude and Codex, the terminal, and file-only apps such as Muse connect to it. Reads from Things 3 need no approval. Changes are previewed, approved by you with Touch ID or your app's form, written to Things 3, then read back to confirm.">
</picture>
