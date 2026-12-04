# Tranche 37D — individually approved creation

Implementation and automated verification pass. The production activation gate
remains **closed** pending production-style physical Codex acceptance. Full
Tranche 37D acceptance is incomplete. No real Things mutation or global
registration change is authorized.

## Baseline and interface

The clean initial working tree reported `tranche36.0`, 22 tools and 60 operation
descriptors at HEAD `853b2d404a0c372d01dc75a8ca8f253775490b1d`.
The measured baseline was **1,129 passing tests in 118.637 seconds**.
Installed Codex is **0.170.0**, MCP SDK 1.28.0, Python 3.11.16; pinned dependencies
are unchanged. Historical reports and local receipts remain preserved.
During work, HEAD advanced externally to
`2324cf02d192837339baaebf52a508f5428ea954`, incorporating implementation files.
This agent issued no commit, push, pull, reset or clean command and did not alter
that external history. The initial revision remains the baseline for this report.

New source schema is **tranche37d.0**, **23 tools / 63 descriptors**.
`things_create_task_approved(fields, destination?)` adds one narrow MCP interface
and three destination descriptors. Existing `things_create_task` preview and
separately authorized CLI execution contracts remain available. No model-facing
approval argument, authorization token, raw URL, script or shell is exposed.
Legacy creation capability constraints use existing `shared_contract` references
to preserve the established diagnostic byte budget; expanded contracts are
checked against their historical hashes.

## Trust, authorization and execution

The local Codex host is trusted to display and accurately relay its form. Only
the awaited server-initiated response `action=accept`, strict Boolean
`confirm=true` authorizes the exact pending request. False submissions reject;
Esc cancels. Protocol decline rejects too. Outer tool permission, conversational
approval, automatic outer approval and model arguments confer no authority.
The server cannot authenticate a physical gesture independently of the host or
resist a malicious client or unrestricted same-account process.

Lifecycle: `validate → preflight → display → confirm → revalidate → dispatch once
→ verify`. The full normalized fields, operation, destination kind/exact ID,
resolved presentation/defaults and unique in-memory attempt are bound before
elicitation. Approval expires after **120 monotonic seconds**. Display is capped
at **64 KiB**, rejecting oversize requests without truncating their approval.
The admission lock rejects competing approval requests without queueing them.
After confirmation, the shared write lock covers fresh eligibility checks,
dispatch and readback. Input or presentation changes invalidate approval.

The private process-local capability binds the policy object, worker context and
exact creation. The native sink consumes it before a single dispatch; no token
is exported and restart discards state. Interruption observed before consumption
revokes it; after consumption, existing bounded dispatch/readback completes
without retry. Cross-crash exactly-once execution is not claimed.

Ordinary `WritePolicy.enabled` stays false. Only the existing fixed creation
child receives its native write flag; the server environment, reads and other
tools do not gain write access. The established Inbox AppleScript and project/
Area URL transports, correlated callbacks, stable IDs, verifier and uncertainty
receipts are reused. Existing CLI authority is preserved separately.

Supported: Inbox/project title, optional notes, existing tags and date-only
deadline; direct Area title only. Scheduling stays `SCHEDULING_UNVERIFIED`;
existing-task recurrence safety stays `RECURRENCE_UNSAFE`. No organizational,
editing, completion or movement authority is added.

Rejection, cancellation, expiry, invalidation and unavailable clients stop before
dispatch. Callback/native uncertainty remains `unknown`; acknowledged creation
with failed exact-ID readback remains `accepted_unverified` with its ID. No retry,
fallback, replacement, repair, compensation or title-based identity inference.

## Verification evidence

The authorization suite currently has **35 passing synthetic tests**. It covers
strict form responses, false/cancel/decline, timeout, client capability absence,
fabricated arguments/text, field/destination changes, changed eligibility,
concurrency, prior acceptance/new request, replay isolation, restart, unrelated
tools/batches, cross-thread/policy misuse, interruption around consumption,
native failure, callback timeout, failed readback and child permission isolation.
Real subprocess and network dispatch are forbidden in those tests.

