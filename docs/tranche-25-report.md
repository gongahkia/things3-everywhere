# Tranche 25 — safe sequential batch task creation

## Outcome and registered acceptance

**REGISTERED TRANCHE 24B ACCEPTED.** Tranche 25 is **source-ready**, with batch
execution tested offline only. No Things task was created or modified, no real
navigation was dispatched, and no callback receiver was bound during live checks.

Before editing, the actual registered Codex MCP returned exactly `tranche24b.0`,
seventeen tools, 55 operation descriptors and `writes_enabled=false`. Two initial
information calls and a later final call retained instance
`c2612a0e12bd10f909dbe35bd34662b1`. Registered scheduling previews passed for
`today` and a valid date-only value, including separate deadline, URL routing,
omitted organization versus explicit project, and explicit Inbox conflict.
Tomorrow, an invalid date and a time-bearing value were rejected. Default
unscheduled creation still selected AppleScript/Inbox. Previews reported
`SCHEDULING_UNVERIFIED`; enabled-policy execution rejection and zero dispatch/bind
were verified synthetically, not by a real scheduling execution. The existing
scheduling-control task was not changed.

Registered project/tag discovery, typed project details, one bounded project-task
query and exact-ID batch read passed, with notes omitted. Historical read and
creation contracts passed the baseline suite. Final registered diagnostics stayed
`tranche24b.0`, seventeen tools / 55 descriptors, writes disabled and expected disk
drift after source edits. Standalone/source checks do not establish registered
Tranche 25 acceptance. No registration change was made.

## Repository baseline and preservation

Checkout: `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`, branch
`main`, HEAD `df0119ab3c7b2c6e349c87e99d04c7f2021ef07b` (`newcapturingthingsg`).
The working tree already contained unpublished Tranche 24B changes in README,
capability/creation/scheduling/roadmap documents, capability/diagnostic/scheduled
source, URL tests, and untracked scheduled tests/checker/report. Before edits,
131 tracked/visible untracked files were copied and hashed under ignored
`.local/tranche25/baseline/`; historical ignored receipts were untouched.

Manifest, launcher/CI/check scripts, supplied repository instructions, Tranche 15
audit/roadmap, 24A/24B reports, creation validation, native Inbox creation, URL
project creation, eligibility/tag reads, callback receipts, exact-ID verifier,
write policy, capabilities and synthetic fixtures were inspected. No Makefile,
formatter, linter or separate type-check command is configured. Baseline:
**617 tests passed**, no skips. Dependencies, lockfiles and pre-existing work were
preserved. No pull/reset/clean/commit/push/merge, private Things database/token
access, recurrence-worktree access, service installation or background service
startup was performed.

## Changed files

There are 36 changed files relative to the saved starting snapshot, rather than
conflating earlier dirty work with this tranche:

- Source: new `src/things3_everywhere/batch_creation.py`; `service.py`, `tools.py`,
  `adapter.py`, `model.py`, `capabilities.py`, `diagnostics.py` in that directory.
- Tests: new `tests/test_batch_creation.py`; `fake_server.py`, `test_service.py`,
  `test_scheduled_creation.py`, `test_capabilities.py`, `test_batch.py`,
  `test_details.py`, `test_lifecycle.py`, `test_projections.py`, `test_protocol.py`,
  `test_scheduling.py`, `test_sorting.py`, `test_ui.py`, `test_workspace.py`.
- Checkers: new `scripts/check_batch_creation.py`; inventory/schema expectations
  in `check_batch.py`, `check_capabilities.py`, `check_lifecycle.py`,
  `check_projections.py`, `check_scheduled_creation.py`, `check_scheduling.py`,
  `check_sorting.py`, `check_ui.py`.
- Documentation: `README.txt`, `docs/destination-creation.md`,
  `docs/capabilities.md`, `docs/tranche-15-capability-audit.md`,
  `docs/tranche-15-roadmap.md`, this report.

Previously dirty scheduling implementation/docs and historical reports remain
preserved. Existing compatibility hash fixtures are retained; normalization omits
only the newly authorized tool. A new exact hash assertion independently locks
all seventeen Tranche 24B definitions, defaults, descriptions and annotations.

## Input/output, preflight and ordering

`things_create_tasks({tasks:[{fields,destination?}, ...], execution:"preview"})`
requires 1–5 entries and defaults to preview. Each entry reuses singular field and
destination validation. Unknown arguments, malformed entries, unsupported fields,
invalid destinations and exact duplicate input titles are rejected. Per-entry
errors retain zero-based indices; envelope errors remain sanitized top-level
errors. Caller order is preserved.

