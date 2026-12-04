# Per-write approval: historical Tranche 37 boundary

This document records the earlier Tranche 37 conclusion. See the
[Tranche 37D contract](approved-creation.md) for the subsequent trusted-host
elicitation design and its production activation status.

Tranche 37 does **not** enable integrated approved creation. A trusted
authorization boundary has not been established for external Things MCP tools
in installed Codex CLI **0.170.0**. The safe fallback is the existing separate,
human-run [CLI procedure](manual-write-test.md). Registered MCP remains read-only.
Conversational approval, a Boolean argument, an elicitation response, or merely
receiving an execute call is not server-verifiable human authorization.

## Requesting creation today

Ask naturally, for example, “Preview adding Buy milk to my Things Inbox.” Codex
can call `things_create_task` with `fields.title`, omitting destination. Inbox
needs no collection discovery. Review the normalized request, defaults,
destination, backend and blockers. A project or Area needs its exact discovered
typed ID. Resolve ambiguous names before preparation.

There is no integrated confirmation UI in this implementation. Saying “approve”
in chat does not unlock execution. Without a separate deliberately authorized
CLI process, execute returns `READ_ONLY`. Declining means stop; there is no queued
write. The existing CLI procedure is a human operational boundary, **not** a
cryptographic per-request authorization mechanism. `THINGS_ALLOW_WRITES=true`
still grants process-wide legacy eligibility, so never put it in registration or
treat it as implementing Option A.

## Installed-client evidence

The [official MCP guide](https://learn.chatgpt.com/docs/extend/mcp) documents
`auto`, `prompt`, `writes`, and `approve`, including per-tool overrides. The
[security guide](https://learn.chatgpt.com/docs/agent-approvals-security) describes
annotation-driven prompting and automatic review. These are client policy
controls, not an authorization grant to this server.

`scripts/check_codex_approvals.py --synthetic-client` launches the actual installed
Codex app-server, disables configured external servers/plugins for that process,
and creates an ephemeral thread with only a harmless MCP fixture. It performs no
model turns, Things reads, credential enrollment, UI navigation or configuration
writes. It checks inventory before calling the fixture. Run with
`--approval-mode auto|prompt|writes|approve` to check each configuration.

Observed on 0.170.0:

- External MCP advertised form and URL elicitation, without device verification.
- `mcpServer/tool/call` forwarded name, arguments and `_meta` containing thread ID
  and progress token. No human identity, request signature, approval expiry or
  one-use human grant appeared.
- Even under `prompt`, this direct app-server RPC reached the synthetic tool.
  This tests the direct RPC path, not whether the model-facing TUI skips prompts.
- Scripted form `accept`, `decline` and `cancel` reached the fixture. The harness
  itself supplied `accept`; this was not human approval. The fixture granted no
  authorization and has no Things imports or mutation backend.

The generated installed schema contains `requiredHumanApproval` and
`openai/userVerification`. Their presence does not enable either for this
external MCP. The [Codex app-server documentation](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#user-verification-experimental)
limits device-verification advertisement to its host-owned plugin service.
The managed human-command checkpoint is a separate shell-command boundary;
using it requires a different trusted deployment, not a model argument.

Actual TUI presentation, remembered/session choices, automatic-review decisions
and human cancellation were **not tested interactively**. The transport probe
does not establish their UI behavior. None is accepted as server authorization.
A client claiming `prompt`, persistence disabled, or user review is insufficient.

## Local macOS confirmation investigation

[NSAlert](https://developer.apple.com/documentation/appkit/nsalert/runmodal())
returns a modal response, without attesting who produced the interaction.
[Inference] A plain dialog or terminal input is not a reliable human boundary
against a caller with UI automation or PTY access. A helper's stdout Boolean is
also forgeable if the caller controls its code or launch path. No production
dialog, TTY helper, shell interface or ambient permission toggle was added.

[LocalAuthentication](https://developer.apple.com/documentation/localauthentication/lacontext)
and [Secure Enclave keys](https://developer.apple.com/documentation/security/protecting-keys-with-the-secure-enclave)
offer stronger ingredients. They do not by themselves establish this server's
trust in an exact displayed request. A possible signed helper needs protected
code identity, trusted key enrollment, request-to-display binding, fresh user
presence, no cached authentication reuse, and independently validated proofs.
I cannot verify this deployment here. No key was enrolled, authentication prompt
opened, credential changed, daemon installed, or dependency introduced. This does
not claim that a secure native implementation is universally impossible.

## Required future contract; not implemented

First demonstrate a trustworthy verifier outside the model's ordinary arguments.
Then implement this lifecycle:

`proposed → validated → awaiting_approval → approved → dispatching → verified`

Validation failure stops before prompting. Other terminal outcomes must be
`rejected`, `canceled`, `expired`, `invalidated`, `unknown_execution`, and
`accepted_but_unverified`. Missing or failed confirmation must reject before
dispatch. Rejection, cancellation and timeout leave no queued mutation. Changed
requests need fresh approval.

Proposed binding: canonical normalized operation, title, supplied notes, tags and
date-only deadline; explicit defaults; exact typed destination ID and resolved
name; process/session identity; fresh nonce and monotonic deadline. Proposed
expiry: **120 seconds**, never renewed. This is a future specification, not a
current authorization TTL. Expose no reusable approval capability in tool
responses; do not persist task contents unnecessarily.

Consume authorization atomically under the shared write lock before the one
dispatch. Revalidate eligibility and exact approved presentation before consuming;
detectable stale preflight invalidates it. Reject cross-request, cross-client,
cross-session and cross-process replay. Restart loses pending grants. At most one
dispatch per consumed request is the target; global exactly-once execution across
crashes is not promised. Never retry an unknown dispatch, replace, repair, move,
delete, compensate or recover an ID by matching its title.

Reuse native Inbox AppleScript and existing official project/Area URL creation,
their correlated callback, bounded timeout, private evidence and exact returned-ID
content/placement verification. Add no other Things mutation backend. Verified
creation means supported properties and placement passed readback. An acknowledged
ID with failed readback remains accepted but unverified; preserve the ID privately.
No acknowledgment after dispatch remains unknown. Existing production uncertainty
contracts remain [destination creation](destination-creation.md).

Initial scope stays Inbox/project title, optional notes, existing tags, optional
date-only deadline, and title-only direct-Area creation. Area optional fields,
scheduling, recurrence, reminders, organizational and existing-task mutations gain
no permission. `RECURRENCE_UNSAFE`, `SCHEDULING_UNVERIFIED` and all combination
blockers remain independent of eventual approval.

## Verification and acceptance

The [Tranche 37 report](tranche-37-report.md) separates tested read-only rejection
from unimplemented lifecycle properties. The [future acceptance plan](tranche-37-acceptance.md)
is blocked until a trusted integration exists. Old v0.1.0 archives contain no
Tranche 37 approval feature. Source contract remains `tranche36.0`, 22 public
tools and 60 descriptors; no approval argument or tool was added.
