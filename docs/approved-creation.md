# Individually approved task creation

Source contains `things_create_task_approved`, a narrow task-only MCP flow. The
production activation gate remains closed until production-style synthetic
interactive acceptance passes. Persistent registration remains
`THINGS_ALLOW_WRITES=false`. Deployment and live acceptance are separate from
implementation; old v0.1.0 archives do not contain this feature.

## Natural requests and confirmation

Use this tool when `things_server_info` reports `approved_creation.enabled=true`,
which needs an Interactive connection to a client that supports forms. A
read-only connection refuses it. For the approval window that works in every
client, see [Touch ID approval](permissions.md#touch-id-approval).

For “Add Buy milk to my Things Inbox”, the intended selection in an enabled
session is one `things_create_task_approved` call. Inbox is the omitted destination, requiring no
project discovery. For a project, Codex resolves its exact existing typed ID;
ambiguous names require clarification. The server validates existing tags.
Preview remains available through unchanged `things_create_task` contracts.

The server displays **Create a Things task**, its unique attempt label, exact
supplied title/notes/tags/deadline, resolved destination name/kind/ID and explicit
omitted defaults. This is a separate form from Codex's tool-call permission.
Confirming creates **one real task** when using the production backend.

- **True + Enter:** `action=accept`, strict Boolean `confirm=true`; authorize only this request.
- **False + Enter:** `action=accept`, `confirm=false`; return `rejected`, no creation.
- **Esc:** return `canceled`, no creation.
- Protocol `decline` also rejects. Missing, malformed, interrupted or unavailable
  responses never authorize. No automatic retry or next creation follows rejection.

Codex must wait on the same running execution cell until the final server result.
Starting another call is another request, which needs its own form. A chat message
claiming approval, an `approved=true` argument or remembered outer tool permission
cannot authorize creation. The schema accepts only `fields` and `destination`;
it exposes no approval token, execution switch, raw URL, AppleScript or shell.

## Trust boundary

The configured local Codex host is trusted to display the complete form and
faithfully relay the human's choice. Standard MCP correlates the server request
and client response on that session. The server cannot independently authenticate
a physical gesture or detect a malicious client fabricating `accept/true`.
Client names and advertised capabilities are not identity proofs. Do not connect
this feature to an untrusted or compromised MCP client. Resistance to an
unrestricted malicious process under the same macOS account is outside scope.

Codex CLI 0.170.0 human-operated Tranche 37C evidence and the owner's confirmation
establish True/False/Enter/Esc semantics. New production-style synthetic client
evidence is tracked separately in [the report](tranche-37d-report.md). Automated
SDK responses in security tests are synthetic evidence, never human acceptance.
If a client remembers or automatically supplies the **inner** form acceptance,
it does not satisfy this deployment's human-per-request policy. Remembering an
outer tool permission does not replace the awaited inner response.

## Lifecycle and binding

`validate → preflight → display → confirm → revalidate → dispatch once → verify`

One process-local attempt is admitted at a time. Competing approval requests fail
busy rather than queue. Read operations remain available while awaiting a person.
The normalized envelope and complete preflight presentation are retained only in
memory. They bind operation, title, supplied optional fields, explicit defaults,
destination kind/ID/resolved name and the unique pending attempt.

The 120-second monotonic approval deadline starts after preparation. The complete
display is capped at 64 KiB; exceeding it rejects without truncation or dispatch.
This can exclude long escaped Unicode notes that remain legal in the legacy CLI.
No hidden or shortened notes are approved. The ordinary legacy preview limits
remain unchanged.

After acceptance, the shared write lock covers revalidation, dispatch and readback.
Changed input/presentation, disappeared tags or ineligible destinations stop before
dispatch where detectable. Native tag/destination preflights run again in the
existing backend. These observations are non-atomic; transient changes can escape
detection, and this flow does not reserve Things objects.

The private capability is bound to the exact normalized task creation, the policy
object and its worker context. It is consumed at the native dispatch sink before
the child invocation. Reuse, other fields, other destinations, other policies or
other operations are rejected. No bearer capability is returned or persisted.
Restart loses the attempt. The SDK session owns elicitation correlation; there is
no public endpoint for submitting a detached approval response or old ID.

Observed interruption before native consumption revokes the grant. If dispatch
has already consumed it, the bounded backend and verification finish without a
replacement or retry. Cancellation cannot undo an already dispatched task. A
disconnected client may not receive the final receipt; do not infer absence or
repeat creation. Global exactly-once execution across crashes is not claimed.

## Write isolation and supported scope

The ordinary `WritePolicy.enabled` remains false throughout. A scoped creation
capability is the only additional authority. It does not enable edits, completion,
movement, batch/organizational creation or another tool. Only the exact fixed
AppleScript child for that task dispatch receives the existing native write flag;
the MCP environment and readback children stay read-only. Cached URL transports
retain their original false policy, never a privileged clone.

The old separately authorized CLI creation route remains unchanged. Calling the
new tool from that CLI still fails `APPROVAL_UNAVAILABLE`, even with legacy write
opt-in; it has no supported interactive MCP session.

| Destination | Allowed supplied fields |
| --- | --- |
| Inbox, omitted or explicit | Title; optional notes, existing tags, date-only deadline |
| Exact existing project ID | Same fields, existing URL note limit |
| Exact existing Area ID | Title only |

Start/When scheduling remains `SCHEDULING_UNVERIFIED`; optional Area fields retain
their execution-combination blocker. Recurrence, reminders, existing-task edits,
completion, cancellation, automatic movement and organizational mutations receive
no authority. `RECURRENCE_UNSAFE` remains unchanged.

## Results and uncertainty

Rejected and canceled receipts are distinct, with `mutated=false`. Expired,
invalidated, unsupported-client, integration-disabled and busy requests do not
dispatch. The receipt's attempt ID is diagnostic, not reusable authorization.

Successful creation returns the exact stable task ID and existing content/placement
verification. Production Inbox AppleScript and project/Area Things URL routes,
callback correlation, bounds, private recovery IDs and no-retry rules are reused.
An acknowledged ID with failed readback remains `accepted_unverified`; no confirmed
callback or interrupted dispatch remains `unknown`. Never repair, replace, move,
delete, compensate, retry automatically or infer identity by title matching.

The host tool timeout must cover human interaction plus the existing bounded
preflight/dispatch/verification phases. A shorter timeout can cancel the request;
it never authorizes it. No native or callback timeout was increased for this
integration. Persistent client timeout changes require their own deliberate
configuration action; this tranche does not change global MCP registration.

## Diagnostics, activation and fallback

See [operations](operations.md) for the current schema. The three
`approved_create.*` descriptors describe supported destinations.
`approved_creation.enabled` reports the process's integration gate separately
from `writes_enabled`. Capability metadata grants no permission. Creation
constraints reuse `shared_contract` references to keep diagnostics within the
existing size budget; resolve the parent constraints then apply local overrides.
Legacy contracts remain equivalent after this expansion.

Unsupported clients should use preview and the separately human-operated CLI
procedure, with new explicit authorization. Never turn on persistent writes to
work around an unavailable form. The source activation constant is not an MCP
argument or environment override; it stays false until the new interactive
synthetic gate passes. See the [historical acceptance record](tranche-37d-acceptance.md).

## Verifying the gate after an upgrade

Run the two offline checks from the checkout.

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_write_approval.py --fake
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_approved_creation.py --fake
```

The first checks the disabled route alongside preview and execution refusal.
The second uses a synthetic server with the form route enabled, fabricated
task data and scripted SDK responses. It checks the supplied fields, defaults,
destination, confirmation schema and attempt ID in seven form requests. The
cases include individual Inbox tag and deadline requests, combined project
fields, a replayed response, rejected arguments, a client without forms and continued
refusal of ordinary writes. Both report the negotiated protocol and bridge
schema. They do not measure human interaction.

For a separately requested interactive check, use the isolated synthetic client
and a person at the keyboard. Preserve earlier evidence. The Inbox existing-tag
and deadline controls remain open. For each request compare the complete form,
including defaults and destination, with the intended fields. Record the
attempt, the person's choice and the fictional dispatch count. A missing,
truncated or remembered confirmation is a failed control.

Check the host's [tool timeout](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
before any activation. The documented 60-second default is shorter than the
120-second form window alone. Allow time for preflight, revalidation, dispatch
and readback as well. Keep approval disabled if the host cannot accommodate the
operation. A timed-out dispatch needs reconciliation before any new request.
