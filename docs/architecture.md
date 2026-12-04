# Target architecture

The immediate product is the [local Things MCP over stdio](tranche-15-roadmap.md#active-roadmap--local-things-mcp-2026-12-04).
The distributed architecture below remains the long-term deployment target. Its
further integration follows local native acceptance.

Things3Everywhere keeps Python and the current bridge. The planned deployment is one modular Python service on a conventional Linux VPS, with a lightweight Mac agent. Remote MCP clients need neither Things nor macOS. The Mac connects outbound over an authenticated channel and exposes no public listener. An enrolled iPhone Shortcut can independently send read-only observations directly to the VPS over HTTPS while the Mac is offline.

Native Things is the sole authoritative task store. The VPS read replica publishes observations, including newer evidence from the iPhone where available, and can serve stale observations labelled with their age, coverage and conflicts during a multi-day Mac outage. The VPS can accept deferred commands during that outage. The Mac remains the primary native mutation executor and the only executor planned here. Queue acceptance, native dispatch, acknowledgment, exact-ID local verification and replica visibility are separate outcomes. Preserve uncertain outcomes and recovery IDs. Never blindly replay a possibly dispatched mutation.

## Component boundaries

- The portable domain layer owns typed IDs, field validation, query projections and outcome contracts.
- The Mac layer owns Automation and app discovery, destination-specific AppleScript and Things URL execution, correlated local callbacks, native safety checks and exact-ID verification.
- The optional read-only SQLite observer will supply scoped structural and recurrence evidence first and bounded bulk extraction later. It never writes the app database, executes a mutation or grants authority.
- The VPS coordinator owns producer enrollment, authenticated client and agent sessions, coherent replica publication, freshness, and a durable journal of intents and receipts.
- The iPhone Shortcut produces bounded read-only observations from the supported Things **Find Items** action. Each phone has a scoped, revocable ingestion credential bound to its library, source and active epoch, including when replaying a receipt. The first exporter uses a manual file outbox, with one active run at a time. MCP reads, journal access, command execution, device enrollment and epoch changes require separate authorization. [Manual iPhone export](iphone-observation-export.md)

## Observation and reconciliation rules

- **Identity.** A replica entity has a source-independent key comprising the Things library, entity kind and stable entity ID. Each producer supplies an exact typed native ID in its own namespace. Until controlled native reads establish equivalence, retain the source-qualified IDs as separate observations. Map confirmed aliases to the same entity key. Equal raw IDs alone and matching titles never establish identity. Use the same rules for parent links and preserve unresolved references.
- **Ingestion.** Use one versioned envelope with an enrolled producer, a server-authorized source epoch, a monotonically increasing generation sequence within that epoch, declared query scope and completeness, typed entities and field observations. Start a new epoch through authorized enrollment or recovery and retire the previous epoch. The idempotency key comprises library, producer, epoch and sequence. An exact canonical payload replay within the retained ledger returns its prior disposition without publishing again. A reused key with different content is an integrity conflict. Lower sequences and retired epochs cannot roll back publication. A sequence gap can advance only through a self-contained observation for its declared scope. Dependent changes wait for their prerequisites or a fresh scoped snapshot.
- **Publication.** Commit the accepted generation, its receipt, provenance, conflict records, any source watermark advance and the visible replica checkpoint atomically. Readers see a committed checkpoint. A failed publication cannot advance the watermark or produce a successful receipt.
- **Field evidence.** Record the source, epoch, generation, query coverage and field semantics of each observation. Distinguish an observed value or explicit null, an omitted or unrequested field, an unavailable or unsupported field, and an incomplete scope. Keep last-known richer data with its original provenance and age if a later producer omits it. Keep recurrence unknown when the necessary evidence is unavailable or ambiguous. Missing recurrence data cannot establish non-recurrence.
- **Conflict and freshness.** Source sequence orders observations from that source only. Record when the VPS received evidence for diagnostics, and label freshness conservatively when capture age is unknown. Upload timestamps, receipt order, assumed Mac priority and unverified native modification times cannot decide which source is correct. Compatible equal values can share provenance. Preserve incompatible current values and surface the conflict until comparable native evidence or controlled reconciliation resolves it. A reconnecting Mac snapshot cannot supersede iPhone evidence by arrival order. For current fields with insufficient evidence, reads can expose the conflict and a clearly labelled last uncontested value when one exists.
- **Coverage and absence.** Record the filters, limit, returned count and reasons for incomplete coverage. The Things Shortcut **Find Items** action returns at most 500 items. Hitting either the requested limit or the vendor cap makes coverage incomplete. A below-limit result covers at most its verified query scope. Never infer deletion from an incomplete Shortcut query. Require explicit native deletion evidence or a separately verified, authoritative absence rule before removing a replica entity. [Things Shortcuts technical guide](https://culturedcode.com/things/support/articles/9596775/)

## Mac reconnect and command recovery

Resume from the last committed observation checkpoint and reconcile pending journal entries before draining deferred commands. Resolve or retain conflicts in command-relevant fields, using current exact-ID native reads and the existing safety gates. Revalidate authorization, intent expiry, expected state, current placement and recurrence evidence as the operation requires. Hold commands for review when evidence is insufficient or the intent no longer applies. An observation credential or a fresh phone result cannot authorize a mutation. Any command that may already have dispatched remains uncertain until reconciled, even after an agent restart.

## Sequence and readiness

1. Establish offline test portability and consolidate duplicated creation expectations.
2. Define portable observation and recurrence evidence contracts, then exercise synthetic multi-source ingestion and durable command recovery.
3. Validate authenticated VPS and agent transport with fake backends. Exercise coherent replica publication and recovery across multi-day disconnection.
4. Exercise a bounded manual iPhone export. Use controlled native data to establish cross-device ID mappings, field semantics, scope and version compatibility.
5. Validate narrow read-only Mac observations with disposable native controls. Establish exact task and parent recurrence evidence before considering recurrence creation. Enable new native capabilities only after app-version controls verify the specific operation, affected ID, structure and relevant preserved fields. Keep private Things Cloud as separate research.

The implementation gates and manual Shortcut outline are in the [M4 and M5 experimental tranches](observation-tranches.md).