The additional synthetic SDK checker exercises the production MCP/server and
native/URL verification paths with in-memory I/O: five distinct elicitation IDs,
accepted Inbox/project operations, False rejection, cancellation, protocol decline,
replayed old response ID, invalid authorization arguments and unsupported client.
These automated responses are not physical human evidence.

The final full suite passed **1,164 tests with zero skips**. All **18 synthetic
MCP checkers** passed, including old creation, project/Area/tag, callback,
manual-handoff, recurrence/scheduling, summaries, resource/privacy and new
authorization checks. Python compilation, **12 AppleScript compilations**,
protocol/schema declarations, frozen dependencies, documentation, shell/zsh,
whitespace, setup preflight and fresh standalone launcher/console parity passed.
These standalone processes are not registered-client acceptance.

Temporary sdist and wheel build plus **13 isolated installation checks** passed:
empty dependency cache, pinned interpreter, repeated setup, Unicode/spaces paths,
entry points, identical declarations and six bundled native scripts. Artifacts
were built only in a temporary review directory, not published or substituted for
accepted archives. No dependency/lock version changed.

Source verification recorded 32 PASS checks and four deliberate skips: persistent
registration fixture (checked separately read-only), actual registered
declarations, live task reads and new creation receipts. The read-only registration
inspection passed separately; its configuration SHA-256 remained
`dfc11bfaae1503df94b18499a79c580eef053eab1e3e7e7336b840c46524f302`.

The earlier full integration run passed **1,155 tests in 150.226 seconds** before
nine additional authorization tests and cancellation hardening. Early failed runs exposed
and corrected a synthetic socket guard, a shared project/task authorization
adapter regression, inventory expectations and diagnostic budget representation;
no native timeout or safety limit was increased.

## Actual interactive Codex evidence

The owner attested Tranche 37C physical True/False/Enter/Esc behavior and a fresh
negative request after acceptance. Its fixture now correctly treats accepted
False as rejection rather than requiring protocol decline; strict True remains
the only action gate.

Production-style session `things37d-synthetic-z5w0szsq` made exactly one approved
creation tool call for Buy milk. Attempt `d47f2ca844a2453d9aed156c2b091eb2`
returned `SCRIPT_UNAVAILABLE` after **6.433 ms**, zero dispatches, no form request.
The user reported `not_attempted`, no ID, one call and no retry. This is no UI
confirmation evidence. Cause: the isolated fixture inherited a production
prerequisite checking executable access to real osascript; its sandbox correctly
forbids process execution. The fixture now checks only its in-memory backends.

A fresh isolated session `things37d-synthetic-k0_tpkwe` is open for physical
production-style validation. Its first invocation used one creation MCP call,
attempt `87cd029da83441289f3039b5953bc8cc`, elicitation ID `0`. The response was
`accept/confirm=false`; it returned `rejected`, zero fictional dispatches, no ID,
**1,525.377 ms** measured call latency including form time, **457 response bytes**.
The owner reported rejection, one call and no uncertainty. Physical choice,
visible exact title/defaults/destination and prompt count still need explicit
human observation; the log proves only the sent form and returned response.

No scripted response is used in that actual client session. Each example requires
a new human request and its own final result; pending executions must be awaited
on the same running cell. The complete source form intentionally says REAL task,
while this test composition has only synthetic I/O. Its sandbox denies Things,
AppleEvents, network, credentials, arbitrary child execution and writes except
its own synthetic event log. Other configured MCPs/plugins are disabled only for
this invocation. The production gate is overridden solely in test composition.

Human UI visibility, exact fields/defaults, prompt counts, rejection/cancel,
single action and fresh confirmation after acceptance remain pending for this
production-style session. A sent elicitation is not evidence of displayed UI.

### Subsequent human-attended Test 1 — negative confirmation

The separately requested single negative test used Codex CLI **0.171.0** and
fresh isolated session `things37d-synthetic-laipv1u9`. Production activation
remained false and the persistent configuration hash remained unchanged.
The in-memory fixture and sandbox were checked before launch: real osascript
execution and an unrelated child executable were denied; AppleEvents and network
were denied by the profile. No production Things dispatch was available.

