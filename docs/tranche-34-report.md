# Tranche 34 — bounded observed tag usage

Read-only source implementation and bounded native reads. No Things mutation,
UI navigation, persistent registration change or Tranche 35 work is authorized
or performed. Fresh registered acceptance is a separate step.

## Actual baseline and preservation

HEAD `d21030e2660f11e98ded6426bdbc2e189c30b977`, branch `main`. The actual working
tree exposed `tranche33.0`, 21 tools / 59 descriptors. Its full baseline suite
passed **1,010 tests in 106.693 seconds**, no failures/errors/skips. The checker
inventory contained 14 synthetic MCP checkers and 12 native AppleScript files.
Pinned Python/dependencies, existing timeouts, native startup and shell launcher
were preserved. Repository instructions, the Tranche 15 audit/roadmap, notes search,
typed collection readers, lifecycle/query/identity/pagination and Tranche 33
source/registered/live evidence were reviewed.

The entry indexed/working/untracked publishable files, staged/working diffs and
hashes were saved under ignored `.local/tranche34-nnnp2njd/` before editing.
Pre-existing source changes and untracked Tranche 32/33 work remain. Original
acceptance receipts, prior tranche reports and staged content are unchanged.
Registration bytes remain unchanged with `THINGS_ALLOW_WRITES=false`. No commit,
push, pull, reset, clean, dependency change or private database access occurred.

Tranche 33 registered acceptance and exactly one separately approved native tag
creation had already passed, with production and independent readbacks. Its
original source report describes its earlier checkpoint and is intentionally
unchanged; current documents now record the later acceptance. No prior approval
was reused to create or assign anything here.

## Native evidence and chosen interface

