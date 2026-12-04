# Tranche 31 — expanded native project creation

Date: 2026-11-18. **TRANCHE 31 SOURCE-READY.** Source schema `tranche31.0`,
**19 public tools / 59 operation descriptors**. **REGISTERED TRANCHE 30 ACCEPTED**
remains the registered checkpoint. Registered Tranche 31 and combined-field live
creation are not accepted yet. No real Things creation, mutation, reveal or UI
navigation was dispatched. Persistent registration and disabled writes are unchanged.

## Baseline and preservation

Entry and final branch: `main`. Entry HEAD was
`c36993c55e5b750a7bf783e94ef39a8104a66e28`. The tree already contained staged,
unstaged and untracked restoration / Tranches 28–30 work. Before editing, 152
visible files were copied and SHA-256 hashed in ignored
`.local/tranche31/baseline/`; the initial status and manifest were saved alongside.
The inventory below compares that snapshot, not HEAD, so prior unpublished work
is not attributed to Tranche 31.

During final review, HEAD advanced externally to
`d21030e2660f11e98ded6426bdbc2e189c30b977`, incorporating the earlier unpublished
work and Tranche 31 changes. This agent issued no commit or index-changing command
and preserved that state. The inventory still compares the entry snapshot; the
complete suite was rerun under the new HEAD before final handoff.

Baseline command:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

**833 tests passed in 75.874 seconds**, no failures, errors or skips. Repository
instructions, manifest, launcher, Tranche 26 project contract/report, Tranche 30
report, preflight, exact-ID readers, URL dispatcher/callback receiver, schemas,
capabilities, fixtures, checkers and independent verifier were reviewed. Python is
3.11.16; MCP 1.28.0, AnyIO 4.15.1 and jsonschema 4.26.0 remain pinned. No separate
formatter, linter or type-check command is configured.

Hash checks preserve all 31 historical tranche/audit documents (excluding the
intentionally updated roadmap), the manifest, lockfile, launcher and native
restoration report. Historical private receipts were neither read nor modified.
No dependency installation, Git history/index mutation, registration rewrite,
private Things database access or recurrence-worktree access occurred. The
transport, adapter, native AppleScript and production verifier required no edits.

## Implementation and supported combinations

The existing `things_create_project` tool already accepted optional fields and
had project-specific URL serialization and full readback verification. Its
`PROJECT_FIELDS_UNVERIFIED` support gate blocked execution. Tranche 31 removes
that gate for unfiled projects and serializes the validated normalized fields.
The accepted title-only path, callback lifecycle, preflight and verifier remain.
No competing tool or follow-up mutation path was added. The input schema already
expressed these fields and limits; only its tool description needed updating.

| Supplied fields, no area | Preview | Execution path | Live creation evidence |
| --- | --- | --- | --- |
| Title | Supported | Supported | Historical Tranche 26 control preserved |
| Title + notes | Supported | Supported | Offline only |
| Title + existing tags | Supported | Supported | Offline only |
| Title + deadline | Supported | Supported | Offline only |
| Title + notes + existing tags | Supported | Supported | Offline only |
| Title + notes + deadline | Supported | Supported | Offline only |
| Title + existing tags + deadline | Supported | Supported | Offline only |
| All four fields | Supported | Supported | Offline only |

Every real execution still requires separate exact-request approval, process-local
`THINGS_ALLOW_WRITES=true`, and `execution="execute"`. Normal registered writes
stay false. The development prompt grants no live creation authority.

`area_id` remains preview-only under `PROJECT_AREA_UNVERIFIED`, including with
all optional fields. Children, headings, checklists, reminders, recurrence,
status changes, raw URL parameters and scheduling are rejected. No area was
created or used as a live placement control. `RECURRENCE_UNSAFE` and
`SCHEDULING_UNVERIFIED` are unchanged. Manual Tranche 30 sessions were not reused,
revealed or verified.

Validation remains: required nonblank Unicode title <=500 characters; Unicode
notes <=10,000 characters; <=25 distinct existing tags <=80 characters each;
strict valid `YYYY-MM-DD` deadline; no unknown fields, truncation, implicit tag
creation or natural-language dates. Commas, line breaks and surrounding whitespace
inside tag names are rejected. Explicit null/empty deadlines are rejected.

Omission and explicit emptiness remain distinguishable: omitted notes/tags are
absent from the URL, supplied empty notes/tags produce `notes=` / `tags=`. Both
must satisfy fetched empty defaults for a new object. Omitted deadline must be
fetched as absent. Supplied fields are compared exactly, never silently omitted.
The 100,000-byte request bound can reject Unicode content before character limits.

## Native routing, preflight and recovery