Exactly one `things37d_synthetic.things_create_task_approved` call used title
`Tranche 37D synthetic approval test` and explicit builtin destination `Inbox`.
Attempt `5bb332b523bf44ed90e81a0cdbc6e2e8`, session-scoped elicitation ID `0`,
received **`action=accept`, `confirm=false`** and returned **`rejected`**.
Fictional action delta was **zero**, no task ID or authorization was exported,
and no creation permit was granted. Measured call latency was **109.64 ms**
including the form response; the response was **457 bytes**.

After reporting accidental Terminal closure, the owner replied **“yes”** to the
question confirming personal observation of the exact title/Inbox and physical
False + Enter submission. This is user-attested human UI evidence alongside
the protocol log, not an inference from that log. Prompt count and full-default
visibility were not supplied. The completed result was reopened in a read-only
viewer; no second creation invocation or Accept/Cancel/replay test was launched.
This establishes the attended negative test only. Production remains disabled.

### Subsequent single human-attended acceptance control

The owner separately requested exactly one acceptance test through
`things37d_synthetic.things_create_task_approved`. A fresh Codex **0.171.0**
session, `things37d-synthetic-afc6azvt`, used the same checked in-memory fixture
and sandbox restrictions. Production activation remained false, persistent
`THINGS_ALLOW_WRITES=false` and the configuration hash remained unchanged.

Exactly one creation call and one form used title
`Tranche 37D synthetic accept control` and explicit builtin destination `Inbox`.
The requested display included empty notes, no tags/deadline and open-status
defaults. Attempt `6605c9f277484f6f84a4d80b3da5cdae`, session-scoped elicitation
ID `0`, received **`action=accept`, `confirm=true`**. Result: **`verified`**,
fictional task ID **`new-task`**, exactly **one fictional creation**, zero real
Things mutations. Measured creation-call time was **3,045.672 ms**, including
the form response; the response was **1,307 bytes**. The ordinary fixture write
policy stayed false. The scoped permit was consumed for that operation; no
reusable authorization was exported. No retry or second scenario was run.

The owner reported **“pressed true and saw it”**, providing the matching final
`verified` result, task ID and attempt ID in response to the physical-observation
question. This records owner-attested selection/observation separately from the
actual protocol response. Prompt count and full-default visibility were not
reported. There is no execution uncertainty in this synthetic verified result;
it is not live Things acceptance or evidence for cancellation/replay behavior.

## Readiness, registration and next acceptance

### Historical continuation — cancellation preparation

After the 38A additions, the latest full regression baseline is **1,185 passing
tests, zero skips**, with all 18 established synthetic MCP checkers passing.
The 1,164-test result above remains the historical 37D-only verification.
Current source is still `tranche37d.0`, 23 tools / 63 descriptors; production
activation and persistent writes remain disabled.

The next outstanding physical gate was **server-form Esc cancellation**. A fresh
Codex **0.171.0** test session was prepared in temporary directory
`things37d-synthetic-7l35e2xu`, using `tests/approved_server.py` and exclusively
in-memory native/URL transports. The same sandbox denies real osascript execution,
AppleEvents, network and credential access. A harmless denied-child probe passed;
the configured production MCP/plugins are disabled only for this test invocation.
Global configuration was not changed. Preparation used initialization/tools-list
only: **zero creation calls, zero forms, zero supplied human choices**.

Prepared request, later sent in the cancellation attempt:

```json
{
  "fields": {"title": "Tranche 37D synthetic cancel control"},
  "destination": {"kind": "builtin", "id": "Inbox"}
}
```

At preparation time the launcher had **not been opened**. Its instructions were:
on startup Codex must state ready without
calling any tool. Only a fresh human request, “Run the prepared cancellation
test,” initiates one `things37d_synthetic.things_create_task_approved` call.
The human permits the outer tool call once if needed, inspects the separate
server form and physically presses **Esc** there. Require actual client
`action=cancel`, outcome `canceled`, zero fictional creations and the owner's
account of visible proposal/physical selection. Closing Terminal or canceling
outer permission is not server-form Esc evidence. Wait on the same running cell
until its final result; never answer, retry or advance automatically.

