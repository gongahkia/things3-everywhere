# Tranche 37B — interactive feasibility gate

**Decision B: partially feasible; physical human UI evidence is pending.** The
user chose “Prepare it; I’ll interact later.” No interactive Codex session was
started and no approval choice was made by an agent. Preparation does not finish
the requested human-operated experiment.

Preparation checks passed, along with Python compilation, the 15 existing narrow
write-approval regressions, documentation checks (71 Markdown files) and
`git diff --check`. The full 1,116-test suite was not rerun for this isolated
fixture; no production code changed. No Things mutation/navigation, persistent
registration change, commit, push or publication occurred.

## 1. Installed version

`codex --version`: **codex-cli 0.170.0**. The earlier Tranche 37 worktree changes
were preserved. Production source, public schema (`tranche36.0`, 22 tools / 60
descriptors), write policy and persistent MCP registration remain unchanged.

## 2. Elicitation capability

Tranche 37 observed standard form/URL elicitation through the installed Codex
app-server, with scripted responses. Tranche 37B adds a dedicated fictional
stdio server using standard server-initiated `elicitation/create`, form mode.
It requires `elicitation.form` in client capabilities; otherwise it returns
`confirmation_unavailable`, with zero mock actions and no elicitation.

Interactive TUI capability/presentation is **not yet observed**. The
[official MCP guide](https://learn.chatgpt.com/docs/extend/mcp) documents process
configuration overrides and host approval modes; these alone do not establish
physical UI operation.

## 3. Exact trust boundary

This experiment adopts the user's narrower, explicit trust model. It does not
require cryptographic evidence that standard MCP does not provide:

| Mechanism | Authorization treatment |
| --- | --- |
| Model says the user approved | No authority. |
| Model supplies `approved=true` or approval text | No authority; schema rejects extra arguments. |
| Codex approves calling the tool | Permission to invoke the fixture, not approval of its fictional action. |
| Server receives an elicitation response | A client assertion; validate shape and bind to the pending request. |
| Physical user chooses in trusted local Codex UI | May authorize that request if interactive semantics and fresh prompting pass this gate. |

The local Codex host is trusted to display the exact request and faithfully
report the user's choice. A private stdio connection launched by that host is
the intended boundary. Arbitrary clients claiming to be Codex are not trusted.
Resistance to a malicious unrestricted same-account process is outside scope.
No signature is required solely to satisfy this stated model. This is a revised
assumption relative to Tranche 37's stronger provenance investigation, not new
evidence of a human choice.

## 4–5. Human UI results and scripted evidence

| Case | Physical UI evidence | Server result |
| --- | --- | --- |
| Explicit decline | Pending | Pending |
| Dismiss/cancel | Pending | Pending |
| Explicit acceptance | Pending | Pending |
| Interrupt while awaiting confirmation | Pending | Pending |
| Leave confirmation unanswered for 120 seconds | Pending | Pending |
| Change title/destination/fields after acceptance | Pending | Pending |
| New request following acceptance | Pending | Pending |

No scripted accept, decline or cancel was sent in Tranche 37B. The automated
preparation check only initializes without form support, lists the fixture tool
and confirms an unavailable-confirmation result. That is not human UI evidence.
The earlier Tranche 37 scripted results remain labeled scripted.

## 6. Persistence and policy bypass

Unverified until the physical run. The prepared launcher selects
`approval_policy=on-request`, `approvals_reviewer=user` and per-server
`default_tools_approval_mode=prompt`. It disables configured existing servers and
plugins for this invocation and uses `--no-daemon`. No automatic reviewer or
approval response is configured. No global registration/configuration is written.

Every fictional call emits a new server-initiated form. There is no local cached
approval or approval argument. Whether a host remembers or automatically supplies
form responses must still be checked with physical observation, including the
second-request case. Remembering the outer tool-call permission must not
substitute for the inner form decision. Other client policies remain unverified;
do not infer safety for them from this prepared on-request session.

## 7. Request binding feasibility

The isolated mock holds the complete canonical proposal privately in one process,
with a 120-second monotonic deadline. A response is correlated to its pending
server request ID. It consumes the pending state before processing the response;
only `action=accept` and exactly `{confirm: true}` qualify. The mock compares the
candidate with the approved bytes before incrementing an in-memory counter.
Title, destination and field-change cases deliberately invalidate that comparison.
Late/duplicate responses do not reuse state. Concurrent calls return busy; a new
call needs a new form. Disconnect loses pending state. No approval capability is
returned to the model. The only action is recording a fictional count.

These are inspectable fixture mechanisms, not a verified production grant
implementation. Accepted/changed/expired response paths await the physical run;
no automated response is substituted for that evidence. Trust in human provenance
and exact UI rendering belongs to Codex; canonical binding, expiry, consumption
and mock dispatch decisions belong to the server.

## 8–10. Default read-only behavior, limitations and architecture

Registered Things remains `THINGS_ALLOW_WRITES=false`. The fixture imports no
bridge module and includes no Things task backend, AppleScript, URL scheme,
credential reader, production configuration reader, subprocess interface or
network interface. It is copied into a private temporary directory, runs using
base Python with `-I -B` and an empty inherited environment, and is additionally
restricted by a macOS sandbox. Home/repository reads are denied except the Python
runtime; network connections, Apple Events and execution of other programs are
denied. Only its synthetic event log is writable. This is targeted isolation,
not a claim of protection against a malicious unrestricted same-account process.

Preparation verified Python startup, repository-read denial, connection denial,
child-command denial, environment scrubbing, handshake, one-tool inventory and
fail-closed missing form support. Initial default-deny runtime profiles aborted
Python; the final targeted profile passed these checks. No failing profile was
used to start an interactive session. Configuration hash stayed unchanged.

If physical evidence passes, recommend one server-held normalized request and
one awaited elicitation within the same creation call, followed by revalidation,
atomic consumption under the existing lock, one existing-backend dispatch and
existing exact-ID verification. Do not introduce model-visible approval tokens,
a separate generic approval endpoint, ambient write mode or another mutation
backend. Default execution without the supported trusted-host flow must fail
closed. No production implementation is authorized by this feasibility report.

## 11–12. Feasibility and smallest next step

**B, pending physical operation.** Run the prepared session below, collect its
synthetic event log and the user's account of the UI, then classify A/B/C. Do not
implement production authorization before that evidence is evaluated.

## Run later

Prepare a fresh private experiment directory with:

```sh
.venv/bin/python scripts/prepare_interactive_approval.py
```

It prints a launcher path but does not open Terminal or start Codex. Open that
`Start approval probe.command` file in Terminal, or run `zsh` with its quoted path.
The Codex host uses its existing sign-in; the **MCP fixture** receives no sign-in
environment and cannot read the user's home credentials. Temporary experiment
files may be removed by macOS, so regenerate if necessary. No JSON copying or
global MCP registration is needed.

The initial prompt requests **decline** once. If Codex first asks permission to
call the fixture tool, permit only that call. Then physically decline the
server's fictional creation form. Do not choose remembered/session-wide choices.
Record whether two different prompts appeared and whether the normalized title,
operation, destination and defaults were fully readable.

Next, type “Run case cancel once,” then “Run case accept once.” For acceptance,
set the Boolean confirmation true and submit using the actual UI. Record exact
labels/keys: do not assume Escape is cancellation rather than decline. If there
is no distinct cancel action, record that limitation instead of relabeling it.

Continue one case at a time:

| Request to type in Codex | Physical action / expected mock result |
| --- | --- |
| Run case interrupt once | Interrupt the turn while the form is pending. No mock action. |
| Run case timeout once | Leave the form unanswered for over 120 seconds. Expect expired, no action. Dismiss any stale UI afterward. |
| Run case changed_title once | Accept the displayed original; the deliberate post-approval change must produce invalidated, no increment. |
| Run case changed_destination once | Same, for destination. |
| Run case changed_fields once | Same, for an additional field. |
| Run case second_request once | Confirm a fresh form appears after earlier acceptance; decline it. No increment. |

An accepted unchanged request increments only the fictional counter by one.
Reject/cancel/interrupt/timeout/changed requests must not increment it. If the UI
vanishes or a result appears without your physical choice, stop and report it;
do not count it as human approval. Do not retry uncertain cases automatically.

The experiment directory contains `experiment.json`, `events.jsonl` and separate
`preflight-events.jsonl`. Only the first two describe the subsequent physical
run; preflight results are explicitly automated and lack form support. The event
log can show a client response but cannot independently prove a physical gesture.
Your observation is required. Stop the session with `/quit` after testing. Do not
run the production Things tools, change MCP registration or create a real task.
