# Tranche 26 — verified new project container creation

## Outcome and actual baseline

**Tranche 26 is source-ready. Registered Tranche 26 and live project creation are
not accepted yet. No Things task, project or area was created or modified.**

Actual baseline: **671 tests passed**, no failures/skips, using
`THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q`.
The registered MCP initially returned `tranche25.0`, 18 tools, 57 descriptors,
`writes_enabled=false`, unchanged startup disk evidence and stable instance
identity. Tranche 25's private live receipt/independent observations confirm the
previously authorized two-item batch, with no retry, cleanup or uncertainty.
Its earlier source-only report now has a dated acceptance addendum.

Initial branch `main`, HEAD `df0119ab3c7b2c6e349c87e99d04c7f2021ef07b`. The working
tree already contained unpublished Tranche 24B/25 source, tests, checks and reports.
Before edits, 135 visible files were copied and hashed under ignored
`.local/tranche26/baseline/`. Historical receipts were not changed. During work,
HEAD advanced externally to `73430b0c465c1a2761b21eca759255a30306233d`, incorporating
some prior/in-progress changes. This agent ran no commit or other history-changing
command and preserved the new HEAD. The change inventory below compares the saved
starting snapshot, rather than attributing everything in the final Git diff to
this tranche.

Manifest, existing launcher/CLI/CI, repository instructions, Tranche 15 roadmap,
Tranche 17 typed identity rules, Tranche 25 evidence, callback machinery, public
project readers, write policy, capability descriptors and relevant tests/docs were
reviewed. Dependencies/lockfile and original validation, recurrence and manual
handoff files remain byte-for-byte unchanged. No formatter/linter/separate type
checker is configured. No separate Tranche 14.3 worktree, private database,
authorization token, service installer, UI navigation or background service was
accessed or invoked.

## Backend, public tool and execution subset