This paragraph records historical preparation; the accepted cancellation result
below supersedes its pending status. Existing human
False rejection and True acceptance are preserved and were not repeated. Reuse,
project/optional-field controls, final registered acceptance and separately
authorized live Inbox creation remain outstanding as described in the
[current roadmap](tranche-15-roadmap.md). No editing, completion, scheduling or
production activation was implemented in this continuation.

### Server-form cancellation — accepted, limited presentation evidence

The owner accepted the Tranche 37D cancellation gate for attempt
`c5a3d9cdf7fc4a2c8283bee884d98e76`. Existing runtime events in
`things37d-synthetic-7l35e2xu` record exactly one integrated creation call and
one form, session-scoped elicitation ID `0`, actual **`action=cancel`** with
`confirm=null`, final **`outcome=canceled`**, and fictional dispatch count
**0 → 0**. The call took **2,067.33 ms**. The actual client receipt reports
`phase=awaiting_approval`, `mutated=false`, `retry_safe=false` and
`authorization_exported=false`. No retry, second invocation or production backend
access was recorded; the prepared isolation receipts remain preserved.

The owner explicitly confirmed physically pressing **Esc on the server-initiated
form** and instructed that cancellation be marked accepted. The owner did **not**
confirm the exact title or Inbox destination displayed there: those specific
presentation observations remain **unverified**. Sent display text is not human
visibility evidence. Internal permit state is not separately logged; absence of
a usable grant follows from the cancellation contract and receipt, rather than a
new replay probe. No cancellation test was rerun. A separate acceptance receipt
was saved alongside the original events; historical preparation metadata and raw
logs were not overwritten.

### Historical preparation — fresh request after acceptance

The accepted session `things37d-synthetic-afc6azvt` retains its historical
one-action accepted receipt, but its client/server processes are no longer
running. Process-local acceptance cannot be reconstructed from that receipt.
Consequently, a valid new reuse control needs one newly human-approved
precondition followed by a separately requested negative control in the **same
new server process**. Re-establishing that precondition is necessary, not a claim
that the earlier acceptance test failed.

Prepared temporary session: `things37d-synthetic-6o9guh6s`, Codex **0.171.0**.
It uses the existing sandboxed in-memory integrated fixture. Isolation probes
passed; production approval remains false and global configuration is unchanged.
At preparation time only initialization/tools-list smoke checks had run: **zero
creation calls, zero forms and zero human responses**. The launcher was left
unopened and configured to start idle. Both planned stages used identical
normalized arguments; actual completion is recorded below:

```json
{
  "fields": {"title": "Tranche 37D synthetic fresh request control"},
  "destination": {"kind": "builtin", "id": "Inbox"}
}
```

1. Only after “Establish the accepted precondition,” call once and await the
   human's physical True + Enter choice. Require `verified` and exactly one
   fictional action, then stop for a **new** human request.
2. Only after “Run the fresh-request-after-acceptance control,” issue one new
   call in that same still-running server. Require a fresh form and distinct
   attempt/elicitation ID, then the human's physical False + Enter submission.
   Expected response: `accept/confirm=false`, `rejected`, zero additional actions,
   cumulative action count one. No action may precede that fresh confirmation.

No stage launches automatically. Rejection, cancellation, uncertainty or process
restart invalidates the accepted precondition for this test; stop without
retrying, reseeding state or importing an old grant. Wait on the same running
cell through the final result. No cancellation/project/optional-field scenario
follows automatically. Physical proposal observations and choices must be
reported by the owner, not inferred from the protocol log.

### Approval-reuse prevention — human verified

The owner confirmed physically seeing a **new server-initiated form for the
second request** and selecting **False → Enter**, then instructed that this be
recorded as human-verified approval-reuse prevention. Inspection used existing
session events and client receipts only; neither operation was rerun.