The official [Things URL reference](https://culturedcode.com/things/support/articles/2803573/)
was reviewed for `add-project`, its separate notes/tags/deadline parameters and
single returned project ID. The existing project-specific backend remains
`things_url_add_project`, using one `things:///add-project` request.

UTF-8 percent encoding preserves reserved characters, Unicode and multiline notes.
Validated exact tag names are comma-joined before encoding. Deadline is serialized
separately from scheduling; no `when`, child or reveal parameter is emitted.
Callback URLs retain independent success/error/cancel paths, a random 64-hex
correlation nonce and a reserved loopback port. The gated AppleScript dispatcher
accepts the project command only. No fallback or post-creation repair exists.

Before dispatch: validate the entire normalized request, acquire the existing
process-local attempt slot/shared service write lock, check bounded exact project
names and ambiguous Logbook project wrappers, uniquely resolve every requested
tag, check field/area support and local dispatcher availability. Tags and duplicate
eligibility are rechecked immediately before the single dispatch. Any required
failure dispatches nothing. Preflight is not an atomic reservation.

Preserved bounds: request 100,000 bytes; preview/private receipt 350,000 bytes;
public response 500,000 bytes; native detail response 200,000 bytes; duplicate
scan 500 combined candidates / 2,000,000 UTF-8 title bytes; callback receiver
60 seconds / HTTP request 8,192 bytes / parser target 4,096 characters; native
subprocess 20 seconds / Apple Event 15 seconds / dictionary 10 seconds; cooperative
attempt 300 seconds with 180-second admission reserve. One process-local project
attempt, no queue. No production timeout or response-budget assertion was raised.

Only the callback-returned stable ID may establish creation identity. Verification
requires exactly one application project, actual `tspt` class, matching exact ID,
exact title and full notes, the correct observed unordered tag set, exact deadline,
open status, an explicitly fetched absent direct area and zero child tasks.
Omitted optional values must match fetched defaults. Generic `tstk`/`tslt` wrappers,
missing/malformed properties and failed reads cannot prove success. Content and
organization outcomes remain distinct; unexpected area/children can preserve
content verification while failing organization verification.

Observed tags do not establish direct-versus-inherited provenance. Equal sets are
only observed-set evidence; unexpected tags fail verification without compensating
edits. Sequential observations cannot attribute an actor or establish an atomic
cross-device state.

A callback alone is insufficient. An acknowledged ID with a mismatch, unavailable
read or conflicting callback becomes `accepted_unverified`, retaining the valid
private recovery ID/receipt. Unconfirmed dispatch or missing/error/canceled callback
remains unknown. Duplicate callbacks dispatch nothing again. No automatic retry,
fallback, compensation, cleanup or title-based identity reconstruction runs.
Receipts are private response data the caller must retain, not a durable journal.

## Verification

**Final full suite: 868 tests = 833 baseline + 35 new tests, in 55.124 seconds.**
No failures, errors or skips. Focused runs, subtests and MCP checker cases are
not added to that count. An earlier full pass took 59.969 seconds; the final
55.124-second pass reverified the externally advanced HEAD without adding to
the count. The full suite includes single/batch task creation,
collection/project reads, notes search/sorting, Logbook lifecycle, manual
editing/clear-deadline/cancellation/movement, recurrence safeguards, scheduling
restrictions and native startup without Shortcuts.

| Command / check | Result |
| --- | --- |
| `THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q` | PASS: 868 tests |
| `PYTHONPATH=tests THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest test_expanded_project_creation test_project_containers test_native_mcp_startup test_capabilities -q` | PASS: 131 focused tests, not double-counted |
| `PYTHONPATH=tests THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest test_handoff test_logged_handoff test_manual_clear_deadline test_manual_cancel test_manual_move test_project_creation test_url_creation test_expanded_project_creation test_project_containers -q` | PASS: 294 creation/callback/handoff regressions, not double-counted |
| `scripts/check_mcp.py --fake` | PASS |
| `scripts/check_workspace.py --fake` / `check_lifecycle.py --fake` | PASS |
| `scripts/check_batch.py --fake` / `check_sorting.py --fake` / `check_ui.py --fake` | PASS |
| `scripts/check_capabilities.py --fake` / `check_projections.py --fake` | PASS with inherited incomplete subcontrols below |
| `scripts/check_scheduling.py --fake` / `check_scheduled_creation.py --fake` | PASS with inherited semantic gaps below; scheduled execution blocked |
| `scripts/check_batch_creation.py --fake` | PASS |
| `scripts/check_project_creation.py --fake` | PASS: all eight field subsets, read-only rejection, typed success, callback uncertainty and acknowledged mismatch |
| `THINGS_ALLOW_WRITES=false .venv/bin/python scripts/check_capabilities.py --live` | PASS: fresh production stdio, matching schemas, stable identity, 19 tools / 59 descriptors / writes false; no task calls |
| `.venv/bin/python -m compileall -q src tests scripts` | PASS |
| `/usr/bin/osacompile -o OUTPUT.scpt INPUT.applescript` for all eight repository AppleScript files | PASS, compile only |
| `sh -n scripts/run_mcp.sh` | PASS |
| `.venv/bin/python scripts/check_docs.py` | PASS: 53 Markdown files |
| `git diff --check HEAD` | PASS |

Every synthetic checker command above uses `.venv/bin/python`. Exact output and
commands are retained in ignored `.local/tranche31/` logs. Additional focused
creation/callback/manual-handoff regression results are recorded there without
adding them to 868.

The first focused run failed 35 new fixtures because startup diagnostics tried
Git under the forbidden-subprocess guard. The fixture now supplies synthetic
revision evidence while keeping real subprocess/socket access forbidden. A second
run exposed two new assertions expecting `INVALID_INPUT` where the established
contract returns `UNSUPPORTED_FIELD`; the exact existing error codes are now
asserted. The focused and full suites then passed. Production validation and
safeguards were not weakened.

Inherited incomplete controls: empty synthetic Inbox cannot establish positive
notes projection; scheduling UI Start/When equivalence, day rollover and a known
repeating-instance control remain incomplete, and activation filtering is not
implemented. Synthetic UI comparison is not a live navigation acceptance. Live
combined-field creation, area placement and human movement remain untested.

Historical compatibility hashes remain unchanged through explicit normalization
of only authorized extensions. A new exact hash independently locks all eighteen
other Tranche 30 tool definitions. No old assertion/hash value was relaxed.

## Live read-only evidence and registered status

Registered discovery found seven existing projects and five tags. Fresh source
reads independently confirmed the unique existing tag `Pending` with ID
`BULfa35PCAn1LtsmBA6A2u`. A typed existing-project inspection confirmed one genuine
`tspt` project, ID `2uDXRQbE2yYDPieXMsyZU8`, with twelve children. This existing
project is identity/read evidence, not a new empty-project acceptance control.

After the full suite and synthetic checks, all eight final field-subset previews
passed against real existing Things records. Each normalized request retained
all fields, had zero exact-name/ambiguous history matches, `tags_verified=true`,
only `READ_ONLY`, `supported_for_execution=true` and `mutated=false`. An existing
project-name duplicate control reported `PROJECT_NAME_EXISTS`. Before/after
project/tag collection summaries agreed. Guards recorded zero mutation entries,
zero URL dispatches, zero callback receiver entries and zero socket entries.
No navigation/reveal method was called. Private live evidence and the complete
proposal preview are saved under `.local/tranche31/`.

Fresh source service identity: `15eb69791e2a6e29a6f066e06dff7ca5`, started
`2026-11-18T06:31:25.772413+00:00`. This and the fresh production stdio diagnostics
are source evidence, not registered-client acceptance.

The actual registered MCP still reports `tranche30.0`, 19 tools, 59 descriptors,
writes false, instance `2f04a513dbb2b39955527d8a0e1a7941`, started
`2026-11-18T06:08:54.993782+00:00`. Two final calls agreed on identity
and schema and reported `disk_changed_since_start=true`. Its startup revision is
`c36993c55e5b750a7bf783e94ef39a8104a66e28`, dirty at startup. Disk hashes are not
loaded-code identity. The Tranche 30 checkpoint remains accepted; Tranche 31
requires restarting the intended Codex CLI client/its owned MCP connection and
fresh registered acceptance. No process was killed or registration rewritten.
The registered absolute console launcher still uses this checkout's `.venv`,
with persistent `THINGS_ALLOW_WRITES=false`.

## Exact future live acceptance — approval required, not executed

First accept registered Tranche 31 after a client restart, retaining disabled
writes. Re-preview the exact request below and recheck uniqueness/tag eligibility
immediately before any separately approved execution. Only an independently
authorized process may opt in locally; do not change persistent MCP configuration.
No prior title-only/task/batch approval authorizes this creation.

Complete final source preview:

```json
{
  "operation": "create_project",
  "outcome": "preview",
  "id": null,
  "normalized_request": {
    "fields": {
      "title": "Things3 Everywhere Tranche 31 acceptance — 20261118T063128Z — 0529e7",
      "notes": "Tranche 31 native project creation acceptance.",
      "tags": [
        "Pending"
      ],
      "deadline": "2026-12-10"
    }
  },
  "creation_backend": "things_url_add_project",
  "backend_limits": {
    "notes_characters": 10000,
    "request_bytes": 100000
  },
  "expected_properties": {
    "title": "Things3 Everywhere Tranche 31 acceptance — 20261118T063128Z — 0529e7",
    "notes": "Tranche 31 native project creation acceptance.",
    "tags": [
      "Pending"
    ],
    "deadline": "2026-12-10",
    "status": "open",
    "area_id": null,
    "child_count": 0
  },
  "preflight": {
    "duplicate_scope": "application_projects_and_logbook",
    "tags_verified": true,
    "unclassified_history_matches": 0,
    "exact_name_matches": 0,
    "area": null
  },
  "execution_blockers": [
    "READ_ONLY"
  ],
  "supported_for_execution": true,
  "verification_requirements": [
    "exact_returned_id",
    "unique_application_project",
    "actual_project_class",
    "exact_title_notes_tags_deadline_open_status",
    "direct_area_relationship",
    "zero_child_tasks"
  ],
  "mutated": false,
  "retry_safe": false,
  "authorization": "Separate approval of this exact project request, process-local THINGS_ALLOW_WRITES=true and execution=execute. Preview grants no approval.",
  "semantics": "Sequential non-atomic preflight and exact-ID readback; no title reservation or cross-process exactly-once guarantee. Unfiled area absence is a required observed postcondition, not inferred from omitted area-id. No children or scheduling parameters are sent.",
  "recovery": "Keep the private receipt and exact returned ID. Inspect that ID read-only. Unknown creation without an ID requires human inspection. Never retry, fall back, compensate, delete or substitute a title. Any new attempt requires separate approval."
}
```

Exact future tool: `things_create_project`. Exact future execution request:

```json
{
  "fields": {
    "title": "Things3 Everywhere Tranche 31 acceptance — 20261118T063128Z — 0529e7",
    "notes": "Tranche 31 native project creation acceptance.",
    "tags": [
      "Pending"
    ],
    "deadline": "2026-12-10"
  },
  "execution": "execute"
}
```

Verification contract: preserve the full private integrated response and returned
ID. Require exactly one actual `tspt` project with that exact ID; the title,
notes, observed tag set and deadline above; open status; fetched no direct area;
zero children. Independently invoke the existing read-only
`scripts/check_created_project_container.applescript`, passing
`{"project_id":"CALLBACK_RETURNED_ID","fields":EXACT_FIELDS_ABOVE}` as JSON on
stdin. That separate reader must agree on identity, title, notes, tags, deadline,
status, area and zero children. Optional collection read/project query observations
may corroborate the same ID; no title search may substitute another ID.

Stop on timeout, dispatch uncertainty, missing/malformed/conflicting callback,
missing ID, failed read or any property mismatch. Preserve the receipt and valid
ID; inspect only that exact ID read-only. If no ID exists, require human inspection.
Do not retry, reconstruct identity by title, fall back, repair, compensate or delete.
Another attempt needs separate approval. The pending Tranche 30 movement is an
independent approval boundary and has not been executed.

## Changed files relative to the entry snapshot

Source:

- `src/things3_everywhere/capabilities.py`
- `src/things3_everywhere/diagnostics.py`
- `src/things3_everywhere/project_creation.py`
- `src/things3_everywhere/tools.py`

Synthetic checks:

- `scripts/check_capabilities.py`
- `scripts/check_project_creation.py`
- `scripts/check_scheduling.py`

Tests:

- `tests/contract_fixture.py`
- `tests/project_container_fixture.py`
- `tests/test_batch_creation.py`
- `tests/test_expanded_project_creation.py`
- `tests/test_lifecycle.py`
- `tests/test_native_mcp_startup.py`
- `tests/test_project_containers.py`
- `tests/test_protocol.py`
- `tests/test_sorting.py`

Documentation:

- `README.txt`
- `docs/capabilities.md`
- `docs/manual-handoff.md`
- `docs/operations.md`
- `docs/project-creation.md`
- `docs/tranche-15-roadmap.md`
- `docs/tranche-31-report.md`

The full source change is limited to four Python files. Test schema-version
expectations were advanced to 31; golden compatibility hashes were preserved.
All previous unpublished source/tests/reports remain present. New report and
regression coverage are included above. No historical receipt or report was edited.

## Next scope and stop boundary

Tranche 31 is source-ready. No Things data mutation or UI navigation was dispatched;
no creation receipt exists for the proposed live request. No Tranche 32 code was
started. Recommended Tranche 32 scope: fresh registered Tranche 31 acceptance,
then one separately approved all-fields project creation with integrated and
independent exact-ID verification. Keep areas, scheduling, unsupported native
reads and automatic existing-task edits deferred. Live human movement remains
pending its own separate approval.
