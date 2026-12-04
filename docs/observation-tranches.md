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

The first live experiment uses a manual Shortcut and a disposable Things workspace. Cultured Code documents **Find Items**, native item IDs, parent IDs, status and deadline outputs. Its deadline for certain recurring items with an early-start offset can reflect the date the item appears. The first Shortcut exports ID, title and status. Treat deadline normalization, parent links, checklists and recurrence coverage as separate empirical gates. [Things Shortcuts technical guide](https://culturedcode.com/things/support/articles/9596775/)

### Manually configure a test export

1. Enroll a test phone for a single disposable library. Obtain a source ID, active epoch and ingestion-only credential from the future test provisioning flow. Keep the credential local and out of shared exports. Use a manually triggered Shortcut for this gate. Test lock-screen behavior, automation scheduling and delivery during disconnection separately. [Things Shortcuts and Personal Automations](https://culturedcode.com/things/support/articles/8085279/), [Apple Shortcuts setting triggers](https://support.apple.com/en-euro/guide/shortcuts/apde31e9638b/9.0/ios/26)
2. Add Things **Find Items** filtered to **Type is To-Do** and **Status is Open**, querying Things directly with no input list. Set a limit of 500. Count the results and record the filters, limit, count and coverage. Use incomplete coverage in the first exporter, including below-limit returns. A capped result cannot certify absence. [Things Shortcuts technical guide](https://culturedcode.com/things/support/articles/9596775/)
3. Use **Repeat with Each** and a **Dictionary** to turn each result into a typed task observation with its opaque native ID and observed title and status. Map the tested native open status to the contract's `open` value. Omit all fields outside this capture. Assemble the envelope using the shape below.
4. For the first capture use generation 1 in the provisioned epoch. Save the full pending envelope locally before sending it. On a timeout retry the saved envelope with the same sequence. Increment the manually configured sequence only for a new capture after obtaining a terminal receipt. Recover a lost counter or pending state through authorized enrollment or epoch reset.
5. Use Apple Shortcuts **Get Contents of URL** with method **POST**, a JSON request body and an authorization header supplied from local enrollment. Use the future test endpoint over HTTPS. Match the returned receipt to the pending generation. If the receipt cannot be validated, keep the pending envelope. [Apple Shortcuts API requests](https://support.apple.com/en-lamr/guide/shortcuts/apd58d46713f/ios)

### Synthetic request body

This version 1 payload is a fixture for `parse_observation(payload, library_id=...)`. The library may also be included in the body and must match any supplied context. The future server will bind the library, source ID and epoch to the authenticated enrollment. A future Shortcut may include `"producer_kind": "shortcuts"` and an offset-aware `observed_at` for its native capture. If capture time is unavailable, omit it. The future test endpoint can use a documentation placeholder such as `https://ingest.example.invalid/v1/observations`. The credential is supplied separately.

```json
{
  "version": 1,
  "source_id": "fixture-iphone",
  "epoch": "fixture-epoch-1",
  "generation": 1,
  "scope": {
    "kind": "task",
    "filters": {"status": "open"},
    "requested_limit": 500,
    "returned_count": 1,
    "coverage": "incomplete",
    "reason": "unverified_filtered_query"
  },
  "entities": [
    {
      "kind": "task",
      "native_id": "synthetic-task-001",
      "fields": {
        "title": {"state": "observed", "value": "Synthetic observation"},
        "status": {"state": "observed", "value": "open"}
      }
    }
  ]
}
```

Pass M5C when the manual export can publish its declared scope during a simulated Mac outage, retry a lost receipt without republishing, and expose source coverage and age to a test remote reader. On controlled native data, check cross-device IDs across multiple known entities, relationship roles, and lifecycle transitions before any namespace equivalence is approved. An open-only query cannot distinguish completion, cancellation or deletion from a task leaving that scope. Compare date and deadline meanings and field coverage across devices before expanding the export. A separate live test must establish trigger and delivery behavior before promising periodic iPhone updates. The first Shortcut never requests native mutation access.
