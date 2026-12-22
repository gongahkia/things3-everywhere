# Assistants that can only use files

Some assistants can read and write files on your Mac but cannot run commands or
load a local MCP server. The Muse Mac app is one: version 18.2 reports that it
has no way to run a program. They can still use Things through one shared folder.

If your assistant can load an MCP server or run commands, use
[one of the other routes](../README.md#connect-an-assistant). They are faster and
need nothing left running.

## How it works

1. You run `watch` on a folder made only for the assistant.
2. The assistant writes a request file there.
3. The bridge answers reads straight away. For changes, it shows the Touch ID
   window listing every change.
4. The answer appears in the same folder for the assistant to read.

## Set it up

You need the bridge [installed](../README.md#usage) and Touch ID approval set up
once:

```sh
.venv/bin/things3-everywhere approval setup
```

Make a new, empty folder, then start watching it from the checkout:

```sh
mkdir -p "$HOME/ThingsAssistant"
.venv/bin/things3-everywhere watch "$HOME/ThingsAssistant"
```

Leave that Terminal window open. Press Control-C, or
close the window, to stop.

Give the assistant access to **that folder only**. In Muse, use **Settings →
File system access → Allowed folders → Add folder**. If it asks for a larger
folder, such as your whole Desktop, decline and give it the exact path again.

Then tell the assistant, with your folder's full path:

```txt
Read START-HERE.md in /Users/YOU/ThingsAssistant and follow it whenever I ask
about Things. Use only that folder. Start by telling me how many tasks are in
my Inbox.
```

`watch` writes `START-HERE.md` (instructions) and `tools.json` (the
[general tools](general-tools.md) and their arguments) into the folder each time it starts.

Muse may also ask you to allow each file it writes. That is Muse's own check;
the Touch ID window is the one that approves a change in Things.

## What the assistant can do

| Request | Approval |
| --- | --- |
| Read tasks, projects, areas, tags, headings and checklists | None while `watch` runs |
| Preview a batch of changes | None; nothing is written |
| Make up to 25 changes | One Touch ID for the whole batch |
| Start a timed session | One Touch ID, then changes it covers run without asking |

The changes available, and their limits, are the same as for
[command-line assistants](command-line-assistants.md#deleting). A session you
started for command-line assistants also covers this folder, and the other way
round. End it with `things3-everywhere session end`.

## Privacy and safety

- **While `watch` runs, anything that can write to the folder can read your
  tasks.** Stop it when you are not using it.
- An assistant that runs in the cloud sends what it reads there. Muse's agent
  runs in Meta's cloud.
- Answers contain your tasks. They are readable only by your user account, and
  are deleted after 30 minutes and when `watch` stops normally.
- Avoid folders that sync, such as iCloud Drive or Dropbox: answers would be
  uploaded.
- `watch` refuses a folder that contains the bridge or its approval data, such
  as your home folder, one that other users can write to, and a link.
- It ignores links, pipes and anything not named `request-NAME.json`. Each
  request is removed before it runs, so it cannot run twice, and one more than 15
  minutes old is refused.
- `THINGS_PERMISSION_PROFILE=read-only` or `THINGS_ALLOW_WRITES=false` in the
  Terminal running `watch` blocks all changes.
- Touch ID covers changes made through the bridge. An assistant you also allow to
  control your screen could click in Things directly, so keep that off if you
  want every change approved.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| The request file stays in the folder | `watch` is not running, or the name is not `request-NAME.json`. |
| `APPROVAL_NOT_SET_UP` | Run `things3-everywhere approval setup`. |
| `READ_ONLY` | Unset `THINGS_ALLOW_WRITES` and `THINGS_PERMISSION_PROFILE`, then start `watch` again. |
| `APPROVAL_DENIED` or `APPROVAL_CANCELED` | Nothing was written. |
| `REQUEST_EXPIRED` | Ask the assistant to send it again. |
| `ALREADY_WATCHING` | Another `watch` is using this folder. |
| An answer stuck at `working`, or `WRITE_UNCERTAIN` | Check Things before asking for the change again. |

[Command-line assistants](command-line-assistants.md) · [Permissions](permissions.md)
