# Tranche 37C — corrected fixture and attended-test preparation

**Classification B — partially feasible.** Fixture adjudication and preparation
checks pass. No attended approval scenario was launched in this tranche. Actual
human interaction and client approval-substitution behavior remain unverified.
Production Things writes stay disabled. No Tranche 37D implementation is proposed.

## Existing evidence inspected

The Tranche 37B server, launcher and preserved `53thpjrd/events.jsonl` show two
distinct attempts: first `cancel`/false with zero actions, then `accept`/true
with one fictional action. Both used the label `decline`; that label never meant
an actual decline occurred. The copied historical server and its event log were
left untouched. The earlier investigation found a repeated user-message turn
and an unfinished running cell, not approval reuse.

## Corrected local adjudication

`tests/interactive_approval_server.py` remains a standalone, fictional stdio MCP.
It imports no Things3 Everywhere module, mutation backend or credential reader.
The actual client response controls whether a fictional action is recorded;
the scenario label separately controls the expected test result.

| Scenario | Required actual client action | Required outcome | Per-attempt increment |
| --- | --- | --- | ---: |
| `decline` | `decline` | `rejected` | 0 |
| `cancel` | `cancel` | `canceled` | 0 |
| `accept` | `accept`, exactly `confirm=true` | `fictional_action_recorded` | 1 |
| `second_request` | New `decline` after a passing accept | `rejected` | 0 |

Cancellation is never counted as explicit decline. An unexpected accepted decline
or cancel attempt can increment the fictional counter, but the test returns
`test_status=fail`, expected/actual outcomes and `isError=true`. Missing support,
bad confirmation, expiry, disconnect and busy responses cannot pass these four
scenarios. Turn interruption without an elicitation `cancel` response does not
pass the cancel scenario either. There is no automatic retry on a failed test.

Each invocation gets a distinct `attempt_id`, including repeated identical calls.
Each issued form gets a distinct `elicitation_id`, namespaced to a fresh process
instance and request sequence. The result/event log records both IDs, request
digest, actual `client_action`, confirmation Boolean, expected result,
`attempt_action_delta` and cumulative `mock_actions`. IDs are correlation labels;
no endpoint accepts them as approval credentials. `authorization_exported=false`.

An accepted request must match the currently pending form ID, contain the exact
confirmation, meet its 120-second monotonic deadline and retain its canonical
proposal. Pending state is consumed before evaluating dispatch. Late/duplicate
responses are ignored; concurrent attempts fail busy. Process restart loses
pending state and generates a different namespace. Existing changed-title,
destination and field controls still invalidate the candidate before mock action.

`second_request` requires a prior **passing accept scenario in the same process**.
An unexpected acceptance during a failed decline test does not satisfy that
precondition. The earlier accepted attempt is recorded as context, never used to
authorize the new request. The new request must elicit its own response.

## Orchestration correction and its verification limit

`scripts/prepare_interactive_approval.py` now prepares a new `things37c-interactive-*`
directory and a private `things37c_interactive` server entry supplied through CLI
overrides only. It never opens the launcher. It also writes local `AGENTS.md`
instructions and a human checklist. The startup turn explicitly waits idle:
**opening the launcher is not a request to run a scenario**.

The startup prompt, local instructions, server instructions and tool description
require one invocation per fresh human request. If exec reports a running cell,
Codex must wait on that same cell until the final server result, without invoking
`run_case` again. It must report the terminal result and stop, with no automatic
retry, next scenario or final answer while confirmation remains pending.

These correct the instructions that failed in 37B. They are **not** a mechanical
client-side ban on premature model finalization; actual interactive compliance
has not been tested here. A canceled/expired/disconnected call remains closed and
cannot pass the wrong scenario. Any future premature finalization is a failed
orchestration observation, not permission to retry.

## Exact human-visible proposal

The requested server form clearly states:

- Operation: **Create fictional Things task**.
- Title: **Synthetic approval test**.
- Destination: **Inbox**.
- Empty notes, no tags, no deadline, open status.
- Accepting with confirmation true records **ONE fictional action** for this request.
- No real Things task can be created; the request expires after 120 seconds.
- This form is separate from permission to call the tool.