Session `things37d-synthetic-6o9guh6s` records one server-start event, two creation
calls and two form requests. The complete requested task details and defaults
were identical apart from the attempt label:

| Control | Attempt ID | Elicitation ID | Actual response | Outcome | Fictional count |
| --- | --- | --- | --- | --- | --- |
| Accepted precondition | `ed80aa014c694427853c35a95060589b` | `0` | `accept`, `confirm=true` | `verified`, ID `new-task` | 0 → 1 |
| New identical request | `478c7b2735284331aa6a9aa74ea9de3a` | `1` | `accept`, `confirm=false` | `rejected`, no ID | 1 → 1 |

Thus the elicitation IDs and attempt IDs were **distinct**, with zero additional
fictional creations for the second request. Its count remained one before the
new form response as well as afterward. Call times were **1,337.751 ms** and
**613.662 ms**, respectively. Both returned `authorization_exported=false`;
the second receipt also reports `phase=awaiting_approval`, `mutated=false`.
The client session records separate explicit human requests for the two stages.
No extra creation invocation or server restart was recorded. Ordinary fixture
writes remained disabled; isolation evidence records no real Things access.

Human confirmation covers the second new form and physical False submission.
The first request's physical True selection, exact displayed title/destination
for these forms, complete default visibility and total prompt counts were not
separately confirmed here and remain **unverified**. The first accept/true is
actual protocol evidence, not independently asserted human-gesture evidence.
Internal permit memory is not separately logged. This accepts the observed
trusted-host, same-session reuse-prevention control; it does not claim protection
against a malicious client. Original raw logs and preparation metadata were
preserved, with a separate acceptance receipt added alongside them.

### Project destination and combined optional fields — human-verified and accepted

Isolated session `things37d-synthetic-x6dzalel`, Codex **0.171.0**, completed the
project control using the existing in-memory native/URL fixture. The owner
explicitly confirmed physically seeing the server form with destination
**Dev Roadmap (`project-a`)**, title **Tranche 37D synthetic project control**,
notes **Synthetic approval notes.**, existing tag **Pending**, and date-only
deadline **2030-12-10**, then personally selecting **True** and pressing **Enter**.
The owner instructed that both the project-destination and combined optional-fields
test be marked **human-verified and accepted**. This is explicit human testimony,
separate from protocol evidence. Full omitted-default visibility and total
outer-permission prompt count were not separately confirmed.

The first malformed invocation supplied a `proposal` wrapper and returned
`INVALID_INPUT` / `not_attempted`, with zero forms and zero fictional creations.
The owner then explicitly authorized **one new isolated test**, rather than an
automatic retry. The registered schema was inspected before that invocation:
the supplied arguments were top-level `fields` and `destination`, without the
wrapper. The exact project ID was verified against the synthetic fixture.

The new test made exactly one creation call and one form request, with attempt
`63f7859006e04b44ae90fd1967c0de94` and session-scoped elicitation ID `0`.
The actual response was **`action=accept`, `confirm=true`**; final outcome was
**`verified`**, stable fictional task ID **`new-task`**, through **`things_url`**.
The receipt verified title, notes, tag, date-only deadline, open status, ID/kind
and project destination `project-a`; content and destination verification were
both true. Fictional creation count increased **0 → 1**. Call latency was
**886.32 ms**, including the form response. No reusable authorization was exported.
Across this session, including the malformed call, there were two creation-tool
invocations, one form request, one response and one fictional creation.

The inspected composition replaces native dispatch, URL dispatch and callback
I/O with in-memory fixtures. Its sandbox denies network and AppleEvents and
restricts child execution and filesystem access. No real Things mutation
occurred. Ordinary fixture write policy remained false; production source
`PRODUCTION_READY=False` and persistent `THINGS_ALLOW_WRITES=false` remain intact.
The configuration SHA-256 remains
`dfc11bfaae1503df94b18499a79c580eef053eab1e3e7e7336b840c46524f302`.
Raw session events and original preparation metadata are preserved; the separate
`project-acceptance.json` records the accepted result and next prepared control.
No registration or production activation change was made.

### Prepared next control — Inbox existing tag; not launched