Inbox supports its existing AppleScript title/notes/existing-tags/date-only-deadline
combinations and 20,000-character notes limit. Project IDs support the established
URL combinations and 10,000-character notes limit. Each task can differ. Valid
`when` is preview-only and blocks batch execution; every area blocks batch
execution, including title-only. Reminders, recurrence and unsupported fields are
rejected. Singular area functionality and `RECURRENCE_UNSAFE` remain unchanged.

All entries validate before any eligibility read. Then singular previews resolve
destinations, check eligibility and existing tag names, select backends and check
local dispatcher prerequisites. Callback availability is not probed/bound during
preflight. If any item fails, zero creations dispatch; valid siblings are retained
as unattempted. Field/destination execution blockers and disabled write policy
also reject the entire execution request. Preflight is not a reservation or atomic
snapshot: each actual item rechecks prerequisites, then invokes singular creation
exactly once, repeating destination/tag validation before dispatch.

The existing write lock covers preflight through the final receipt. One item
completes its exact stable-ID content and placement verification before the next
starts. No competing backend or weaker verifier was introduced. Exact callback or
native ID, ordinary kind, title, notes, observed tag set, deadline/absence, open
status and destination retain their original checks. Project verification requires
the exact direct parent, one project match and zero Inbox matches. Inbox uses its
existing placement verifier. Duplicate returned IDs stop with both receipts.

