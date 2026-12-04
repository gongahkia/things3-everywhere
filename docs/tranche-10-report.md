# Tranche 10 reliability investigation — awaiting manual completion

## Baseline and scope

On 2026-11-15 the checkout was clean at `584d175` (`newdiagnosticsadded`),
with origin `gongahkia/things3-everywhere`. No pre-existing changes needed
preservation. The agent ran no pull, reset, clean, commit, push or configuration write.
Python 3.11.16 and the existing frozen lockfile passed `uv sync --frozen --check`
with 30 packages and no changes required. All 127 baseline tests passed before
editing. No Makefile, formatter or separate lint/type-check command is configured.

The registered command is the existing checkout virtualenv MCP executable,
with no arguments and `THINGS_ALLOW_WRITES=false`; its target exists. Registration
was inspected privately without copying paths or other environment settings.
The Linux/macOS offline Actions workflow is tracked at this HEAD. A read-only
remote workflow query failed; current remote execution status cannot be verified.
The Tranche 09 historical report of no remote execution is not new evidence.

During final review HEAD had advanced to `7b349db`, containing the three code/test
changes described below. The agent did not invoke a commit command; who or what
advanced HEAD was not investigated. That state was preserved. The remaining
working-tree changes are the three edited documentation files and this new report.
Review the code changes against the original `584d175` baseline as well as the
working-tree diff; a working-tree-only diff no longer includes those code changes.

The user identified the current conversation as Codex CLI and requested that
all further live integration use this connection. No further Codex instances
will be launched. Earlier `codex mcp get`/version inspection did not return usable
results, including a bounded version probe; this does not identify a bridge
failure. No extra Codex conversation was intentionally started. Direct Python
stdio processes below are separate from Codex client integration tests.

## Findings and narrowly scoped change

Preparation reproduced `APP_NOT_FOUND` becoming generic `READ_FAILED` in the
handoff error boundary. The boundary now preserves the known app, platform,
configuration, dictionary and scripting-executable error codes. It still discards
exception text and unknown adapter codes. Regression coverage exercises prepare,
reveal and verification, checks privacy and verifies consumption after failure.
No snapshot, handle, TTL, capacity, lookup or mutation policy changed.

The existing suite already exercises formal synthetic completion against a logged
task, exact identity, projects, active/logged overlap, duplicates, conflicting
records, missing completed tasks, additional field changes, expiry, consumption,
cross-instance handles, replacement and read-only rejection. Those tests were
retained instead of duplicated. A new isolated production-process test copies
source into a temporary directory, changes only that copy, and verifies loaded
schema retention, disk drift and adoption after replacement. No production source
is edited by that test. The initial manual-handoff instruction incorrectly said
ten tools; it now says eleven. Historical tranche outcomes remain unchanged.

## Evidence matrix

| Category | Observation and limit |
| --- | --- |
| Offline tested | 129 full-suite tests pass. Focused handoff, logged lookup, protocol and diagnostics: 55 tests pass. Synthetic MCP passes with eleven tools and zero Telegram requests. |
| Live read-only verified: registered CLI connection | Eleven tools available. Repeated info calls, including across the preceding and current turns, retained the same instance. Schema `tranche09.1`, package `0.1.0`, writes disabled, recurrence block and active/Logbook verification capabilities reported. A direct Today read with limit one and notes excluded returned one item with truncation. No unexpected routing change was observed in these calls. This is a bounded observation, not a routing guarantee. |
| Live read-only verified: fresh production stdio | Two fresh Python MCP processes using the registered executable each discovered all eleven input schemas matching the repository. Initialization and reported package version agree at `0.1.0`; capability values match the contract. Repeated identities within each process match; identities between processes differ. Both report writes disabled and no initial disk drift. These are not separate Codex sessions. |
| Live read-only verified: bounded production checker | Today, Inbox, synthetic title search, one exact-ID read and in-memory digest formatting pass. Limit three per list/search, notes excluded from lists, no task content printed, no UI reveal or mutation, zero Telegram requests. |
| Source drift observed | The current registered process retained its original instance and startup disk hash after the authorized source edit and changed `disk_changed_since_start` to true. It did not claim that edited Python was loaded. |
| Source loading tested offline | In an isolated production stdio process, editing the copied diagnostic schema leaves the running schema unchanged and reports disk drift. Replacing that process loads the changed schema, changes identity/startup hash, clears drift and starts with zero sessions. |
| Synthetic session lifecycle | Process replacement rejects the old synthetic handle with `SESSION_INSTANCE_MISMATCH`; in-memory snapshots are not restored. Expired/consumed/unknown/invalid handles remain distinct while bounded tombstone evidence exists. Clock-driven expiry is tested; no fifteen-minute live wait was performed. |
| Live manual handoff verified | **Not performed.** No disposable task has been supplied, no real session prepared and no reveal approved. Formal completion, stable-ID continuity after manual completion, separate Logbook membership and unchanged exposed fields remain pending. |
| Desktop / separate CLI sessions / client restart | **Not tested; manual intervention required.** No claim that different conversations share or isolate a process, or that a Codex reconnect necessarily replaces it. |
| Automatic existing-task writes | **Blocked.** `RECURRENCE_UNSAFE`, stable-ID targeting, project exclusion, read-only defaults, single-dispatch creation and uncertain-outcome handling remain in place. |

