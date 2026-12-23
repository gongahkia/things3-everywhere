# Command-line assistants and Touch ID approval

Some assistants cannot load a local MCP server but can run commands on this Mac
(any agent with a shell). They use the `things3-everywhere` command line
instead. An assistant that can use files but not commands, such as the Muse Mac
app, needs the [shared folder](shared-folder-assistants.md). Reading needs no approval. Every
write needs your Touch ID (or Mac password), either for one batch of changes
or for a time-limited session.

The same setup also gives MCP clients (Claude Desktop, Claude Code, Codex) this
Touch ID window for their writes; see `docs/permissions.md`.

## One-time setup

```sh
.venv/bin/things3-everywhere approval setup
```

This builds a small helper with the Xcode command line tools into
`~/Library/Application Support/Things3Everywhere/bin` and creates a signing key
inside the Mac's Secure Enclave. The key can only sign after Touch ID or your
password, and it never leaves the Secure Enclave. Check with
`things3-everywhere approval status`.

Then give the assistant its instructions:

```sh
.venv/bin/things3-everywhere guide
```

Paste the output into the assistant's instructions. It includes the full path to
the command on your Mac.

## How approval works

| You want | The assistant runs | You see |
| --- | --- | --- |
| A batch of changes | `plan` (writes nothing), then `apply PLAN_ID` | One window listing every change, then one Touch ID |
| A stretch of work | `session start --capabilities … --minutes N` | One window naming the capabilities and duration, then one Touch ID |

- **Plans** are the default. The assistant collects related changes (up to 25)
  into one plan, so you approve them together. The window shows each change in
  plain words. Approval covers that exact list once; it is never stored.
- **Sessions** suit a longer task, such as triaging your Inbox. For the chosen
  capabilities and minutes (1–480), plans apply and single writes run without
  further prompts. End one any time with `things3-everywhere session end`.
- Cancel, Esc, a failed Touch ID or a timeout writes nothing.
- Before writing, apply re-reads Things and re-checks every step, so the window
  always shows what will actually run, even if the stored plan was altered.
- Steps run in order and stop at the first failure. An uncertain write is never
  retried automatically.
- `THINGS_PERMISSION_PROFILE=read-only` or `THINGS_ALLOW_WRITES=false` in the
  assistant's environment locks writes; approval cannot lift that.
- `THINGS_ALLOW_WRITES=true` no longer enables command-line writes without
  approval. Use a plan instead.

## The change format

The assistant describes changes with the [general tools](general-tools.md):
`things_find` and `things_get` to read, and steps like
`{"action": "update", "id": "TASK_ID", "fields": {"status": "completed"}}` to change.
Plans also still accept the older format, `{"tool": ..., "arguments": ...}`, whose
tools the sections below describe. The rules are the same for both.

## Deleting

`things_delete_task` and `things_delete_project` move one exact item to Things'
Trash. Open, completed and canceled items all work, including those in the Logbook. A project goes with everything inside it, and the approval window says
how many tasks and headings that is. Restore anything in Things with Put Back
until you empty the Trash; the bridge never empties it. Repeating
schedules, and projects that contain repeating tasks, are refused; one copy of a
repeating task can be deleted. Deleting needs its own capability
(`delete_tasks`, `delete_projects`), so a session covers it only when you name
it. Areas and tags cannot be deleted through the bridge.

`things_restore_task` and `things_restore_project` do what Put Back does: the
exact item returns to its project, heading or area, with its start date or list
(a project brings its tasks back with it). They need `restore_tasks` /
`restore_projects`. A start date that has passed meanwhile becomes Today, and
This Evening comes back as Today, because Things' scripting cannot set it.
Completed and canceled items are refused, since scripting would reopen them and
lose their date; so are repeating schedules, items with a reminder, and items whose
project, heading or area is gone or closed. Put those back in Things. Reading an item that is in the Trash
fails with `IN_TRASH` and says which restore to use. A task inside a deleted
project stays hidden until its project is put back.

`things_update_project` renames a project, replaces its notes or tags, sets or
clears its deadline, schedules it, or completes, cancels or reopens it, one
field per step (`edit_projects`, `complete_projects`, `cancel_projects`,
`reopen_projects`). As in Things, completing or canceling a project also
closes every open task inside it; the approval window says how many, and
reopening the project later does not reopen them. Projects that repeat or
contain repeating tasks are refused.