Previews include overall status/count, normalized requests, resolved destinations,
selected backends/limits, expected properties, blockers, authorization and explicit
non-atomic/recovery semantics. They do not bind receivers, create approval, enable
writes or dispatch creation. The full input/output contract and example are in
[destination creation](destination-creation.md#small-sequential-batches-tranche-25).

## Partial failures, authorization and resources

Overall execution outcomes are `verified`, `stopped` and
`rejected_before_dispatch`. Item outcomes are `verified`, `accepted_unverified`,
`unknown`, `not_attempted`, `rejected_before_dispatch`. Every nonverified item
stops execution, including pre-dispatch rejection after earlier verified work.
The result retains individual receipts/recovery IDs, verified/attempted counts
and untouched remainder. `mutated=null` means uncertain mutation, never false
“nothing created.” MCP failures retain the structured partial body with
`isError=true`; consumers must inspect it.

There is no retry, rollback, compensating edit/delete/move, title-based identity
reconstruction, repair or automatic remainder restart. Keep receipts private and
inspect exact known IDs read-only. Unknown outcomes without IDs need human
inspection. An interruption can lose the in-flight response; there is no durable
journal. A new request requires fresh review and approval.

Real execution requires separate explicit approval of the **exact batch**,
process-local `THINGS_ALLOW_WRITES=true` and `execution="execute"`. Single-task
approvals do not authorize a batch. No live execute call was made in this tranche.
Persistent write policy and MCP registration were not changed.

Bounds: five tasks, request 524,288 serialized bytes, notes 100,000 characters /
262,144 UTF-8 bytes, preview 750,000 serialized bytes, receipt 350,000 bytes,
complete body 2,600,000 bytes / MCP envelope 8,000,000 bytes. Existing per-task
field limits remain. Output bounds include JSON escaping; larger Unicode batches
may reach a byte limit before a character limit. Receipt overflow stops with a
sanitized unverified receipt retaining the recovery ID.

Lifetime is 900 seconds from preflight with 180 seconds required before admitting
another item. Existing dictionary/native/callback timeouts are 10s / 20s / 60s;
callback requests retain their 8,192-byte cap. The reserve covers the existing
bounded production path; no in-flight mutation is killed on expiry. It is a
cooperative bound, not a hard real-time claim under OS/process suspension. One
process-local batch attempt is admitted at a time, including previews, with
nonblocking `CREATION_BATCH_BUSY` for contention. Same-service single writes
cannot interleave. There is no cross-process lock, global exactly-once guarantee,
persistent queue, worker or database.

## Verification

Full suite: **671 tests = 617 baseline + 54 new**, no failures or skips. Focused
tests, subtests and SDK checks are not added again to this count.

| Check | Result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS: 671 tests, no skips. |
| New focused batch suite | PASS: 54 tests, including production singular routing/callback/verifier with mocked native, socket and URL I/O; included above. |
| Existing creation/identity/project/URL/callback/scheduling suites | PASS; separate creation-family run passed 197 tests, all included in the full count. |
| Eleven `scripts/check_*.py --fake` checks | PASS: MCP, workspace, lifecycle, batch reads, sorting, UI, capabilities, projections, scheduling, scheduled creation, new batch creation. |
| New batch MCP checker | PASS: write-disabled preview/rejection, synthetic three-item success, middle accepted-unverified stop with private recovery ID and unattempted remainder. No real Things backend; zero real creation attempts. |
| Python compilation | PASS: `.venv/bin/python -m compileall -q src tests scripts`. |
| AppleScript compilation | PASS: all six repository `.applescript` sources through `/usr/bin/osacompile`, compile only. |
| Documentation / shell / diff | PASS: `scripts/check_docs.py`, `sh -n scripts/run_mcp.sh`, `git diff --check`. |
| Live read-only acceptance | PASS: registered existing discovery/read contracts and source two-task project preview, writes disabled, zero creation entries and zero callback binds. |

The existing projections checker explicitly labels its synthetic empty-Inbox
positive notes comparison incomplete. Scheduling checks retain incomplete
authoritative UI Start equivalence, rollover and known-repeat controls; these are
existing limitations, not batch acceptance requirements. Real batch execution,
area placement and scheduled creation were intentionally not tested live.

## Proposed future live acceptance — not executed

Two exact requests and the actual source preview are kept privately in ignored
`.local/tranche25/proposed-live-request.json` and `proposed-live-preview.json`.
The proposal uses the already discovered open **Dev Roadmap** project. Its exact
stable destination ID is in that private request and the final handoff, rather
than publishing existing workspace IDs in repository documentation.

1. Title: `Things3 Everywhere Tranche 25 batch acceptance — content`.
   Notes: `Synthetic acceptance proposal. Verify exact content and project placement.`
   Tags: `["Pending"]`. Deadline: `2026-12-10`. No `when`.
2. Title: `Things3 Everywhere Tranche 25 batch acceptance — defaults`.
   Only title supplied: expected empty notes/tags, absent deadline, open status.
   No `when`.

Both use the same exact project destination and select `things_url`. The actual
source preview returned `outcome=preview`, count 2, only `READ_ONLY`,
`supported_for_execution=true` for both, `mutated=false`, zero creation calls and
zero callback binds. Its read-only eligibility reads confirmed project and tag
availability at that time; future execution must recheck them.

After fresh registered acceptance and **separate explicit approval**, the same
exact tasks with top-level `execution="execute"` would each dispatch once through
the existing callback URL path and reconcile exact IDs/content/direct project
placement before proceeding. Any unverified/unknown result stops, retains private
receipts and leaves later items unattempted. No repair or retry is authorized.
No cleanup, deletion or other existing-task mutation is included in the proposal.

## Remaining work

**Tranche 25 source-ready: yes. Registered Tranche 25 accepted: no. Live batch
execution accepted: no. Things task data modified: no.** First accept source
`tranche25.0` in a later fresh Codex session: eighteen tools, 57 descriptors,
stable identity, disabled writes and safe batch previews. Then request separate
approval for the exact proposed batch. Tranche 26 (new project creation) is the
next implementation tranche after acceptance; it was not begun. A supported
authoritative Start reader and direct-area placement acceptance remain independent
future work and do not block ordinary Inbox/project batch creation.

## Registered and live acceptance addendum — 2026-11-17

Registered acceptance subsequently passed in the actual retained MCP: `tranche25.0`,
18 tools, 57 descriptors, stable identity and disabled writes. The exact prepared
two-item proposal resolved to Dev Roadmap through `things_url`, preserved content
and omitted-field defaults, and previewed with only `READ_ONLY`, zero dispatches
and no callback receiver. Existing tool/recurrence/handoff contracts passed.

After separate explicit approval, one production CLI invocation dispatched exactly
two creations in order. Both returned distinct callback IDs and passed integrated
content, ordinary-kind/open-status and direct project placement verification before
the next item proceeded. Registered exact-ID reads and the independent read-only
AppleScript verifier agreed: one exact Dev Roadmap membership, zero Inbox matches
per item. CLI exit was zero, receivers closed and no listener remained. No retry,
repair, cleanup or uncertainty occurred. Persistent registered writes stayed false.
Private IDs, receipts and readback evidence remain under ignored
`.local/tranche25/live-approved-batch/`; they are not republished here.

**Tranche 25 registered acceptance: yes. Exact two-item live batch: verified.**
Earlier source-only and no-live-batch statements in this historical report precede
this addendum. Other batch field/destination combinations are not thereby live-verified.
