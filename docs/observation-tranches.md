# M4 and M5 experimental tranches

Use synthetic fixtures and fake native backends through M5B. The M5C native controls are deferred until a disposable Things workspace and enrolled test devices are available. Each tranche has its own gate. Passing an offline experiment leaves production capability and mutation policy unchanged.

## M4A · Pure observation and recurrence evidence contracts

- Validate and round-trip a versioned envelope, typed entity and parent references, producer epoch and generation, scope and completeness, and per-field evidence. Cover tasks, projects, headings, areas, tags and checklist entries or ordered checklist values. Represent lifecycle and relationship observations without giving unknown values native defaults. Keep the model independent of macOS, SQLite, network APIs and live reads.
- Distinguish observed values and explicit nulls from omitted, unavailable, unsupported and incomplete evidence. Reject unknown contract versions and malformed required fields without advancing ingestion state. Represent source-native identifiers separately from resolved replica identifiers.
- Exercise ordinary tasks, recurring templates, generated instances, repeating projects, their members and ambiguous cases with synthetic evidence. Require positive evidence of non-recurrence and collection context where it matters. Model fixed-calendar and completion-relative rules only when the evidence establishes them. Missing or contradictory links, unknown rules or an unverified parent preserve uncertainty. No contract result alone authorizes a write.

## M4B · Synthetic multi-source ingestion and deduplication

Build the experiment around the invariants below. Check the published values, provenance, conflicts, source watermarks and receipts after each case. Reverse delivery order across independent sources and assert equivalent conflict outcomes when the accepted generations and their evidence are the same.

| Synthetic case | Acceptance criterion |
| --- | --- |
| Two devices report identical task IDs | Verified aliases yield one typed entity with both sources' evidence. With unverified namespaces the observations remain source-qualified even when raw IDs or titles match. Another entity kind with the same raw ID remains distinct. |
| Duplicate upload | An identical canonical generation returns its previous receipt and causes no additional publication. This also holds when the first receipt was lost. |
| Same generation ID, conflicting payload | Reject reuse of the same library, source, epoch and sequence for a different payload. Keep the accepted evidence and checkpoint intact. |
| Older generations arrive late | A lower sequence cannot regress the published source contribution. A standalone snapshot can cover a gap within its declared scope. A change that depends on a missing generation cannot publish. |
| Device reset and epoch change | Only an authorized reset starts a fresh epoch. Its sequences start independently. Delayed uploads from the retired epoch cannot publish. Retain prior provenance and mark observations according to their evidence and coverage. |
| Conflicting title, status and deadline | Preserve each competing observation and surface the conflict per field. Resolve it only with comparable native evidence or controlled reconciliation. Independently corroborated fields remain usable. |
| Equal modification timestamps, unequal content | Preserve the conflict. Reversing receipt or upload order does not resolve it. |
| Unavailable or unrequested field versus explicit null | Unavailable and omitted values leave known metadata intact with original provenance. An explicit null supplies evidence of absence for that field and scope. Incomparable conflicting values remain visible. |
| Checklist or recurrence metadata omitted by one producer | Preserve the other producer's richer evidence and its freshness limits. Omission cannot erase the checklist or establish non-recurrence. |
| Partial snapshots and false deletion | Capped, filtered or otherwise incomplete reads cannot tombstone absent items. Test empty results and the configured and 500-item limits. Overlapping queries cannot claim global completeness. |
| Replica publication fails | Inject a failure after staging fields and before publication. Roll back the generation, receipt, conflicts, watermark and visible checkpoint together. Retry can then publish once. Concurrent readers see the prior committed checkpoint or the new one. |
| Mac reconnects after days of iPhone updates | The arriving Mac generation cannot clear or override fresher iPhone evidence by arrival order. Preserve conflict or last-known values with appropriate labels. Reconciliation with comparable evidence may update the projection. Command draining stays behind a separate gate. |

## M4C · Durable mutation journal and crash recovery

- Persist a scoped client idempotency key and a digest of the validated intent before acknowledging queue acceptance. An identical replay returns the original command identity. A conflicting reuse is rejected. Journal state distinguishes queued, dispatched, acknowledged, locally verified and replica-visible, and records uncertainty and terminal failures.
- Inject failures before dispatch, around dispatch recording, after native action with a lost receipt, and between receipt, verification and publication. Demonstrate that an intent proven undispatched can resume under valid authorization. A possibly dispatched intent remains held for reconciliation. Acknowledgment alone never yields a verified or replica-visible outcome.
- Use a fake executor to test competing workers, duplicate command delivery, expiry and restart. Ensure single ownership of dispatch, preserve native IDs and recovery evidence, and reconcile exact IDs where available. A lease expiry alone cannot authorize another attempt.

## M5A · Authenticated VPS and agent transport

- Run the VPS side on Linux and a fake Mac agent through an authenticated outbound connection. Demonstrate reconnect and bounded retry without a Mac-side public listener. Verify server identity over TLS, bind requests to the enrolled principal, and keep credentials out of URLs, diagnostics and logs.
- Verify independent permissions for remote reads, command submission, Mac execution and phone ingestion. An ingestion credential is scoped to its producer and library. Test copied source claims, cross-library requests, replayed credentials after revocation, key rotation and expired credentials. A phone credential can submit only observation payloads and retrieve their receipts.
- Test paired success and failure paths with fabricated observations and commands. Bound body size and requests, and authenticate before accepting work. A disconnected or unauthorized agent cannot claim or execute commands.

## M5B · Coherent replica publication and offline reconciliation

- Demonstrate that readers and pagination can identify a coherent committed checkpoint. Report source coverage, conflict state and age or unknown age per field and at the query boundary. Exercise incremental publication with periodic bounded snapshots and reconcile gaps without inventing deletions.
- Simulate several days without the Mac. Keep labelled reads available, publish accepted iPhone observations for their scopes and keep supported remote command intents deferred. Maintain independent observation freshness and agent connectivity state.
- Reconnect the agent and reconcile observations and journal status before draining commands. Verify current exact identity and operation-specific preconditions through a fake Mac backend, including parent context, recurrence, expiry and authorization. Stale or ambiguous intents remain held for review. Demonstrate that local verification and replica visibility can be reported independently.
- Exercise projects, headings, areas, tags, checklist observations and open/completed/canceled lifecycle transitions. Document what each producer can observe and what remains unverified or unknown, including removals and recurrence topology.

## M5C · Bounded iPhone Shortcut export and ingestion

The [manual iPhone export guide](iphone-observation-export.md) defines the supported
action configuration, version 1 scope, saved payload and receipt-based sequence.
The first experiment uses disposable tasks and manual capture and delivery.
Automatic triggers remain disabled while file recovery, overlap and locked-device
behavior are unverified. The current loopback HTTPS fixture is used by synthetic
tests. A physical phone starts with local display or file save until a separately
approved HTTPS test endpoint is reachable.

The first export captures up to 50 open to-dos. A separate exact-ID query checks a
known same-source ID without an open-status filter. Missing rows leave observed
state unchanged. Verify completed, canceled and unavailable results in controlled
native data. Verify cross-device IDs before enrolling aliases. Retain actual
observed status and leave richer fields and unverified clocks out of this payload.

## M6A-prep · Controlled native acceptance

Use the [native acceptance guide](native-acceptance.md) for a local-only iPhone
diagnostic and later read-only Mac inspection. Start with five exact-ID identity
and lifecycle fixtures. Add the structure and recurrence controls after basic
capture works. The offline comparator reports candidate IDs and observations for
review. Native acceptance and any alias enrollment require separate evidence.
