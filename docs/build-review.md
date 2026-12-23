# Reviewing a new Things build

Changing existing items (edits, completing, deleting, Put Back, project edits)
relies on Things' local database and scripting dictionary looking exactly as
they did when a build was reviewed. After a Things update those writes switch
off, with `NATIVE_EVIDENCE_UNAVAILABLE`, until the new build passes a review.
Reading and creating keep working.

Reviewed builds are listed in
[`reviewed_builds.json`](../src/things3_everywhere/reviewed_builds.json), each
with a fingerprint: the column names and types of the database tables the
bridge reads, and the scripting-dictionary classes and commands it uses. No
task content is stored.

## Steps

1. Check without writing anything:

   ```sh
   .venv/bin/things3-everywhere review-build
   ```

   `result` is one of:

   | Result | Meaning |
   | --- | --- |
   | `identical` | Same database schema and dictionary as the newest reviewed build. |
   | `additions_only` | Things added columns, properties or commands; nothing the bridge uses changed. Listed under `differences.*.added`. |
   | `breaking_changes` | Something the bridge uses was removed or changed. Writes stay off; the bridge needs a code update first. |

2. If the result is `identical` or `additions_only`, test every write on
   throwaway items and record the build:

   ```sh
   .venv/bin/things3-everywhere review-build --live --accept
   ```

   One Touch ID approves a 10-minute session limited to the review. It creates
   a project called "Things3 Everywhere build review (safe to delete)" with one
   task, then renames, sets a deadline, deletes and puts back, schedules,
   completes and reopens the task; renames, completes (closing its task),
   reopens, deletes and puts back the project; and finally moves the project to
   the Trash. Each step is checked the bridge's usual way. The candidate build
   is trusted only inside this one process while the review runs.

   If a [Things token](general-tools.md#edits-that-need-the-things-token) is
   saved, the same session then tests the edits that need it, on a second
   project called "Things3 Everywhere build review, token edits (safe to
   delete)": moving a task under a heading, setting and keeping a reminder,
   This Evening, changing a checklist, and copying a task and a project. Both
   that project and its copy end in the Trash. Without a token these edits are
   not tested, and `not_tested` in the result says so.

   The build is added to `reviewed_builds.json` only if every step passes.
   If a step fails, the review stops, nothing is recorded, and any
   review projects are left in Things for you to delete.

3. Commit `reviewed_builds.json`.

`--accept` without `--live` is refused. `--live` without `--accept` runs the
checks without recording anything, which is also a useful end-to-end test of
an already reviewed build.

## What this does not cover

The review checks shape and behaviour on ordinary items. It cannot prove that
repeating-task markers still mean the same thing in a new build; the bridge
keeps refusing anything it cannot establish as non-repeating. Read the Things
release notes for changes to repeating tasks, Trash or projects before
accepting.
