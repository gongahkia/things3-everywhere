# The general tools

`things_find`, `things_get` and `things_change` are meant to be enough for any
request Things can carry out, including ones nobody planned for. They are the
default over [MCP](../README.md#mcp), and also work on the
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
`add_tags` and `remove_tags` are worked out again just before writing, so an edit
made while the approval was open is kept.

A step marked `when_it_runs` depends on an earlier one, so Things can confirm it
only at that point.

## Limits

One call takes 25 steps, 100 items and 200 separate writes. `things_find` returns
up to 200 rows at a time; pages are separate reads, so a change in between can shift
them. Both need a [reviewed Things build](build-review.md).

These are not possible: editing the checklist of an existing task, adding or
changing headings in an existing project, moving a task under a heading, moving an
existing item to This Evening, reordering, reminder times, changing repeating
items, deleting areas or tags, and taking a tag out of its parent. Some of them
need the Things link token, which the bridge does not use.

## The older tools

Set `THINGS_TOOLSET=detailed` in the server environment to list the 35
[single-purpose tools](mac-setup.md#tool-contract) instead of the general ones.
They remain available by name on the command line.
