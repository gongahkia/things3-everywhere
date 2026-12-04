# Tranche 13 — existing-task execution feasibility

Assessment date: 2026-11-16 (Asia/Singapore). Outcome: **not yet safe** for
automatic existing-task editing or completion. No production behavior or schema
change is justified by the available recurrence evidence.

## Registered-client gate

The actual Things MCP tools in the newly launched Codex session passed these
checks before the assessment continued; no standalone server substituted for them:

- Exactly thirteen registered Things tools; server schema exactly `tranche12.6`.
- Two `things_server_info` calls returned the same instance ID
  `1044554e33b097ccc6342d7bc694be8d` and start time, with writes disabled.
- Both reported no source-disk change since startup. The diagnostic explicitly
  describes startup disk evidence, not proof of loaded-code equivalence.
- Bounded project/tag discovery and a project task query succeeded.
- An explicit project creation **preview** accepted title, Unicode notes, one
  discovered existing tag and a date-only deadline together. It reported the URL
  backend, the normalized fields, `READ_ONLY`, and `mutated: false`.
- Queries immediately before and after the preview returned the same fifteen
  project task records, including notes, with no truncation. Personal content and
  identifiers are intentionally omitted here. This is a bounded non-atomic
  comparison, not a global transactional audit.

Source inspection confirms that the service preview returns after read-only
destination/tag validation; it does not call creation execution. Existing
integrated synthetic tests cover no callback binding or URL dispatch in previews,
including with process-local write policy enabled.

## Recurrence evidence

The installed app is `/Applications/Things3.app`, bundle identifier
`com.culturedcode.ThingsMac`, version **3.24.1**, build **32401504**. Direct XML
inspection of `Contents/Resources/Things.sdef` found no recurrence, repetition,
repeat, template, generated-copy or origin terms. Its SHA-256 is
`1b6752334207f68cdcb7e71dfc34a21407095bd239afe5df6b3cdd8e2c70cde0`.
The `to do` class exposes writable content/status/date properties, but no public
recurrence discriminator or template relationship. `project` inherits `to do`;
therefore resolving a `to do id` alone is insufficient project exclusion.
Private experimental JSON properties exist but were not queried or adopted.
`things3-everywhere doctor` also reports recurrence detection unsupported and
existing-task execution blocked.

The official [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents content and status/date operations, but no recurrence discriminator or
generated-copy relationship. It directs developers to the installed dictionary
for the full command suite. Writable properties alone do not establish that a
particular target is safe to change.

The official [URL scheme](https://culturedcode.com/things/support/articles/2803573/)
documents exact-ID `update`, replacement title/notes/tags, deadline, and completion.
Updating existing data requires an authorization token; none was retrieved.
Notes are limited to 10,000 unencoded characters. Deadline and completion are
explicitly unavailable on repeating to-dos, while title/notes/tags lack that
restriction. The interface supplies no documented recurrence read or conditional
nonrepeating precondition. A success callback identifies the updated item; it is
not evidence of recurrence classification or the absence of wider effects.
`show?id=repeating` navigates the UI rather than returning a recurrence dataset.
Neither a mutation error nor duplicate operation is an acceptable read-only probe.

The official [repeating-item guide](https://culturedcode.com/things/support/articles/2803564/)
distinguishes templates from generated copies and says template content changes
affect future copies. Templates and copies appear together in Repeating; copies
also occur in ordinary lists. Children of repeating projects need consideration
as well. These UI distinctions supply no documented AppleScript field linking
an exact task ID to its origin. No live item was classified as nonrepeating here.

## Execution boundaries

`parse_task` deliberately assigns `unknown`, never `none`, to production reads.
The service blocks execution unless recurrence is `none`; the production adapter
independently rejects all existing mutations with `RECURRENCE_UNSAFE`, even under
write opt-in. The transport has no update/completion operation. These protections
remain intact. Synthetic adapters with known recurrence do not establish live
Things support. Titles, list membership, missing recurrence fields, creation by
this bridge, or human assertions do not establish current nonrecurrence.

Exact case-sensitive ID comparisons, explicit project exclusion, class and
collection membership checks in the existing inspection/manual-handoff path
remain unchanged. Any future execution must retain those checks, reject ambiguous
membership, revalidate immediately before dispatch, verify the same ID afterward,
and never retry an uncertain write automatically. Sequential read/write events
would still require a documented solution to recurrence changes between them.

Safe current scope is bounded reads, previews, offline synthetic tests, and the
existing separately authorized manual workflow. Existing handoff behavior and
sessions were not altered or consumed. There were no live task mutations, URL
dispatches, UI reveals, token retrievals, configuration changes, persistent write
enablement, commits, pushes, resets or repository cleaning during this tranche.

## Verification

- `uv run --frozen python -m unittest discover -s tests -v`: PASS, 268 tests,
  no failures or skips reported (18.672 seconds).
- `uv run --frozen python -m compileall -q src/things3_everywhere tests scripts`: PASS.
- `uv run --frozen python scripts/check_mcp.py --fake`: PASS, thirteen tools,
  stable instance and `tranche12.6`.
- `uv run --frozen python scripts/check_workspace.py --fake`: PASS.
- `uv run --frozen python scripts/check_docs.py`: PASS, 23 Markdown files.
- `git diff --check`: PASS across the current working tree.

Existing coverage already exercises unknown/repeating rejection, unconditional
production-adapter blocking, exact-ID mismatch rejection, project exclusion and
preview non-dispatch. No new implementation or redundant tests were added.
Live existing-task execution, token authorization, and template/copy mutation
acceptance were deliberately not run. Actual recurrence classification remains
unavailable through the inspected documented interfaces.

## Recommended next tranche

Keep automatic existing-task writes blocked. Obtain a vendor-documented read-only
contract that distinguishes ordinary tasks, repeating templates, generated copies
and repeating-project children by exact ID, with explicit mutation semantics and
a safe dispatch precondition. Assess that contract offline before proposing any
separately authorized live acceptance. Do not add token handling or a write bypass
as a substitute. Without that evidence, continue using the unchanged manual handoff.
