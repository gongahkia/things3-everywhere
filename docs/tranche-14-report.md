# Tranche 14 — manual workflow and API clarification

Date: 2026-11-16. Manual workflow improvements are implemented; automatic
existing-task execution remains **not yet safe** and blocked by `RECURRENCE_UNSAFE`.

## Baseline

The checkout was clean at `44d7749` before editing. The Tranche 13 assessment,
manual handoff implementation, synthetic tests, AppleScript/URL transports and
identity/recurrence guards were reviewed. The baseline full suite passed all
268 tests. No earlier work or receipts were rewritten.

`codex mcp get things3-everywhere` reports the enabled stdio registration using
this checkout's `.venv/bin/things3-everywhere-mcp`, without arguments or explicit
working directory. Actual registered server info reports `tranche12.6`, writes
disabled and no active handoff sessions at baseline. Thirteen Things tools are
available. A bounded registered built-in collection read passed (one returned
entry, six candidates). `doctor` passed app/dictionary compatibility checks and
reported recurrence detection unsupported; its Automation permission check was
not performed. No live handoff was prepared, revealed or verified in this tranche.

## Changes

- `src/things3_everywhere/handoff.py`: preparation now returns exact ID, title
  context, current/proposed values for only the selected field, fields to preserve,
  manual steps and comparison limitations. One preparation read supplies the
  preview; no extra read endpoint or client call is needed.
- Reveal conflicts now name changed fields without returning conflicting values.
  Verification supplies plain-language messages and distinct reasons for missing
  proposed values, unexpected changes and already-matching baselines. Existing
  outcomes and all session retirement, expiry, locking and one-use rules remain.
- `src/things3_everywhere/cli.py`: summaries redact the new title/current values.
- `src/things3_everywhere/tools.py`: preparation description reflects the richer
  preview. The thirteen endpoints and input schemas remain unchanged; capability
  schema stays `tranche12.6`. Response fields are additive, with more specific
  reasons for existing mismatch outcomes.
- `tests/test_handoff.py`: five new regressions for preview values/read count,
  snapshot isolation, pre-reveal conflicts, verification explanations and rejection
  of proposed tag operations. The existing redaction test now checks the intended
  current-notes preview and continued CLI summary redaction.
- `docs/manual-handoff.md`: usage, comparison limits and tag deferral documented;
  obsolete schema text corrected. This report and the
  [support inquiry draft](cultured-code-inquiry.md) record the tranche evidence.

Completion still verifies the same ID through active/Logbook reads. Supported
`to do` and `selected to do` classes still require guarded membership; projects
wrapped as selected to-dos are rejected. Unrelated field values remain private
in comparison results. Only observed fields are compared: placement, checklists,
recurrence, inheritance and edits reverted between snapshots remain outside the
verification contract. A verified result does not attribute the change or prove
automatic execution safe.

## Manual tags

Replace-observed-set, add-existing-tag and remove-existing-tag proposals are all
deferred and rejected before reading a task or issuing a session. The
[tag guide](https://culturedcode.com/things/support/articles/2803581/) explains
project/area inheritance and the difference between visible direct tags and
filter/search results. The [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents tag collections and parent-tag hierarchies but provides no explicit
assignment provenance contract for the adapter's observed set. No direct-only
assumption or parent-subtraction heuristic was introduced. Existing observed-tag
comparisons remain useful for detecting projection changes during other edits,
without proving unchanged assignments or inheritance.

## Official API review and inquiry

The current official [URL documentation](https://culturedcode.com/things/support/articles/2803573/)
still documents stable-ID updates requiring authorization and restrictions on
repeating-task deadline/completion changes, but no recurrence-query or conditional
update precondition was found. The [repeating-item guide](https://culturedcode.com/things/support/articles/2803564/)
distinguishes templates and copies without a public AppleScript discriminator.
No production mutation path, recurrence bypass, database/private API inspection,
token handling or retry mechanism was added. The transports and creation behavior
are unchanged.

The concise inquiry asks about read-only classification, series membership,
generated-instance field guarantees, conditional updates and recommended safe
stable-ID integration. It contains no user data, task IDs, tokens or private
receipts. It is prepared for review and **has not been sent**.

## Verification and next step

- Full suite: `uv run --frozen python -m unittest discover -s tests -q` — PASS,
  **273 tests**, no failures or skips (18.348 seconds).
- Targeted handoff suite: 31 tests — PASS.
- `uv run --frozen python scripts/check_mcp.py --fake` — PASS, thirteen tools,
  stable synthetic server identity, `tranche12.6`, writes disabled.
- `uv run --frozen python scripts/check_workspace.py --fake` — PASS.
- `uv run --frozen python -m compileall -q src/things3_everywhere tests scripts` — PASS.
- `uv run --frozen python scripts/check_docs.py` — PASS, 25 Markdown files.
- `sh -n scripts/run_mcp.sh` and `git diff --check` — PASS.

Existing full-suite regressions cover exact-ID targeting, supported classes and
project-wrapper rejection, expiration/reuse/concurrent consumption, completion in
Logbook, unknown/repeating rejection, read-only defaults, no mutation dispatch and
creation routing/content/placement. Live mutation, token authorization and sending
the inquiry were deliberately not tested or performed.

Reconnect Codex to load these implementation and description changes; the running
registered process retains the earlier implementation. No persistent configuration
change or write opt-in is required. Finish any active handoffs before reconnecting;
their process-local snapshots cannot migrate. Newly loaded behavior has synthetic
coverage but has not been accepted through a reconnected registered client.

Recommended next step: review the inquiry and, only with separate explicit approval,
send it to Cultured Code. Keep automatic existing-task writes blocked while awaiting
a supported recurrence and concurrency contract. Any live manual acceptance is a
separate user-authorized exercise. No Things data changes, token retrieval, UI
reveals, configuration changes, commits, pushes, resets or cleaning occurred here.
