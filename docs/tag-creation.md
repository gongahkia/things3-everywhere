# Native tags — Tranche 33

> Current source: `tranche37d.0`, 34 tools / 74 descriptors. Since the accepted `tranche34.0` candidate, the source added approved task creation, delete and Put Back through Things' Trash, project edits, checklist reads, and Touch ID approval; fresh registered acceptance is pending. Historical evidence below does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

Source `tranche33.0` adds `things_create_tag`: **21 public tools, 59 operation
descriptors**. `create.tag` replaces `unsupported.create_tag`. Tag hierarchy stays
within `discover.collections`; no redundant exact-ID public getter is added.
Registered Tranche 33 acceptance and one separately approved native tag creation
subsequently passed on 2026-11-19, with production and independent verification.
Current source is `tranche34.0`, 22 tools / 60 descriptors; its new read-only
[tag usage](tag-usage.md) does not change this creation contract. Persistent registration stays read-only; no helper setup is needed.

## Native objects and observed names

The [official AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents application `tags`, `make new tag` and `parent tag`. The installed
Things dictionary declares `tag` / `tstg`, read-only text `id`, text `name`, text
`keyboard shortcut`, parent type `tag`, child tags and read-only to-dos. `make`
returns a specifier. Existing native tags resolve uniquely by exact ID, including
`tag id ID` and `tags whose id is ID`; top-level parent reads return `missing value`.
The returned creation specifier's ID is captured directly, then read back. That
source capability label retains its synthetic evidence scope; separately approved
historical live creation passed as recorded above. Historical IDs need not still
exist. Current registered evidence uses the owner-approved
[Classification B policy](v0.1.0-release-gate.md). Newly created shortcut
and usage defaults have not been observed and are not postconditions.

Native tag objects have identities and parent relationships. Existing task and
collection readers expose observed **tag-name sets**, not tag identity records.
The [tag guide](https://culturedcode.com/things/support/articles/2803581/)
describes inheritance from projects/Areas; current public reader observations do
not establish reliable direct/inherited provenance. Equality of observed sets
never authorizes existing-item writes. No universal usage count is claimed.
The [URL documentation](https://culturedcode.com/things/support/articles/2803573/)
is not used as a tag-creation fallback. No private database, credentials,
Shortcuts, listener or additional background service is introduced.

## Tool contract and permissions

```json
{"fields":{"title":"Engineering"},"execution":"preview"}
```

Only `fields.title` is accepted: 1–80 Unicode code points, nonblank, valid Unicode,
without NUL, commas, line breaks or surrounding whitespace. The exact validated
value maps to native `name`; no trimming, normalization or truncation changes the
request. Unknown fields, parent assignment, scheduling, item associations and raw
parameters are rejected. Names used by existing item tools retain their existing
limits, serialization and existing-name validation. Unknown item tags never
implicitly call this tool.

Preview is read-only even in a write-enabled process. It binds no callback,
performs no navigation and grants no approval. Future execution requires separate
approval of the exact request, explicit `execution="execute"` and process-local
`THINGS_ALLOW_WRITES=true`. Persistent MCP registration must remain false.

## Complete bounded duplicate preflight

The native script reads the supported application tags collection, at most 500
objects and two megabytes of names, checks genuine `tstg` classes, valid unique
IDs and supported parent metadata, and validates the bounded hierarchy. An empty
complete collection is valid. Oversized, incomplete, inaccessible, malformed or
conflicting observations fail; an empty page is not a uniqueness proof.

Byte-exact names produce `TAG_NAME_EXISTS`. Non-exact names compared after
Foundation compatibility normalization with case-insensitive comparison produce
`TAG_NAME_AMBIGUOUS`. Synthetic controls include decomposed accents, full-width
characters, sharp-s and Greek sigma. Normalization is for conservative collision
checking only. Native name uniqueness and name lookup equality are not assumed.
Other scripts/processes can change the collection after any read.

Local dispatcher/verifier availability, one process-local attempt slot and the
existing shared service write lock are checked. The fixed native operation repeats
duplicate/hierarchy preflight immediately before its sole `make new tag` dispatch.
This is sequential, non-atomic preflight, without a name reservation, cross-process
lock or global exactly-once claim.

## Receipt, readback and uncertainty

The existing native AppleScript transport sends bounded JSON stdin to fixed
`tag_creation.applescript`; no shell interpolation or arbitrary code is accepted.
Python, adapter, transport and native gates require explicit execution and write
opt-in. Timeouts remain 15 seconds per native operation / 20 seconds per subprocess.
No callback receiver is involved.

Production reads only the directly returned ID and requires a genuine `tstg`,
one exact application-tag membership, exact name and explicitly observed absent
parent. Wrong kinds, duplicate/missing identity, missing properties, unavailable
reads and content/parent mismatches cannot verify success. It does not claim zero
usages, zero associated items or a default keyboard shortcut.

The independent `scripts/check_created_tag.applescript` accepts JSON stdin:

```json
{"tag_id":"ACTUAL_RETURNED_ID","fields":{"title":"EXACT_APPROVED_NAME"}}
```

It independently performs native exact-ID lookup, class/count/identity/name and
parent-absence reads; it consumes no production observations. Errors retain their
native error number and verification stage. Foundation methods operate on
explicit NSString/NSData conversions, not native AppleScript text. Existing
project/Area/task verifiers and the Tranche 31 date correction remain unchanged.
Both verifiers observe public Things interfaces and may share underlying data;
their reads are not an atomic snapshot or independent-source proof.

A possible dispatch without a usable receipt remains `unknown`. Acknowledgment
with missing/invalid identity or failed readback is `accepted_unverified`, retaining
any valid returned ID. Preserve private receipts and inspect only that ID read-only.
Never retry automatically, reconstruct identity by name, use another backend,
create a replacement, rename, reparent, repair or delete. A future attempt needs
fresh separate approval.

## Discovery and hierarchy

`things_list_collections({"kind":"tag"})` retains its interface and returns exact
`id`, `name` and explicit `parent_tag_id` (null only after observed absence).
The native tag reader validates typed parents and unique identities; the complete
bounded graph rejects missing ancestors, self-parenting and cycles. Iterative
traversal is bounded by 500 tags. No anomalies are repaired.

Existing stable-ID ordering, page limits, five-minute cursors, detected-change
invalidation, response budgets and notes-free behavior remain. Parent changes
participate in the cursor digest. Property failures are errors, not empty parents.
Positive live child hierarchy coverage is unavailable: the five observed live tags
are top-level. Child/cycle/error controls are synthetic. No usage index or broad
task scan is implemented. Global rename, deletion, reparenting and retagging remain
unsupported; recurrence and scheduling restrictions are unchanged.

## Accepted live control — 2026-11-19

The approved title below is **64 Unicode code points**, within the 80-character
limit. Its read-only preview found zero exact or ambiguous matches across the
complete five-tag application collection; only `READ_ONLY` blocked execution.

```json
{"fields":{"title":"Things3 Everywhere Tranche 33 tag acceptance — 20261118 — 9be42c"},"execution":"preview"}
```

The following exact request was executed once after registered acceptance and
separate user authorization. It is historical evidence, not permission to repeat:

```json
{"fields":{"title":"Things3 Everywhere Tranche 33 tag acceptance — 20261118 — 9be42c"},"execution":"execute"}
```

The production CLI returned one stable ID directly from the native make; production
and independent readbacks agreed on genuine `tstg`, unique application membership,
exact Unicode name and observed parent absence. No assignment followed. Both
processes exited; persistent MCP writes stayed disabled. Private original receipts
are preserved. The earlier Tranche 33 source report records its historical
source-only checkpoint and is intentionally unchanged. Tranche 34 authorizes
read-only checks only; no creation approval carries forward.
