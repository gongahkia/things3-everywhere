# Tranche 12 — destination-aware creation

**Acceptance update:** the subsequent one approved live project creation failed
placement acceptance: acknowledged creation and verified content, but Inbox
membership and no project parent. Overall result was `accepted_unverified`.
No retry or compensation occurred. The approval is consumed. See the
[Tranche 12.1 investigation](tranche-12-1-report.md). The sections below record
implementation-time checks before that failed live acceptance.

Implementation and safe checks completed on 2026-11-15. No real task creation,
existing-item mutation, move, deletion, completion, cleanup or sync test occurred.
Live destination creation remains pending separate exact-request approval.

## Baseline and preserved work

The checkout started clean. The pinned Python 3.11.16 environment and frozen
`uv.lock` were retained. Before edits, the full suite passed 150 tests.
No pull, reset, clean, staging, commit, push, registration/configuration change,
Telegram request or additional Codex client occurred.

The user's Tranche 11 registered-client acceptance is attributed in the
[Tranche 11 report](tranche-11-report.md#user-attributed-registered-client-acceptance).
Existing reads, handoffs, pagination, diagnostics and automatic existing-task
write restrictions remain covered by the full regression suite.

## Contract and mechanism

The existing `things_create_task` accepts optional top-level `destination`.
Omission retains Inbox. Explicit Inbox, typed stable project ID and direct area
ID are supported; no extra MCP tool was added. Capability schema deliberately
advances to `tranche12.0`. See the [complete contract](destination-creation.md).

The installed Things 3.24.1 dictionary and official commands guide were inspected.
Creation uses the existing fixed AppleScript backend and one `make` dispatch with
properties and resolved destination, with no intermediate move. Container lookup
uses the workspace implementation's typed collections, stable-ID matching,
class checks and explicit identity-conflict handling. The creation resolver
omits the workspace task-scan cap because it reads container eligibility rather
than enumerating its children. Projects must be open in the application projects
collection. Area status is not exposed; recurrence remains unknown.

Preview resolves destination and tags, returns supplied fields plus defaults,
and reports READ_ONLY. Execution checks the existing opt-in at service, adapter,
transport and script boundaries, revalidates destination and tags, and does not
retry. Exact-ID read-back checks supported task kind, content and direct placement.
Missing properties, unexpected tags, mismatched parents or unavailable membership
produce accepted-unverified results rather than verified receipts. Valid returned
IDs survive failed verification privately. CLI summaries suppress IDs and nested
preview content.

These are observed postcondition checks, not cross-process transactions or
exactly-once execution. Tags compare the exact names returned by Apple's supported
collection; undocumented inheritance is not assumed. Parent tag effects could
leave a live write unverified. No live write invariant has yet been demonstrated.

## Files changed

- `src/things3_everywhere/validation.py`, `tools.py`: separate destination contract.
- `service.py`, `adapter.py`, `transport.py`, `things.applescript`: preview,
  eligibility, direct creation and exact-ID placement/content verification.
- `model.py`, `errors.py`, `cli.py`: adapter seam, private recovery ID and summaries.
- `diagnostics.py`, `scripts/check_workspace.py`: schema and capabilities.
- `tests/test_creation.py`, `test_service.py`, `test_adapter.py`, `test_protocol.py`:
  new synthetic coverage, fixtures, script guards and stdio contract checks.
- `README.txt`, `docs/destination-creation.md`, `docs/verification.md`,
  `docs/tranche-11-report.md`, this report: contract and actual evidence.

## Offline checks

The final full suite passed **167 tests**; focused/intermediate runs are not added
to that count. Execution tests use fake adapters/transports. Pure AppleScript
guard tests use synthetic values without Things calls. An intermediate suite
failed because the workspace checker still expected tranche11.0; updating that
expectation resolved the failure.

Commands, all passing:

```sh
uv run --frozen python -m unittest discover -s tests
uv run --frozen python -m compileall -q src tests scripts
uv run --frozen python scripts/check_mcp.py --fake
uv run --frozen python scripts/check_workspace.py --fake
uv run --frozen python scripts/check_docs.py
sh -n scripts/run_mcp.sh
git diff --check
osacompile -o /tmp/things-t12.scpt src/things3_everywhere/things.applescript
osacompile -o /tmp/workspace-t12.scpt src/things3_everywhere/workspace.applescript
```

## Live checks and remaining approval

The actual registered connection still reports `tranche11.0`, writes disabled,
and disk changed since startup. It needs reconnecting to expose the new schema.
No reconnect or registration change was performed. Startup disk hashes explicitly
do not establish loaded-code equivalence.

Independent live checks used a **fresh production read-only stdio MCP process**,
not the registered connection: tranche12.0, writes false, one bounded Today result,
two projects returned and zero areas returned. Non-mutating Inbox and project
previews passed, both reporting READ_ONLY. No area was created to populate the
check; live direct-area preview remains untested. A separate read-only production
adapter check exercised the new exact-ID inspection path against one existing
task and returned kind/placement fields. That is not live creation verification.

One synthetic request, its discovered project identity and exact preview are
saved only under ignored `.local/` for user review. No private container IDs or
personal task contents are included in this report. The existing project must
be explicitly approved; discovery does not authorize it.

The proposed route after approval is the existing CLI with process-local
`THINGS_ALLOW_WRITES=true`, `execution="execute"`, and the saved exact request.
This would not be execution through the registered read-only connection. No
write-enabled process has been run. The registered configuration stays false.
No cleanup, deletion, completion or sync test is included in that proposal.
