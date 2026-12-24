# The general tools

`things_find`, `things_get` and `things_change` are meant to be enough for any
request Things can carry out, including ones nobody planned for. They are the
default over [MCP](mcp-assistants.md), and also work on the
[command line](command-line-assistants.md) and through a
[shared folder](shared-folder-assistants.md).

## Why so few

The bridge grew one tool per feature, to 35. That cost a client about 13,000
tokens before it did anything, and still left gaps: no search across everything,
and no mixed batch over MCP. The general set costs about 3,000 tokens. It follows
published advice:

- [Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents): a few
  distinct tools, short answers with detail on request, errors that say what to fix.
- [OpenAI](https://developers.openai.com/apps-sdk/plan/tools): keep reading apart from
  changing, and describe intent rather than implementation.
- [MCP](https://modelcontextprotocol.io/specification/latest/server/tools): check every
  input, describe results, and let a person refuse.

## How `things_change` stays safe

Each step is turned into calls to the older single-purpose tools, so every check
they make still runs. In order:

1. The whole list is checked before anyone is asked. Steps are tried against a
   private copy of the library, so a later step's description counts what earlier
   ones did. Nothing is written if any step is refused.
2. The approval lists every item and what will happen to it. A session grant is
   used only if it covers every step.
3. Each write is checked against live Things, sent once and read back.
4. The run stops at the first change that is not confirmed, and reports which
   writes were done. It never retries, and does not undo earlier steps.

`"$name"` is replaced only with the ID Things returned for a verified step, and
only where an ID belongs. In a title or note it is plain text. `append_notes`,
`add_tags`, `remove_tags`, `add_checklist` and `edit_checklist` are worked out again just before writing, so an edit
made while the approval was open is kept.

A step marked `when_it_runs` depends on an earlier one, so Things can confirm it
only at that point.

## Edits that need the Things token

An existing item takes the same fields as a new one. Things' scripting cannot do all of
that, so these go through its links instead:

- This Evening, reminder times, and any new start for an item that has a reminder
- changing a checklist, whole or in part
- moving a task to a heading, out of one, with a reminder, or from a project to an area
- `copy`, which duplicates a task or a whole project and then changes the copy

Things asks for a token before a link may change an existing item. Copy it from
Things > Settings > General > Enable Things URLs > Manage, then run this in your own
terminal and paste it at the hidden prompt:

```bash
things3-everywhere token set
```

`token status` says whether one is saved and `token remove` deletes it. Everything else
works without it.

The token is kept in your login Keychain. The bridge reads it just before sending a link
and never puts it in a result, an error or a command's arguments. A program that can run
commands as you could still read it there. The bridge's own approval still applies to
every change.

After each link the item is read back. The asked part must be right and the rest
unchanged, or the change is reported as unconfirmed. A copy must match its original.
Things' own confirmation comes back through the default browser and can get lost. The
bridge then waits up to a minute and goes by what it reads: an exact match is done,
anything else is uncertain. It never sends the link again.

Things keeps a reminder when an item moves to a later date, and drops it when the item
moves to Today, This Evening, Anytime or Someday. The description says which.

## What the descriptions say

The text a person approves gives the old value next to the new one, with weekdays:
`move deadline from Sun 31 Jan 2027 to Wed 20 Jan 2027`. It names the project a
heading is in, lists checklist items, and groups a new project by heading. It also
points out an open task or project with the same name, and a start date after the
deadline. What is already as asked is shown as `[already …]`, is not written again
and does not need approval.

## Repeating tasks

`things_find` shows how often an item repeats and its next date, and date searches
include it. The interval is shown only for rules the bridge can read with certainty;
otherwise `repeats` is just `true`.

Things keeps a repeating task as a schedule plus a copy for each time it is due.
`repeat_role` says which one a row is. A copy can be completed, canceled, reopened,
edited, moved or deleted like any other task. After each change the bridge checks that
the schedule is still there with the same rule. Completing a copy of an
after-completion task makes Things set the next date, and reopening it takes that back.

The schedule itself is never changed, and neither are repeating projects, tasks inside
them, or what is left of a schedule that was stopped. Projects that contain repeating
tasks still cannot be completed, copied or deleted through the bridge.

Things offers no way to create one from outside: not in its
[link format](https://culturedcode.com/things/support/articles/2803573/), its
scripting or its [Shortcuts actions](https://culturedcode.com/things/support/articles/9596775/).
Two ways round it:

- `dates` on a new task makes one separate task for each date, up to 60, under one
  approval. It suits a fixed run, such as eight weeks of practice.
- Create one task, then choose Items > Repeat in Things.

## Putting items in order

`{"action": "reorder", "in": "today", "ids": ["<first>", "<second>"]}` puts those items
first, in that order. The rest keep theirs. `in` is `today`, or a project or heading ID.

Things has no working command for this. Its hidden `reorder to dos in` command reports
success and changes nothing on the build this was tried on. So the bridge uses two ordinary
moves for each item that has to change place, one at a time, and reads each back:

- **Today:** to This Evening and back, which puts it on top. Reminders are kept. An
  overdue item's start date becomes today, and the approval says so.
- **Project or heading:** to Someday and back, which puts it last. To put one task first,
  every task before it has to move behind it. Tasks scheduled for later or in Someday are
  not part of the order. A task that starts today is never moved this way, because that
  would also change Today.

If something interrupts it halfway, the result names the item that may still be in This
Evening or Someday. It needs the Things link token.

## Limits

One call takes 25 steps, 100 items and 200 separate writes. `things_find` returns
up to 200 rows at a time; pages are separate reads, so a change in between can shift
them. Each item is checked in Things on its own, about
a second or two each, so a hundred items take a few minutes. Both need a [reviewed Things build](build-review.md).

These are not possible: adding or changing headings in an existing project, putting
the Inbox, an area or This Evening in order, changing a repeating schedule, deleting areas or tags, and taking a tag out of its
parent.

## The older tools

Set `THINGS_TOOLSET=detailed` in the server environment to list the 35
[single-purpose tools](mac-setup.md#tool-contract) instead of the general ones.
They remain available by name on the command line.