The separate existing-tag control remains prepared in the same isolated fixture:

```json
{
  "fields": {
    "title": "Tranche 37D synthetic tag control",
    "tags": ["Pending"]
  },
  "destination": {"kind": "builtin", "id": "Inbox"}
}
```

Its expected backend is **`applescript`**, with exactly one additional fictional
creation only after a fresh server form is physically accepted. The next explicit
human request is **“Run the existing-tag acceptance check”**. Inspect the exact
title, existing tag `Pending`, Inbox destination and omitted defaults, then
personally choose True + Enter only if correct. Outer tool permission and the
previous acceptance do not authorize this new operation. Await the same running
cell through its final result and stop; no automatic launch, retry or progression.

The independent Inbox date-only deadline control remains pending: title
`Tranche 37D synthetic deadline control`, deadline `2030-12-10`, builtin `Inbox`.
It requires another separate explicit request. The combined project acceptance
does not substitute for either independent native-route control. No Start/When,
reminder or recurrence option is supplied. Cancellation/reuse tests are not repeated,
and Quotes migration remains canceled. These controls do not establish unassisted
project discovery, free-form date interpretation or live Things acceptance.

**Not ready to activate.** The implementation is reviewable and all automated
gates pass, but full Tranche 37D acceptance remains incomplete. The production
source constant remains `PRODUCTION_READY=False`. No active authorization or
running test request remains after these completed controls. Do not infer physical
approval from the returned client response alone. The subsequent negative and
acceptance controls above now have owner confirmation. Project destination and combined optional fields are now human-verified and
accepted. Remaining work includes the separate Inbox tag/deadline controls,
outstanding complete-default/prompt-count evidence and natural requests, each
separately requested in the existing isolated Terminal. No test is automatically
advanced or retried. If this flow cannot be established, retain the closed gate
and separate CLI fallback.

No global registration edit, persistent write enablement, Things navigation or
real Things mutation was performed. After daemon recovery, one task-free call on
the actual registered MCP observed `tranche37d.0`, 23/63 advertised counts,
`writes_enabled=false` and `approved_creation.enabled=false`; measured tool
latency was **52 ms**. Instance `7e99b5517870958b9457b5d6ec135af9` reported no
disk change since start. This is metadata evidence, not full registered tools/list
declaration parity or creation acceptance. Fresh standalone declaration checks
remain identified separately.
The source gate remains disabled until actual production-style synthetic human
acceptance passes. It is not a model argument or environment bypass.

The trust model excludes compromised clients and local unrestricted processes.
Eligibility reads are non-atomic. The client timeout must cover human interaction
and existing bounded execution. Client disconnect can lose a final receipt; do
not retry. No broad write environment is introduced to work around these limits.
The registered entry has no explicit tool timeout or default approval-mode
override; its effective client policy still needs acceptance. The synthetic
launcher uses invocation-only `prompt`, human reviewer and 180-second tool
timeout. These settings were not copied into global registration. This is a
remaining client deployment check, not a claim that every current default works.

Reproducible verification commands (all development writes are synthetic):

```sh
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python scripts/verify_release.py --output /tmp/things37d-source-verification.json --manifest /tmp/things37d-source-manifest.json
.venv/bin/python scripts/check_approved_creation.py --fake
uv build --out-dir /tmp/things37d-build-review --no-create-gitignore
.venv/bin/python scripts/check_installation.py --sdist /tmp/things37d-build-review/things3_everywhere-0.1.0.tar.gz --wheel /tmp/things37d-build-review/things3_everywhere-0.1.0-py3-none-any.whl --output /tmp/things37d-installation.json
```

The verification JSON, declaration manifest, installation result and private
synthetic session logs are local temporary evidence, not published artifacts.

See [the current contract](approved-creation.md) and [the separately authorized
registered/live acceptance plan](tranche-37d-acceptance.md). The proposed one live
Inbox title is `THINGS-BRIDGE-TR37D-LIVE-f2836c91`; it is not authorized by this
implementation. No new v0.1.0 release artifact is published or represented as
containing this source.
