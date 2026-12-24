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

## Start it automatically

An assistant that cannot run commands cannot start `watch`, but macOS can do it when a
request appears:

```sh
.venv/bin/things3-everywhere autostart on "$HOME/ThingsAssistant"
.venv/bin/things3-everywhere autostart status
.venv/bin/things3-everywhere autostart off
```

- The first request after you log in starts the bridge, which then stays on until you log
  out, so later answers are quick.
- **When it starts, macOS asks whether Python may access data from other apps. Click
  Allow.** macOS forgets the answer when the bridge stops, which is why it stays on. The
  request waits up to two minutes for you.
- **Anything that can write to the folder can then read your tasks whenever you are logged
  in**, not only while you have `watch` open. Changes still need Touch ID.
- There is no Terminal to look at, so the [detailed log](#more-detail-for-finding-faults)
  is kept in `~/Library/Logs/things3-everywhere-watch.log`, without task names. If the
  bridge cannot start at all, the reason is in `things3-everywhere-watch.errors.log` there.
- `autostart on` starts the bridge once to prove that macOS lets it run, and stays off if not.
- It covers one folder, and stays on after a restart until you turn it off. If changes are
  locked with `THINGS_ALLOW_WRITES` or `THINGS_PERMISSION_PROFILE` when you turn it on, they
  stay locked.
- Turn it on again if you move the bridge or the folder. Stop an open `watch` first.
- If turning it on fails and macOS asked to let Python use the folder, allow it and turn it
  on again.

You can still run `watch` yourself in the meantime.

## What the Terminal shows

Each request is logged with its time: every change by name, when the approval window
opened, when you approved it, and what Things confirmed. For example:

```txt
09:42:33  The assistant asked to make 1 change:
          - Delete task "Test" in Inbox (moves to Things' Trash)
09:42:33  Approval window opened on this Mac. Nothing changes until you approve.
09:42:39  You approved with Touch ID or your password, 6 seconds after it opened
09:42:41  Done: 1 of 1 confirmed in Things
```

If a timed session covers a change, the log says that no window was shown. Requests are
cyan, approvals yellow, confirmed changes green and problems red. Colour is left out when
the output is not a terminal or `NO_COLOR` is set.

### Check everything at once

```sh
.venv/bin/things3-everywhere watch --check "$HOME/ThingsAssistant"
```

This tries each part once and says how to fix what is wrong: the folder, whether `watch`
is running, Things and its data, macOS permissions, Touch ID approval and the token. It
changes nothing and can run while `watch` does.

While `watch` runs it also keeps `status.json` in the folder, so the assistant can see
that someone is listening.

### More detail, for finding faults

```sh
.venv/bin/things3-everywhere watch --verbose "$HOME/ThingsAssistant"
.venv/bin/things3-everywhere watch --log "$HOME/things-watch.log" "$HOME/ThingsAssistant"
```

- `--verbose` (or `-v`) adds the setup at the start (bridge, macOS and Things versions,
  whether changes are allowed, whether the token is saved), and for each request how long
  each part took, item IDs, and full error details.
- `--log FILE` adds the same detail to a file, whichever mode the Terminal is in. The file
  leaves out task names, file names and error texts, so it is safer to share. It still
  has item IDs and times. It must be outside the assistant's folder.

Reads are logged by kind and number of results, never with titles, notes or search words.
Without `--log`, nothing is saved. The Things token is never logged.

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
| Anything unclear | Run `watch --check` on the folder first. |
| The request file stays in the folder | `watch` is not running, or the name is not `request-NAME.json`; the Terminal then says `Ignored a file`. |
| `APPROVAL_NOT_SET_UP` | Run `things3-everywhere approval setup`. |
| `READ_ONLY` | Unset `THINGS_ALLOW_WRITES` and `THINGS_PERMISSION_PROFILE`, then start `watch` again. |
| `APPROVAL_DENIED` or `APPROVAL_CANCELED` | Nothing was written. |
| `REQUEST_EXPIRED` | Ask the assistant to send it again. |
| `ALREADY_WATCHING` | Another `watch` is using this folder. |
| An answer stuck at `working`, or `WRITE_UNCERTAIN` | Check Things before asking for the change again. |

[Command-line assistants](command-line-assistants.md) · [Permissions](permissions.md)