Reviewed the official [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/),
[Using Tags](https://culturedcode.com/things/support/articles/2803581/) and installed
Things scripting dictionary (`sdef` copy retained privately). Native tag `tstg`
has a stable read-only ID, name, parent tag, child tags and a read-only to-do
element. Tasks, projects and Areas expose observed tags. The UI guide describes
inherited filtering; neither guide supplies a documented public provenance
selector establishing every direct versus inherited assignment. No such positive
provenance evidence was established. The native tag's to-do element does not
supply the required bounded selected-scope contract and is not used for crawling.

One new read-only tool, **`things_tag_usage`**, is justified: `things_query_tasks`
already matches names and counts bounded results, but does not bind exact native
tag identity, expose a content-free default or matching status counts. The new
tool reuses `WorkspaceReads` validation, typed native scope scans, AND filters,
local Logbook windows, stable-ID ordering, cursor namespace/TTL/capacity and
change detection. No duplicate workspace selection implementation or incompatible
cursor system is introduced. Existing 21 public declarations are protected by
an exact entry-baseline hash regression.

Source is **`tranche34.0`, 22 tools / 60 descriptors**. `read.tag_usage` is explicitly
read-only. Existing capability evidence labels remain historical; the live source
observations below are narrower than registered acceptance or every supported
scope/filter combination. Duplicate batch constraints now use the established
`shared_contract` convention, referencing `create.batch_preview` from
`create.batch_sequential`; authorization and blockers remain separate. Historical
compatibility checks expand that exact reference back to the original constraints.
This retains the pre-existing **40,000-byte diagnostics bound** without changing
batch behavior or increasing limits.

## Contract, identity and privacy

Required request: exact `tag_id` plus one explicit builtin/project/Area scope.
Optional `include_items` defaults false. Item pages contain only stable ID/status,
never titles or notes. `page_size`/`cursor` use existing conventions.
`expected_tag_name` optionally detects a rename since a prior independent
observation; no persistent name cache is maintained. Status, inclusive deadline,
paired Logbook completion/cancellation and historical-parent filters reuse the
existing validators. No title/notes/name predicates, raw AppleScript or execution
argument is allowed. Full examples and response fields: [tag usage](tag-usage.md).

The native reader resolves exact ID to one genuine `tstg` application member,
checks exact ID/name and explicit parent, reads complete bounded tag metadata,
validates unique IDs/full hierarchy and checks exact and Foundation case/Unicode
name collisions. Python validates agreement between selected and collection
observations. Missing properties, wrong kinds, duplicate membership, bad graphs,
ambiguous names or conflicting observations fail before task counts.

Two agreeing scope summary scans are bracketed by tag identity/hierarchy reads.
Returned evidence binds current tag ID/name/parent to the observed task-name
matches. Changed observations fail rather than return partial totals. These are
sequential non-atomic reads: transient/reverted edits and edits after the final
read may escape detection. No atomic snapshot or perpetual identity guarantee.

Counts distinguish validated ordinary candidates, candidates with the exact
observed tag, filtered matching totals, matching status counts and current-page
entries. Successful coverage is complete for the supported selected scope or
explicit native date window, never global. Summary returns no task contents.
The reused summary reader transiently reads bounded titles/tags/parents/dates;
notes are not read, requested, returned, hashed or persisted. No `notes_contains`
dependency exists. Cursor state holds only request/digests/offset/expiry, with no
fetched task/tag associations. CLI summary and diagnostics omit task contents.
No callbacks, writes, UI reads/actions, private storage, index or background work.

## Scope, hierarchy, limits and uncertainty

Builtin views can overlap; their totals cannot be added into a global unique
count. Project scopes exclude containers and logged-only children. Area scopes
include direct Area tasks only, excluding assigned projects and their children.
Logbook must be explicit, excludes unlogged completed items, and applies native
half-open local date windows before the cap. Historical parents are current
observations, not original assignments.

Tag hierarchy, organizational parents, container tag observations, UI inheritance
and direct assignment are distinct. Matching is exact observed task-name equality
without hierarchy/ancestor expansion or UI-filter equivalence. Provenance always
remains `direct_inherited_unestablished`. Separate existing container details can
answer selected project/Area tag and relationship questions; a separate explicit
container-summary contract is suggested in the tag-usage document, not implemented
or mixed into task counts. Global rename/deletion/reparenting remain unsupported.

Limits remain 500 candidates, 2,000,000-byte validated summary scans, pages 1–100,
eight walks and 300-second process-local single-use cursors. Complete tag metadata
has its existing 500-tag/two-megabyte native name cap. Usage response bodies are
bounded at 2 MB and serialized MCP results at 4 MB including both content copies.
Native 15/20-second Apple Event/subprocess limits are unchanged. Over-limit scans
fail explicitly without misleading zeros or partial totals. Requests and digests
bind selected tag/name/hierarchy, scope membership and relevant summary fields.
Detected changes invalidate continuation; expected-name mismatch, expiry, replay
and another-process cursor have distinct errors. No automatic retry is added.

## Verification

**Final full suite: 1,064 tests passed in 125.620 seconds**, zero failures,
errors or skips: 54 additional tests over the 1,010-test baseline. Focused reruns,
subtests and checker invocations are not added again. The new tests cover exact
identity, wrong kinds, duplicate/ambiguous names, native Foundation Unicode
collisions, hierarchy, missing/malformed properties, empty/direct/project/history
scopes, status/date counts, 500/501 boundaries, response sizes, pagination,
expiry/replay/process identity, changed observations, privacy and zero real
mutation/callback/navigation. Existing execution-path checks remain synthetic.

| Verification | Final outcome |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS, 1,064 tests. |
| All 15 synthetic MCP checkers with `--fake` | PASS: mcp, workspace, capabilities, projections, batch, sorting, lifecycle, scheduling, scheduled_creation, batch_creation, project_creation, area_creation, ui, tag_creation, tag_usage. |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS. |
| All 12 production/script AppleScript files via `osacompile` | PASS; mutation scripts compiled only. |
| `sh -n` and `zsh -n scripts/run_mcp.sh` | PASS. |
| `.venv/bin/python scripts/check_docs.py` | PASS, 59 Markdown files. |
| `git diff --check` and entry/new-file hygiene review | PASS. |
| Entry staged diff, registration bytes, prior live receipt hashes | Unchanged. |
| 42 protected prior reports/validation/safety/native reader/verifier/manifest/launcher files | Entry hashes retained. |

Verification ran locally on macOS; no Linux run was performed. The manifest and
offline CI configure no separate formatter, linter or type-check command.
No production timeouts, safety guards or diagnostic bounds were relaxed. The
same populated-session diagnostic check remains below 40,000 bytes; a standalone
runtime observation encoded 39,420 bytes. The original 21 tool schemas,
descriptions/defaults/annotations are byte-equivalent to entry.

The initial full implementation run executed **1,063 tests** and found two
failures: diagnostics grew to 40,705 bytes, and a historical normalized capability
fixture expected the current descriptor count after removing the authorized new
operation. Compact shared batch metadata brought diagnostics below the unchanged
40,000-byte cap; the historical count remains 59 after normalization. Original
schema/operation hashes continue to check semantic compatibility. A first focused
new test run had one fixture-index error in lifecycle date setup; it was corrected
to use the existing date fixture without changing production behavior/assertions.
A baseline-hash helper initially used system Python without jsonschema; rerunning
that read-only helper with the existing virtualenv required no dependency changes.

## Bounded live source observations

All live calls used write-disabled production adapters/CLI and read-only operation
guards. No broad project/Area/task/Logbook enumeration was performed.

- Accepted tag `8Lt7qhCQRu7gzz5agcz8E6` still resolves uniquely as genuine `tstg`,
  exact approved Unicode name and absent parent. The independent read-only tag
  verifier separately passed ID, class, one typed membership, name and parent.
- Supplied Area `CZVfdy7MgQ6zNZncTFGroR`, direct task `FcYCw4QvLLt4FZUHU91iHx`
  and project `32oCNbu8hEbV9YMwdgMsMg` currently return **`NOT_FOUND`** through
  supported exact-ID readers. Their scope queries also fail. No empty parent,
  zero task count or deletion/movement explanation is inferred from those errors.
  Live Area/project relationships and direct-task tag observations are unavailable.
- One explicitly selected **Inbox** usage control succeeded: **0 validated
  candidates, 0 observed tag matches, 0 filtered matches, 0 returned entries**;
  complete supported scope, no truncation, global completeness false,
  `notes_state=not_accessed`, provenance unestablished. An independent existing
  scoped query also returned a complete empty Inbox. This is an empty-scope
  control, not evidence of zero global tag usage.
- No natural positive match exists in that inspected scope. Positive tag matching,
  nonempty live item pagination, live hard-cap failure and positive child hierarchy
  remain **unexercised live**, with synthetic coverage. No wider search or mutation
  was performed to manufacture those controls. No direct/inherited provenance or
  UI-filter equivalence was established.

The existing registered runtime still reports `tranche33.0`, 21 tools / 59
operations, instance `2b041b8502e1c6ab4ac301964fdcc0f8`, writes disabled and zero active
handoffs. Only status was read from it; Tranche 34 acceptance was not attempted
through that cached process. Source live reads are not registered acceptance.

## Release boundary and next proposal

A fresh read-only registered acceptance plan is in [tag usage](tag-usage.md#fresh-registered-acceptance-plan--read-only):
actual new declaration/inventory review, two stable runtime calls, disabled writes,
exact tag identity, complete zero control, conditional natural positive control,
wrong-kind scope and expected-name rejection, bounds/cursor/privacy review and
zero mutation/navigation. No persistent registration edit is required or performed.

Recommended Tranche 35 scope only: release hardening around reproducible macOS
source/registered acceptance, packaging/startup, installation diagnostics and
bounded timeout/error documentation. Retain all recurrence, scheduling, provenance
and mutation boundaries. Tranche 35 is not started.


## Files changed relative to the entry snapshot

New files (6): `src/things3_everywhere/tag_usage.py`, `tests/tag_usage_fixture.py`,
`tests/test_tag_usage.py`, `scripts/check_tag_usage.py`, `docs/tag-usage.md` and
this report.

Production extensions (11): `workspace.py`, `tag_creation.applescript`,
`adapter.py`, `transport.py`, `service.py`, `tools.py`, `model.py`, `server.py`,
`cli.py`, `diagnostics.py` and `capabilities.py` under `src/things3_everywhere`.
The native workspace reader and existing validation/safety code are unchanged.

Synthetic fixture/compatibility changes: `tests/contract_fixture.py`,
`tests/fake_server.py`, `tests/tag_creation_fixture.py`; inventory/schema updates
to the existing 18 test modules listed in the private entry-relative manifest and
12 existing checker scripts. No historical behavioral assertion was removed;
normalization retains exact pre-existing hashes. The scheduled-creation checker
also now reports the actual inventory rather than its stale 20-tool output.

Current documentation: `README.txt`, `docs/capabilities.md`, `docs/operations.md`,
`docs/tag-creation.md`, `docs/tranche-15-roadmap.md` plus the two new documents.
No prior tranche report was edited. Full entry-relative diffs, per-file inventory,
test/checker logs, compilation results, dictionary and bounded live evidence are
private under `.local/tranche34-nnnp2njd/`.

**Tranche 34 is source-ready with the stated live coverage gaps.** Fresh registered
acceptance is pending; persistent writes remain disabled. No Things mutation or
UI navigation was dispatched. No pending manual movement/cancel/deadline operation
was run. Stop here; Tranche 35 remains a recommendation only.