Areas: `things_update_area` renames an area or replaces its tags (`edit_areas`);
a name another area already uses is refused. Setting `area_id` with
`things_update_project` moves a project into an area, and `area_id: null`
takes it out (`move_projects`). The same field on `things_update_task` moves a
task that is not in a project into or out of an area (`move_tasks`); a task
moved out of the Inbox into an area lands in Anytime. Areas are never deleted.

Tags: `things_update_tag` renames a tag, which every item keeps, or puts it under
another tag with `parent_id` (`edit_tags`). A name another tag already uses, in
any case, is refused. Things' scripting cannot take a tag out of its parent
again, so the approval window says so. Tags are never deleted.

Moving tasks: `project_id` on `things_update_task` moves a task into any open
ordinary project, whether or not that project is in an area (`move_tasks`). The
task can come from the Inbox, an area, no list at all, or another project, and
keeps its start, dates and checklist; an Inbox task lands in Anytime. Tasks under
a heading or with a reminder have to be moved in Things.

Headings: `things_get_headings` lists a project's headings, in order, with task
counts. `things_create_task_under_heading` creates one task under an exact
heading of an open project (`create_tasks`), through a Things link, and checks
afterwards that the task is linked to that heading. It takes the same fields as
`things_create_task`, including `when` and a checklist. Creating new headings in an
existing project, or moving a task to a heading, would need Things' separate
link token, so these single-purpose tools do not do it.

Start lists: `when` on `things_update_task` and `things_update_project` also
takes `today`, `anytime` or `someday`, which moves the item to that list
(`schedule_tasks` for tasks, `edit_projects` for projects). Things' scripting
cannot put an existing item in This Evening, so `when: "evening"` is refused
there. A new task can start in This Evening: `things_create_task` takes `when`
as `evening`, `today`, `anytime`, `someday` or a date. Things files a past date
under Today without saying so, so a past date is refused before anything is sent.

Checklists on new tasks: `fields.checklist` on `things_create_task` is a list of
1 to 100 item titles, in order. For example:

```json
{"fields":{"title":"Pack","when":"2030-01-04","checklist":["Passport","Charger"]},"execution":"preview"}
```

Tasks with `when` or a checklist are created through Things' json link, in the
Inbox, a project or an Area. Their content, start, checklist and placement are
checked afterwards. `things_create_tasks` (batches) and
`things_create_task_approved` do not take checklists or run a `when`; put several `things_create_task` steps in one plan instead.

Projects with headings: `things_create_project_with_headings` creates one new
project with headings and tasks in order (`create_projects`): tasks before the
first heading sit at the top, and each later task goes under the heading before
it. Tasks may have notes, a deadline, a checklist, tags and a start, including This Evening.
Tags must already exist. An open project with the same exact title is refused. It is
created through one Things json link, which needs no Things token, then the
project, every heading and every task are checked against the local store by
the project's exact ID.

`things_get_checklist` reads a task's checklist items in order. Existing checklists are
read-only through the bridge: Things offers no scripting for them, and its
link scheme can only replace a whole checklist using a separate Things token.

The limits above are those of the single-purpose tools. In a plan, the general step
format also moves existing items to This Evening, sets reminders, edits checklists,
moves tasks under headings and copies items, [with the Things
token](general-tools.md#edits-that-need-the-things-token).

## What this protects against, and what it does not

Approvals are signed by the Secure Enclave key and checked before any write.
An assistant using these commands, including one misled by text inside a task,
cannot write without your Touch ID, and cannot create, extend or widen a
session by editing files.

It is not a sandbox. An assistant that can run arbitrary commands could, if it
deliberately tried, edit this code or script Things directly, bypassing the
bridge entirely. The same is true for MCP clients with shell access. Reduce that
risk in the assistant itself: have it ask before running commands, and grant
shell access only when you need it.

## After a Things update

Changing existing items switches off until the new Things build is reviewed.
See [Reviewing a new Things build](build-review.md).

[Shared-folder assistants](shared-folder-assistants.md) · [Permissions](permissions.md) · [Operations](operations.md)