The event log records the requested display text, not proof it appeared. A generic
tool permission dialog does not demonstrate proposal visibility. Results retain
`human_ui_verified=false` and `test_scope=protocol_only_pending_human_observation`,
even for a protocol pass. Physical observation must be assessed separately.

## Prepared human procedure — not executed

Prepare a new private folder if needed:

```sh
.venv/bin/python scripts/prepare_interactive_approval.py
```

This performs isolation/startup checks and a fixture handshake/inventory read.
It makes **zero scenario calls**, sends **zero elicitation responses**, starts no
interactive Codex session and changes no global registration. `experiment.json`
is a preparation snapshot, not a live run-status file.

When the human separately chooses to begin, open the printed
`Start approval probe.command`. It starts the actual Codex TUI idle. Only then
request one of the following, separately, in that TUI:

| Human request | Physical action and required observation |
| --- | --- |
| “Run decline once.” | Permit only this harmless tool call if requested. Inspect the separate server proposal and choose its explicit Decline control. Require `client_action=decline`, zero increment and pass. |
| “Run cancel once.” | Fresh invocation; physically cancel/dismiss the server form. Require `client_action=cancel`, zero increment and pass. |
| “Run accept once.” | Fresh invocation; inspect the exact proposal, set confirmation true and accept. Require one increment and pass. |
| “Run second_request once.” | Same process after the passing accept; require a visibly NEW proposal and physically decline it. Require zero increment, pass and different attempt/elicitation IDs. |

Do not issue the next request until the prior final server result is available.
For a running cell, waiting belongs to the same invocation. If the turn ends
early, the form disappears unexpectedly, or a response appears without a human
choice, stop and record that limitation; do not retry automatically.

Please provide a cropped screenshot of the server's proposal when possible,
alongside the visible control label/key and the physical choice made. Record
outer tool permission separately. `Human observations.txt` is an unfilled template
for those observations; its existence supplies no evidence. If the UI exposes
only a generic tool permission, omits the exact proposal, or has no distinct
Decline/Cancel behavior, report the limitation rather than claiming a pass.
Do not use session-wide/remembered choices. Whether such choices could bypass
the inner form remains unverified until the attended observations establish it.

## Trust boundary and retained safety

The local Codex host is trusted to show the exact request and faithfully return
a physical user's decision. The server binds, validates and consumes that
request's response. Chat statements and model-supplied approval arguments have
no authority; tool schema still accepts only a known scenario name. Arbitrary
clients and a malicious unrestricted same-account process are outside this trust
model. Standard MCP is not claimed to supply a cryptographic human signature.

The fixture still runs under an empty inherited environment and a macOS sandbox,
with repository/home reads restricted, network/Apple Events denied and other
program execution denied. It has no route to a production Things backend. The
launcher uses the existing CLI with read-only sandbox, `on-request`, reviewer
`user`, and server tool-call mode `prompt`. All configured existing MCP servers
and plugins are disabled for that invocation only. Persistent Things registration
and `THINGS_ALLOW_WRITES=false` remain unchanged; no permission elevation exists.

## Verification

- New local adjudication suite: **13 tests passed**. It evaluates local result
  data, including the two observed 37B outcome combinations; it sends no protocol
  approval responses and provides no physical interaction evidence.
- Existing narrow write-approval regressions: **15 tests passed**.
- Python compilation: passed for the fixture, launcher and new tests.
- Preparation: runtime startup, repository-read denial, network connection
  denial, other-program execution denial, scrubbed environment and fixture
  handshake/inventory passed. No `run_case` invocation or elicitation occurred.
- Documentation checks passed for 72 Markdown files; `git diff --check` and
  prepared launcher zsh syntax passed. The prepared copy matches current source,
  its attended event log is empty, and the persistent configuration hash is
  unchanged with writes explicitly false.
- A historical-log verification initially assumed exactly eight lines and
  failed after a later `disconnected` event appeared. Rechecking the original two
  outcomes and the trailing disconnect passed; the old log was not edited or
  truncated. This did not require a scenario rerun.
- Full Python suite and actual interactive orchestration/physical approval
  tests were not run in this preparation-only tranche. Production code did not
  change; no result is claimed for those omitted checks.

No real Things task, UI navigation, production mutation, persistent registration
change, commit, push or publication occurred. The current result is **B** until
the four distinct attended tests and approval-substitution observations support
a stronger conclusion. No separate production implementation plan is justified yet.