Source evidence remains explicitly `startup_disk_only_not_loaded_code`. It is
startup disk evidence, not an imported-code fingerprint. A false drift flag does
not establish byte-for-byte equivalence of all loaded code; changes before service
construction or a later edit-and-revert are outside that assertion. Package/schema
versions alone cannot distinguish all source edits.

No live handoff session was lost in this tranche because none was prepared.
The historical `SESSION_UNAVAILABLE` cause remains unknown. Namespace mismatch
identifies only a different namespace; it cannot independently prove a restart.

## Pending formal completion test

1. The user manually creates one fresh disposable ordinary nonrepeating Inbox
   task, with a unique synthetic title, and confirms which item is eligible.
   No historical or genuine work task is reused. Creation by the bridge would
   instead need a separately approved exact operation; no creation is authorized.
2. Before preparation, call info on the current connection. It currently reports
   source drift. With zero live handoffs, the user can reconnect first to load
   the small error correction, then confirm eleven tools/schema/writes disabled.
   Record this reconnect only after observing its actual result.
3. Find exactly one matching disposable item and retain its exact ID privately.
   Preparation checks supported item kind, project exclusion and initial open
   status, and captures the before-state in that server's private memory.
4. Return the private session receipt and 900-second expiry to the user; stop
   for explicit reveal approval. Never store the handle or before-state here.
5. After approval, reveal exactly once. The user completes it manually and
   confirms completion. Verify the original session before expiry; do not
   reconstruct a snapshot, silently replace a session or retry a failed test.
6. Separately perform an ID-filtered Logbook count for only that disposable ID.
   Formal verification must show completed status on the same ID, with only
   status changed among title, notes, tags, deadline and status. Exactly one
   Logbook match is separate location evidence; completed status alone is not.
   Report absence/ambiguity/lookup failure without inferring completion.

Preparation and reveal remain active-only; verification additionally uses guarded
Logbook lookup. Positive live Logbook evidence in Tranche 08.1 is historical and
does not establish a new live completion pass. The unavailable historical task
was neither queried nor restored. Non-English Logbook names can fail the fixed
supported lookup; no guessed scope or private API fallback is used.

## Pending cross-client steps — user operated

Do these with no live handoff in progress. Do not change global configuration,
kill unidentified servers or use real task mutations for lifecycle tests.

1. In this CLI conversation, call `things_server_info({})` twice and privately
   record instance/start time, schema, write flag and drift. Repeat after another
   turn. The currently observed same-process result is already recorded above.
2. When ready, open a separate CLI conversation manually with the same existing
   registration. Request only two info calls and tool discovery. Compare its
   identity with this conversation, then return here and call info again. Record
   shared versus different identity and whether either connection changed.
3. Open Codex desktop manually. In one conversation request two info calls and
   discovery, then do the same in a second conversation. Compare all identities
   privately; do not infer process isolation from conversation labels alone.
4. With no live snapshots, use an available supported reconnect control or quit
   and reopen the intended client. Repeat discovery and two info calls. Record
   whether identity/start time changed and whether source drift cleared. A new
   instance means old snapshots are unavailable; never transfer reveal approval.
5. Repeat desktop restart separately and record its result. The official
   [MCP guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) describes
   stdio configuration and client setup; it does not substitute for these local
   routing observations. No unverified restart command is proposed.

Synthetic process replacement and instance mismatch are already covered through
the fixture subprocess tests. Production clients must not prepare fake task IDs
or introduce a synthetic adapter into the global registration to repeat them.
If client-specific synthetic-session routing is later needed, design a separate
explicit test configuration first; it remains untested in actual clients.

## Validation and remaining work

Passed commands: full unittest discovery; focused discovery for `test_handoff.py`,
`test_logged_handoff.py`, `test_protocol.py`, `test_diagnostics.py`;
`scripts/check_mcp.py --fake` and `--live`; Python compileall; local full
AppleScript compilation with `osacompile`; documentation checks; `sh -n` on the
launcher; `git diff --check`. Compilation output was temporary. No Telegram
messages, Things task mutations or global write opt-in occurred.

Changed files: `handoff.py`, `test_handoff.py`, `test_protocol.py`, `README.txt`,
`docs/manual-handoff.md`, `docs/operations.md` and this report. The dependency
lockfile, AppleScript implementation, registration and CI workflow are unchanged.
Diff review checks for task data, handles, private paths, credentials and claims
that exceed observed evidence. No commit or push is planned.

Tranche 10 remains incomplete until the approved live completion and required
manual client observations are performed. Recover from a lost handoff by stopping,
reporting its supported error and checking info; a new baseline needs user
authorization and new reveal approval. It cannot verify the old comparison.
Recurrence, checklists, start dates, placement and Cloud sync remain outside the
five-field comparison. Recommended next work is to close this manual evidence
matrix before selecting a feature tranche; no new automatic-write capability is
supported by the current recurrence evidence.

## Subsequent user-confirmed live outcome (2026-11-15)

After this report, a fresh registered connection and a new user-created disposable
ordinary nonrepeating Inbox task completed the formal test in the user's session.
Following separate explicit reveal approval and the user's manual completion,
the original session returned verified, only status changed, and no unexpected
compared fields. Same-ID completed status and a separate exact-ID Logbook count
of one were observed. Writes stayed disabled. This supplements the earlier
pending result; historical failed Test C remains failed. See the attributed
[Tranche 11 evidence](tranche-11-report.md). No task or session identifiers are
persisted here. Cross-client lifecycle observations remain separate pending work.