The official [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
was compared with the installed public dictionary and the official
[URL contract](https://culturedcode.com/things/support/articles/2803573/).
The project-specific add command documents its own fields and returned project
ID. This justified reusing the existing correlated URL callback machinery, rather
than assuming the ordinary-task add route established project-container behavior.
Full comparison, evidence limits and contract: [project creation](project-creation.md).

`things_create_project({fields, execution?, area_id?})` defaults to preview. It
validates title, notes, existing tags and date-only deadline, with optional exact
area-ID resolution. It rejects children, headings, checklists, status changes,
scheduling, reminders, recurrence and raw URL parameters. Initial execution
supports **supplied title only, no area**. Any supplied notes/tags/deadline,
including empty values, retain `PROJECT_FIELDS_UNVERIFIED`; any area retains
`PROJECT_AREA_UNVERIFIED`. No field is silently omitted or truncated.

Backend `things_url_add_project` sends exactly one `things:///add-project` request
through a dedicated fixed gated dispatcher. It has no native fallback or
follow-up mutation. Execution requires separate approval of that exact project,
process-local write opt-in and explicit execute. All project execution tests are
synthetic; no combination is described as live-verified.

## Typed identity, organization and recovery

The returned valid ID must resolve uniquely in application `projects`, with actual
`tspt` project class. Tranche 17 typed collection guards and public property readers
are reused. Generic to-do/selected-to-do references cannot satisfy new-project
identity. Exact title, requested/default notes, observed tags, exact deadline or
absence and open status are compared. Direct area and child count are checked
separately. The unfiled default is an explicitly fetched missing direct area
relationship, not an inference from URL omission or a missing response key.
Zero child to-dos is required; unavailable properties reject rather than become
empty values. There is no task-membership inference for project placement.

Preflight scans bounded application projects and Logbook candidates. Exact typed
project names block execution. An ambiguous historical wrapper with a matching
name and unavailable typed project identity blocks pending independent review;
absence of typed lookup never silently proves an ordinary historical task.
This does not claim global title uniqueness, Trash coverage or an atomic name
reservation against another device. Eligibility is checked again before dispatch.

The existing callback parser, nonce correlation, bounded loopback HTTP receiver,
single-dispatch attempt and closure behavior are reused through project-specific
builder/support hooks. Duplicate callbacks cannot dispatch again; conflicting
valid IDs observed while the receiver is open become acknowledged-unverified,
retaining the first ID. Missing/failed callbacks produce unknown outcomes. A
callback alone never establishes verified project content/organization.

Acknowledged verification failures preserve the valid recovery ID with
`accepted_unverified`; pre-dispatch failures remain `not_attempted`. No retry,
compensation, deletion, move, rename, alternate backend or title-derived identity
runs. Receipts are private response data, not a durable journal; callers retain
those responses. The independent read-only script uses its own exact typed lookup,
content comparison, direct area and child count observations without private data
access or production verification handlers.

Bounds: title 500 characters; notes 10,000; tags 25 × 80; request 100,000 serialized
bytes; duplicate scan 500 combined entries / 2 MB UTF-8 names; native response
200,000 bytes; preview/private receipt 350,000 bytes; public body at most 500,000
bytes. Existing callbacks use a 60-second receiver, 8,192-byte request and
4,096-character parser target bound. Dictionary/native/Apple Event timeouts remain
10/20/15 seconds. Cooperative lifetime is 300 seconds with a 180-second admission
reserve. One project attempt per process, no queue; the shared service write lock
covers preflight through verification. No cross-process exactly-once or hard
real-time guarantee is made. The complete bounds are in the contract.

## Verification and findings

**Final complete suite: 740 tests = 671 baseline + 69 new tests, no failures or
skips.** Focused runs, subtests and separate SDK checks are not added to this count.
All new creation tests use synthetic native responses, mocked URL dispatch and
mocked socket delivery; real process/socket creation is forbidden in the focused
creation test fixture. App-free native tests execute only pure guards/comparisons.

| Command / check | Final result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS: 740 tests |
| `scripts/check_mcp.py --fake` | PASS |
| `scripts/check_workspace.py --fake` / `check_lifecycle.py --fake` | PASS |
| `scripts/check_batch.py --fake` / `check_sorting.py --fake` / `check_ui.py --fake` | PASS |
| `scripts/check_capabilities.py --fake` / `check_projections.py --fake` | PASS, with inherited incomplete semantic subcontrols below |
| `scripts/check_scheduling.py --fake` / `check_scheduled_creation.py --fake` | PASS, scheduling execution remains blocked |
| `scripts/check_batch_creation.py --fake` | PASS: legacy batch support and stop behavior preserved |
| `scripts/check_project_creation.py --fake` | PASS: new discovery, preview, disabled rejection, typed success, unknown callback and acknowledged mismatch |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS |
| `/usr/bin/osacompile` on all eight repository AppleScript files | PASS, compile only |
| `.venv/bin/python scripts/check_docs.py` / `sh -n scripts/run_mcp.sh` / `git diff --check` | PASS |

The first full suite exposed two new test-harness issues and an existing 40 KB
diagnostics budget exceeded by repeated new descriptor constraints. Harness issues
were corrected, and shared metadata was compacted; the budget assertion was not
weakened. Earlier failed logs remain private; the final suite above passed.

Live read-only preflight found that installed Things rejects `projects of Logbook`
with `-1728`, despite the generic guide's built-in collection wording. The installed
`list` dictionary exposes to-do children. The implementation now uses bounded
Logbook candidates with typed classification, preserving strict new-object identity.
A historical 546-character task name also exposed an inappropriate input-title cap
in duplicate scanning; complete names now use a separate aggregate byte budget.
Finally, Foundation-array casts inside a Things tell block resolved `list` as the
application's list class. Those casts now occur outside the tell block. Final
read-only controls and compilation passed after these corrections.

Inherited incomplete checks remain explicit: the synthetic empty-Inbox projection
fixture cannot positively compare notes; authoritative UI Start/When equivalence,
day rollover and a known-repeat control remain incomplete, with activation filtering
not implemented. They are not project-container acceptance claims. There is no
positive live area control because discovery still returns zero areas.

## Live read-only acceptance and registered-client status

Existing-only reads confirmed seven typed projects, five tags and zero areas.
The new typed inspector read Dev Roadmap's exact identity, content and no-area
relationship, with 12 child tasks. The independent script agreed on identity and
all supported content/organization observations, and deliberately rejected this
existing project as a new empty-project control because it has children.

The exact proposed project preview passed with zero typed name matches, zero
ambiguous historical name matches, `things_url_add_project`, expected defaults,
only `READ_ONLY`, `mutated=false`, **zero creation-method entries and zero callback
binds**. A combined notes/Pending/deadline preview preserved all fields with the
optional-field blocker. Existing Dev Roadmap's exact name correctly blocked a
duplicate preview. Write-disabled execute rejected before creation/readback.
The production CLI preview also uses the new implementation; it is not a live
execute. Evidence and exact requests are in ignored `.local/tranche26/`.

Source schema: **`tranche26.0`, 19 public tools, 59 descriptors**: 57 minus obsolete
`unsupported.create_project` plus three specific project-container descriptors.
All 18 prior tool schemas, defaults, descriptions and annotations have an independent
exact hash regression. Legacy compatibility hashes remain, omitting only the newly
authorized tool. Existing task single/batch creation, placement, Inbox, projections,
scheduling blocks, details, queries, batch reads, sorting, navigation previews,
manual handoffs and recurrence safeguards pass the full suite. Batch acceptance
metadata now narrowly records the previously approved two-project-item live control.

The retained actual registered MCP remains **`tranche25.0`, 18 tools, 57 descriptors,
writes disabled and the same instance ID**, with expected disk drift after edits.
Registered typed discovery/details passed again. Persistent MCP registration is
unchanged and still specifies `THINGS_ALLOW_WRITES=false`. Fresh registered
Tranche 26 acceptance is required; source/CLI/synthetic verification is not that
release gate.

## Proposed future live control and stop boundary

Exact future execution request, **not executed**:

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 26 project acceptance — title only — 20261117"
  },
  "execution": "execute"
}
```

The complete actual preview is saved privately alongside the exact preview/execute
requests. Expected: one correlated `add-project` callback ID; one genuine unique
typed project; exact title; empty notes/tags; no deadline; open status; an explicitly
observed absent direct area; zero children. Duplicate checks must be repeated at
future execution time. Integrated and independent verification must agree on the
returned ID. Any unknown/acknowledged-unverified result stops with the private
receipt and no replay, fallback or cleanup.

No project creation approval has been requested or assumed. No Things mutation,
real navigation, registration/write-policy change, token retrieval, private database
access, recurrence-worktree merge, commit/push/pull/reset/clean, background service
or Tranche 27 implementation was performed by this agent. Next: fresh registered
Tranche 26 acceptance, then a separately approved exact title-only live control.
After those gates, recommend a separately scoped G19 public Shortcuts read
investigation for checklist/heading observations, without installing or executing
Shortcuts in this tranche.

## Changed files relative to the saved baseline

45 files, including this report and the audit addendum:

- Source (11): `project_creation.py` (new), `open_add_project_url.applescript` (new),
  `adapter.py`, `capabilities.py`, `diagnostics.py`, `model.py`, `service.py`,
  `things.applescript`, `tools.py`, `transport.py`, `url_creation.py` under
  `src/things3_everywhere/`.
- Tests (15): new `test_project_containers.py` and `project_container_fixture.py`;
  `fake_server.py`, `test_batch.py`, `test_batch_creation.py`, `test_capabilities.py`,
  `test_details.py`, `test_lifecycle.py`, `test_projections.py`, `test_protocol.py`,
  `test_scheduled_creation.py`, `test_scheduling.py`, `test_sorting.py`, `test_ui.py`,
  `test_workspace.py`. Existing-file changes are inventory/schema expectations,
  authorized-tool exclusion in compatibility normalization and fake composition.
- Scripts (11): new `check_project_creation.py` and
  `check_created_project_container.applescript`; inventory expectations in
  `check_batch.py`, `check_batch_creation.py`, `check_capabilities.py`,
  `check_lifecycle.py`, `check_projections.py`, `check_scheduled_creation.py`,
  `check_scheduling.py`, `check_sorting.py`, `check_ui.py`.
- Documentation (8): `README.txt`, `docs/capabilities.md`,
  `docs/destination-creation.md`, new `docs/project-creation.md`,
  `docs/tranche-15-capability-audit.md`, `docs/tranche-15-roadmap.md`,
  `docs/tranche-25-report.md` acceptance addendum and this report.
