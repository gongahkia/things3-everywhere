# Tranche 37: future acceptance, currently blocked

No live creation, registration change, biometric enrollment or Things navigation
is authorized by this document or by Tranches 1–36. The current implementation
has no trustworthy integrated approval provider. Stop at the read-only fallback.

## Prerequisites before proposing a live write

1. Establish an enforceable approval boundary. Verify installed-client support,
   exact normalized presentation, human acceptance, rejection, cancellation,
   timeout, and no inherited/remembered/automatic approval. An ordinary form
   acceptance is insufficient.
2. Implement and verify the lifecycle and proposed 120-second grant expiry in
   [the contract](per-write-approval.md). Exercise changes to every approved
   field, replay, stale preflight, concurrent consumption, restart, cross-client
   and cross-session use, child environment, unavailable UI and late callbacks.
3. Run source checks and the entire synthetic regression workflow. Confirm actual
   schema/tool/descriptor inventory, declarations, private receipts and at-most-one
   dispatch. No live backend in approval tests.
4. Obtain separate authorization for fresh registered-client acceptance. Reconnect
   without changing persistent `THINGS_ALLOW_WRITES=false`. Verify exact source
   provenance, declarations and ordinary read-only behavior. A new standalone
   checker process is not that registered connection.
5. On that client, use a synthetic backend that cannot reach Things to demonstrate
   actual human rejection and acceptance with exact request binding. Test
   persistent/automatic client policies and require rejection when the human
   per-write policy cannot be enforced. No shell or UI automation may supply
   the purported human approval.

## Separately proposed live control after prerequisites pass

Proposed exact task: `THINGS-BRIDGE-TR37-LIVE-6e93b762` in **Inbox**, no notes,
tags, deadline, scheduling or reminders, with open status. Before proposing it,
perform a read-only duplicate-title check; an existing match stops acceptance
rather than reusing identity or silently choosing another title.

Present that normalized request in the trusted interface and obtain fresh
human approval for this single creation. No prior conversational or historical
approval counts. First demonstrate rejection without mutation, then obtain
separate approval for the one live dispatch. There must be no ambient write-enabled
process. Execute once using the existing backend and shared lock. Do not execute
any part of this paragraph during Tranche 37.

Require agreement between production verification and an independent exact-ID
reader on ID, exact title, empty notes/tags, missing deadline, open status and
Inbox membership. Independent reads of this synthetic task's notes require the
separate live authorization; no unrelated notes are needed. On unknown or accepted
but unverified results, stop, preserve private evidence and report uncertainty.
No retry, fallback, replacement, repair, move or deletion.

Success establishes only this approved Inbox combination. Other combinations
keep their separate acceptance evidence. Any later manual cleanup is outside
this plan.
