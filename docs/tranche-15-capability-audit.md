# Tranche 15 — MCP capability audit

Audit date: 2026-11-16. Recommendation: expand bounded public-interface discovery
first, beginning with scoped notes search. Recurrence is a separate track, not a
dependency of ordinary reading, search, navigation or already-authorized creation.
This tranche changes documentation only. See the [ranked roadmap](tranche-15-roadmap.md)
and [upstream source comparison](tranche-15-upstream-comparison.md).

Current native MCP direction (2026-11-18): the Tranche 27/27B Shortcuts bridge is
abandoned. No manually constructed Apple Shortcut is required. Source restores
`tranche26.0`, nineteen tools and 59 descriptors through the existing AppleScript
and Things URL interfaces. The registered rollback still needs a fresh client.
Historical Tranche 25 batch and Tranche 26 registered/title-only project live
acceptance and private receipts remain preserved. See [removal evidence](native-mcp-restoration.md).

Original Tranche 27 direct-area acceptance remains pending for an eligible area.
Checklist, heading, authoritative Start/When and direct-tag provenance reads are
unsupported/deferred until a supported native method needs no user-built helper.
The former G19 bridge is not an active roadmap dependency. Scheduling and
recurrence safeguards remain unchanged. Next recommendation is Tranche 28/G20
manual clear-deadline verification; no implementation begins in this removal.

Historical Tranche 25 addendum (2026-11-17): **REGISTERED TRANCHE 24B ACCEPTED** in
the actual Codex MCP: `tranche24b.0`, seventeen tools, 55 descriptors, stable
identity and disabled writes. Scheduling previews and their safety contracts
passed without dispatch. Source `tranche25.0` has eighteen tools / 57 descriptors
and adds `things_create_tasks` for up to five tasks. All-item preflight reuses
singular validation; execution reuses singular dispatch and exact-ID verification
sequentially, stopping on every nonverified result with receipts and unattempted
remainder. No retries/repairs/rollback. Scheduling and area execution stay blocked;
ordinary Inbox/project batches do not depend on recurrence or Start verification.
Read-only source previews passed; batch execution is synthetic-only. Registered
Tranche 25 and a separately authorized exact live batch remain pending. See
[Tranche 25](tranche-25-report.md). Tranche 26 was not started.

Historical Tranche 24B addendum (2026-11-17): **REGISTERED TRANCHE 24A ACCEPTED** in the actual
client: `tranche24a.0`, seventeen tools, 54 descriptors, disabled writes, stable
identity, and matching activation projections across queries/details/batches.
Six existing read-only controls covered dated and missing values and independent
notes/defaults. Raw activation still does not establish authoritative Start/When.

Source `tranche24b.0` retains seventeen tools and adds one `create.scheduled`
descriptor (55 total). Optional creation `fields.when` accepts `today` or an exact
calendar date for previews and pure URL construction. Every scheduled execution
remains blocked by `SCHEDULING_UNVERIFIED`; omitted destination is preserved as
no URL `list-id`, not an Inbox promise. Explicit Inbox conflicts with scheduling.
The original control used a custom native `make ... at beginning of list "Today"`,
with no URL or `when` parameter. Its read-back did not establish Today placement.
It remains unchanged. Historical reports and receipts are preserved.

Readiness is **B — partially ready**: syntax, encoding, routing and synthetic
verification dimensions exist; no validated supported Start reader is integrated.
A supported native exact-ID Start verifier remains deferred; the former helper
approach is abandoned. No live scheduled creation test is proposed.
See [Tranche 24B](tranche-24b-report.md) and
[scheduling observations](scheduling-observations.md). Recurrence remains an
independent restriction on existing-task changes. No later tranche is started.

## Historical audit baseline and evidence boundaries

Original checkout: `/Users/gongahkia/Desktop/coding/projects/things3-everywhere`,
branch `main`, initially clean at `fc64ca39fb9a5a3b3f27d80377f5efa5da4fb802`.
Repository instructions, manifest, scripts, CI, tools/handlers, adapters,
validation, workspace/pagination, handoffs, transports and reports were reviewed.
Python 3.11.16 and the frozen dependencies were preserved. Installed Things is
3.24.1, build 32401504; its public scripting dictionary was inspected read-only.

The active suite passes **278 tests**. Tranche 14.3's separate **312-test** result
is historical evidence supplied for the isolated worktree, not this checkout's
baseline. That worktree was not opened, modified, merged or retested for this audit.
Its experimental SQLite reader remains unintegrated, disabled by default and
live-unvalidated; WAL rejection and candidate-only nonrecurrence remain limitations.
No live private database was accessed.

The actual registered MCP exposes thirteen tools, schema `tranche12.6`, writes
disabled. Its startup revision predates current HEAD; source drift is true and
its preparation description lacks Tranche 14's richer preview. Reconnection is
needed to load those changes. Historical registered acceptance at Tranche 12.6
does not establish loaded equivalence with current source. No configuration was
changed, reconnect forced or handoff session consumed during this audit.

Evidence labels below:

- **I/S**: implemented in active source / covered synthetically. `Y/Y` does not
  imply every input combination is accepted live. `—/—` means missing, not tested.
- **Live**: historical receipts or bounded audit observation, explicitly scoped.
- **Reg**: callable through the current registered tools, not a claim that current
  source enhancements are loaded. `P` means a preview only; `M` means manual flow.
- **M/R**: mutation / recurrence dependency. `N/N` is read-only and independent;
  `UI/N` changes navigation only; `H/N` is a human edit with MCP reads; `Y/block`
  is automatic existing-item execution requiring unresolved eligibility.
- `AS` = public AppleScript, `URL` = public Things URL scheme, `SC` = public
  Shortcuts. A public parameter is not itself a verified mutation contract.

## Complete current-tool inventory

All input objects reject unknown arguments. Schemas are in
[tools.py](../src/things3_everywhere/tools.py); dispatch maps these to the named
service methods. Exact IDs accept 1–128 ASCII letters/digits/dot/underscore/hyphen.
Execution defaults to preview. No raw script, SQL, token or safety-override argument
is exposed. Restored source has nineteen tools at `tranche26.0`; the currently
running registered process can retain an earlier loaded schema until reconnect.
The table below reflects source; the historical audit baseline above is preserved.

| Tool → service handler | Input/defaults | Actual contract |
| --- | --- | --- |
| `things_today` → `today` | limit 50 (1–100), include_notes false | Actual Today; tasks/count/has_more; no cursor. |
| `things_inbox` → `inbox` | Same | Actual Inbox; same response shape. |
| `things_search` → `search` | Required query 1–500 chars; same limit/notes flags | Open titles only, not notes/history; native contains. |
| `things_get_task` → `get_task` | Required id; include_notes true; include_parent false | One exact ordinary task; optional source notes exclusion and direct parent IDs. |
| `things_create_task` → `create_task` | Required fields.title; optional notes/tags/deadline; preview/execute; optional destination kind/id, default Inbox | One task; Inbox AS, project/area URL; destination and field-specific execution restrictions. |
| `things_create_tasks` → `create_tasks` | 1–5 distinct-title requests, each with fields and optional destination; preview by default | All-item preflight; sequential singular creation/verification; Inbox/project execution only, scheduling/area blocked; partial receipts and stop on first nonverified item. Synthetic execution only. |
| `things_create_project` → `create_project` | Required title; optional notes/tags/deadline/area validate in preview; default preview | Title-only unfiled execution subset; typed exact-ID verification; optional fields/area blocked; separate approval and process-local opt-in. Historical title-only live acceptance preserved. |
| `things_update_task` → `update_task` | Required id and nonempty fields among title/notes/tags/deadline; preview/execute | Replacement preview; automatic execution recurrence-blocked. |
| `things_complete_task` → `complete_task` | Required id; preview/execute | Completion preview; automatic execution recurrence-blocked. |
| `things_prepare_manual_change` → `prepare_manual_change` | id; rename/replace_notes/change_deadline/complete; string value except complete | Fifteen-minute process-local snapshot with current/proposed values; no automatic edit. |
| `things_reveal_manual_change` → `reveal_manual_change` | session_id | Explicitly approved one-shot UI reveal; rechecks baseline; no data edit. |
| `things_verify_manual_change` → `verify_manual_change` | session_id | Consumes on every attempt; exact-ID active/Logbook comparison; no edit. |
| `things_server_info` → `server_info` | Empty object | Runtime/source/capability/session diagnostics; no task reads or UI action. |
| `things_get_collection` → `get_collection` | kind project/area, exact id, include_notes false | Registered Tranche 17; typed public properties; project notes opt-in; area live acceptance incomplete. |
| `things_list_collections` → `list_collections` | Required builtin/project/area/tag kind; page_size 25 (1–100); cursor | ID/name metadata and typed relationships; stable-ID pages; no notes. |
| `things_query_tasks` → `query_tasks` | Required scope kind/id; optional title/notes/status/tags/deadline filters; page_size 25; include_notes false; cursor | Explicit scope, AND filters, bounded scan and notes projection; fingerprinted page continuation. Registered Tranche 22 includes notes filtering, lifecycle windows/projection and deterministic sort modes. |
| `things_get_tasks` → `get_tasks` | 1–25 distinct exact IDs; notes/parent false | Ordered bounded ordinary-task outcomes; source notes opt-in; no UI action. |
| `things_show_item` → `show_item` | task/project/area kind and ID; execution preview | Typed preview or explicitly approved one-attempt UI show; no data edit, title fallback or handoff token. |
| `things_get_selected_tasks` → `get_selected_tasks` | include_notes false | Zero to 25 exact typed selected ordinary tasks, UI-dependent/non-atomic; no activation, project wrappers or partial truncation. |

Field validation further restricts title to 500 characters, tags to 25 distinct
existing names, ISO local deadline dates, and notes to backend-specific bounds.
Title is required for creation; null deadline clearing is rejected. Task creation
accepts fields.when for preview only; scheduled execution is blocked. Proposed
deadline strings in query schemas are validated in Python even
though their JSON schemas do not encode full calendar validity. Preview and
execute use the same public tool; annotations label mutation-capable tools as
destructive/non-idempotent. Handoff and cursor operations are also non-idempotent
because they consume local state; read-only annotation does not waive UI approval.

## Official-interface coverage

The [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
and installed dictionary expose collections, identity, content, lifecycle dates,
parent relations, tags and navigation. `project` inherits `to do`; `selected to do`
is another subclass. There is no installed heading/checklist class or public
recurrence/series property. `activation date` is readable but must not silently
be equated with every UI/Shortcuts scheduling concept.

The [URL specification](https://culturedcode.com/things/support/articles/2803573/)
offers richer creation, scheduling, checklist and heading placement, new projects,
JSON batches and navigation. Existing-item updates require a token and have
repeating-item restrictions. Callbacks identify affected objects; they do not
replace content, kind, placement or lifecycle verification.

The [Shortcuts specification](https://culturedcode.com/things/support/articles/9596775/)
adds heading and checklist access, Start properties and distinct direct/inherited
tag projections. These remain official-interface comparison facts, not delivered
MCP capabilities or an active integration plan. No user-installed helper is part
of this product direction. Do not adopt private JSON as a substitute. Historical
SC rows below record vendor API coverage; their native MCP read gaps remain
deferred, independently of completed Tranches 1–26.

### A. Task reading and discovery

| Feature | Official route | I/S | Live evidence | Reg | M/R | Remaining limit / gap |
| --- | --- | --- | --- | --- | --- | --- |
| Today | AS list | Y/Y | Tranche 11; audit query succeeds, currently empty | Yes | N/N | Legacy 100-result convenience call; workspace pages available. |
| Inbox | AS list | Y/Y | Prior live reads | Yes | N/N | Same legacy pagination limit. |
| Upcoming | AS list | Y/Y | Tranche 11 read acceptance | Yes via query | N/N | No schedule projection or date grouping. |
| Anytime | AS list | Y/Y | Tranche 11 read acceptance | Yes via query | N/N | Not an all-open-task substitute. |
| Someday | AS list | Y/Y | Tranche 11 read acceptance | Yes via query | N/N | Use actual list membership, not guessed start/status rules. |
| Logbook | AS explicit list | Y/Y | Tranche 11; audit page succeeds | Yes via query | N/N | 500 native candidates after an explicit lifecycle window; no unlogged-completion union. |
| Completed tasks | AS status + history | Y/Y | Manual completion/Logbook receipts | Yes | N/N | Tranche 18 source: explicit Logbook, matching status and paired half-open local-date window; registered 18 pending. |
| Canceled tasks | AS status + history | Y/Y | Status semantics synthetic; live canceled-positive filter not established | Yes | N/N | Tranche 18 source: distinct canceled status/window; live canceled control unavailable, registered 18 pending. |
| Single task, stable ID | AS exact reference | Y/Y | Prior same-ID readbacks | Yes | N/N | Tranche 17 ordinary-task guards; project/area details use typed collection getter. |
| Status | AS status | Y/Y | Historical open/completed observations | Yes | N/N | Does not establish recurrence eligibility. |
| Notes | AS notes | Y/Y | Read and manual replacement receipts | Yes | N/N | Detail includes notes; workspace page opt-in; Tranche 16 bounded notes filter registered. |
| Deadline | AS due date | Y/Y | Creation/manual date-only receipts | Yes | N/N | Deadline, not scheduling/start date. |
| Project/area task parents | AS parent IDs | Y/Y | Tranche 17 direct-project detail pass; positive area control absent | Query and optional task detail | N/N | Tranche 18 Logbook filters match observed relationships only; historical positive parent retention unverified. |
| Scheduling/activation date | AS activation date; SC Start | —/— | No bridge-level live acceptance | No | N/N | G10: define semantics and nullable values before filters. |
| Creation/modification dates | AS properties | Partial/Y | Modification stamp used internally for cursor checks | No public date projection | N/N | Not available for activity reviews; do not substitute creation for completion. |
| Completion/cancellation dates | AS documented properties | Y/Y (18 source) | Completion date/window/pagination pass; canceled live control incomplete | Pending registered 18 | N/N | Paired local-date bounds, explicit status and Logbook; no date substitution. |
| Observed task tags | AS tags collection | Y/Y | Combined creation observed-set receipt | Yes | N/N | Direct/inherited equivalence unestablished. |
| Direct versus inherited tags | SC separate projections, outside native MCP scope | —/— | No native provenance reader | No | N/N | Deferred; AS observed-set filtering remains useful. |
| Checklist text/state | SC Item; no AS class here | —/— | None | No | N/N | Deferred native read gap; no stable checklist-item-ID contract assumed. |
| Recurrence | UI and incomplete public signals | Unknown/Y boundary tests | 14.1/14.2: positive UI copy signal, no stable-ID binding | Unknown only | N/separate | No public nonrecurrence proof; private inspector is isolated. |
| Pagination | Local cursor over public scope | Y/Y | Tranche 11 continuation acceptance | Yes | N/N | Page 1–100; 500 scanned candidates; 2 MB summaries; five minutes/eight walks. |
| Large collections | AS native status/date predicates | Y/Y bounded | Tranche 18: 6 native candidates from 347 Logbook items; 499/500/501 and selective larger scopes synthetic | Pending registered 18 | N/N | 500 native candidates after date window; other filters after cap; structured overflow. |

### B. Search and filtering

| Feature | Official route | I/S | Live evidence | Reg | M/R | Remaining limit / gap |
| --- | --- | --- | --- | --- | --- | --- |
| Legacy title search | AS name contains + open status | Y/Y | Prior live search acceptance | Yes | N/N | Max 100, no cursor; native contains semantics. |
| Scoped title substring | Public scope + local Unicode comparison | Y/Y | Tranche 11 positive title filter | Yes | N/N | Case-sensitive; differs from legacy search semantics. |
| Notes search | AS notes in bounded scope | Y/Y (16) | Fresh-server Upcoming positive/negative, combined title/status and page projection pass; live project and multi-page controls incomplete | Pending reconnect | N/N | Searches before pagination; 100 prefiltered notes, 20k characters each, 512 KiB UTF-8. Summaries by default; candidate-note digest continuation. |
| Tag search | Public observed tags | Y/Y | Positive inherited/direct semantics not live established | Yes via query | N/N | AND exact names only; no inherited expansion, no OR/NOT. |
| Project search | AS typed project scope | Y/Y | Audit selected-project query succeeds | Yes | N/N | Active collection intersection; does not search logged-only children. |
| Area search | AS typed area scope | Y/Y | Installed interface exposes zero areas | Yes | N/N | Direct tasks only; not project roll-up. |
| Status filter | AS statuses + local filter | Y/Y | Open/completed historical evidence | Yes | N/N | Scope still determines active/history eligibility. |
| Deadline bounds | AS date projection + local comparison | Y/Y | Positive bounds primarily synthetic | Yes | N/N | Inclusive local dates; no matches for missing deadline. |
| Schedule-date bounds | AS activation/SC Start after semantics validation | —/— | None | No | N/N | G10. |
| Completed/canceled title search | AS Logbook + current title filter | Y/Y | Logbook read live; positive combined search not separately accepted | Query only | N/N | Legacy search excludes history; Tranche 18 query windows support periods. |
| Combined filters | Bounded public scope + AND | Y/Y | Tranche 11 partial positive controls; notes combinations synthetic in 16 | Yes; notes pending reconnect | N/N | Tranche 18 adds lifecycle windows and exact observed project/direct-area IDs within Logbook; original historical assignment unsupported. |
| Sorting | Local projected fields | Y/Y | Tranche 22 source SDK; see current report for controls/gaps | Default only until reconnect | N/N | Nine modes, stable-ID ties, bounded filter/sort/page pipeline; G08. |
| Pagination of matches | Local cursor | Y/Y | Historical continuation live | Yes via query | N/N | Rescans scope on each page; no persistent snapshot. |
| Efficient exact-ID batch | Public guarded references | Y/Y | Tranche 21: synthetic 25-ID and live open/project/Logbook comparisons | Pending registered 21 | N/N | Max 25; ordered outcomes, notes off, optional parents, bounded non-atomic reads. |
| Cross-scope/global discovery | Several explicit public scopes | Agent orchestration only | No unified acceptance | No unified tool | N/N | G26: bound, deduplicate and declare scope coverage; no implicit Logbook/Trash. |

### C. Task creation (distinct from creating a project container)

| Feature | Official route | I/S | Live evidence | Reg | M/R | Remaining limit / gap |
| --- | --- | --- | --- | --- | --- | --- |
| Inbox task | AS make | Y/Y | Historical accepted creation | P; execute gated | Y/no existing-task gate | Title required; process opt-in and explicit execute required. |
| Task in existing project | URL add by exact list ID | Y/Y | Title-only and one combined-fields acceptance | P; execute gated | Y/no existing-task gate | Preserve single dispatch and independent placement verification. |
| Direct-area task | URL add | Y/Y title only | Live placement untested; zero eligible areas | P; execute gated | Y/no existing-task gate | Optional fields preview-only; G14. |
| Task title/notes | AS or URL | Y/Y | Inbox and project receipts | P; execute gated | Y/no existing-task gate | Title ≤500; notes Inbox 20k, URL 10k Unicode characters. |
| Existing tags on new task | AS/URL | Y/Y | One project observed-set acceptance | P; execute gated | Y/no existing-task gate | Existing unique names only; no new-tag creation or inheritance proof. |
| Date-only deadline | AS/URL | Y/Y | Combined project/manual receipts | P; execute gated | Y/no existing-task gate | Clearing unsupported; area optional field not executable. |
| Scheduling date | URL when; AS schedule for new ID | —/— | None | No | Y/no existing-task gate | G11; verify independently from deadline. |
| Reminder/evening placement | URL/SC | —/— | None | No | Y/no existing-task gate | G27; public read-back semantics unresolved here. |
| Checklist on new task | URL/SC | —/— | None | No | Y/no existing-task gate | G15; execution needs public checklist verification, not merely callback success. |
| Existing heading placement | URL/SC | —/— | None | No | Y/context review | G16; URL may ignore invalid heading; typed heading read-back missing. |
| Multiple new tasks | Repeated add or URL JSON | Agent loops; per-item Y/Y | No batch live acceptance | Repeated tool calls | Y/no existing-task gate | G12: partial outcomes, never retry uncertain items or compensate. |
| Preview | Local validation/public destination read | Y/Y | Registered preview and no-change evidence in 13 | Yes | N/N | Not a lock, permission grant or execution receipt. |
| Callback + exact-ID verification | URL callback + AS read | Y/Y | Project content/direct-parent receipts | Integrated | Y/no existing-task gate | Callback loss remains uncertain; no exactly-once guarantee. |

### D. Projects, areas and organization

| Feature | Official route | I/S | Live evidence | Reg | M/R | Remaining limit / gap |
| --- | --- | --- | --- | --- | --- | --- |
| List projects | AS projects | Y/Y | Tranche 11 and audit | Yes | N/N | Active application projects, excludes logged-only discovery. |
| Project status/area ID | AS inherited properties | Y/Y summary | Historical public collection reads | Yes | N/N | Not a full project detail record. |
| Project notes/deadline/detail | AS project properties | —/— | No detail endpoint acceptance | No | N/N | G02; do not pass projects through a task wrapper. |
| Direct project tasks | AS project to-dos + guards | Y/Y | Project query/placement receipts | Yes | N/N | Active-only intersection; heading completeness/grouping unverified. |
| Logged project discovery/history | AS Logbook/project collections | —/— | No logged-project control | No | N/N | G25; explicit history selection, not active discovery expansion. |
| New project container | AS make project / URL add-project | —/— | None in this bridge | No | Y/new object | G13; not the existing task-in-project capability. |
| Headings and heading membership | SC Item Type/Heading/Parent; URL placement | —/— | No native reader | No | Read N/N | Deferred; AS installed dictionary has no heading class. |
| Create headings | SC; URL nested new-project JSON | —/— | None | No | Y/context review | Existing-project structural edits need separate eligibility/scope assessment. |
| List areas | AS areas | Y/Y | Current empty result, not positive membership proof | Yes | N/N | Empty is available data, not unsupported API. |
| Area detail and roll-up | AS area properties + explicit projects | Partial/partial | No positive area control | Summary/direct only | N/N | G02/G26; inherited project tasks must not silently enter direct scope. |
| Create area/new tag | AS make | —/— | None | No | Y/new object | G17; verify new typed identity, duplicates and parent selection. |
| List tags/hierarchy | AS tags/parent tag | Y/Y | Current discovery succeeds | Yes | N/N | No usage counts or full provenance. |
| Tag usage/organization | Public scoped reads; AS tag changes | —/— usage/mutations | None | No | Read N/N; write Y/review | G18/G17; aggregate only declared coverage; global rename/reparent can affect many items. |
| Task/project/area navigation | AS show / URL show | Handoff-only Y/Y | Historical user-approved task reveal | M only | UI/N | G09; general navigation must not require a dummy edit handoff. |
| Selection context | AS selected to dos / SC selected items | —/— | No MCP exposure | No | N/N | G09; bounded explicit request, kind guards; never change selection to manufacture context. |

### E. Existing-item operations: individual eligibility

For every automatic existing-item operation below, precise typed identity,
operation-specific recurrence eligibility, explicit authorization, preconditions,
single dispatch and supported post-read are separate requirements. A token or
write opt-in alone satisfies none of the others. No automatic operation is enabled
by this audit. Manual edits remain a public-interface path independent of an
automatic recurrence classifier.

| Operation | Official route | Active implementation/testing | Live evidence | Reg state | Additional safety/verification boundary |
| --- | --- | --- | --- | --- | --- |
| Rename | AS/URL | Preview + manual Y/Y; execution blocked | Manual same-ID title change | P/M | Preserve notes/status/tags/deadline; G21 for automation. |
| Replace notes | AS/URL | Preview + manual Y/Y; execution blocked | Manual exact replacement | P/M | Distinguish omission, empty replacement and append; size/privacy limits. |
| Add/replace/remove tags | AS/URL/SC | Replacement preview; no manual tag operation | No manual provenance acceptance | P for replace | Existing-name validation and direct/inherited provenance remain separate gaps; G21 eligibility unchanged. |
| Change deadline | AS/URL | Preview + manual Y/Y; execution blocked | Manual date-only comparison | P/M | Deadline ≠ start; preserve status and unrelated fields. |
| Clear deadline | AS property removal/URL clear | Unsupported field/manual value | None | No | G20 manual extension first; clearing must be explicit and verifiable. |
| Reschedule | AS schedule / URL when / SC | Unsupported | None | No | G10 read semantics before G21 automation; manual extension later. |
| Move destinations | AS parents/move; URL list ID | Unsupported | Creation placement is not move acceptance | No | Verify source and destination, direct parent and lifecycle; project templates/children require attention. |
| Complete | AS status / URL/SC | Preview + manual Y/Y; execution blocked | Tranche 10 exact-ID Logbook acceptance | P/M | Verify completed, not canceled/disappeared; do not confuse task with cascading project completion. |
| Cancel | AS status / URL/SC | Unsupported | Synthetic status reading only | No | G20 manual path; cancellation date/status contract distinct from completion. |
| Delete to-do | AS delete / SC delete | Unsupported | None | No | G22 destructive policy, explicit exact-ID approval and Trash/read-back semantics; absence alone insufficient. |
| Delete project/area | AS/SC | Unsupported | None | No | Cascades may affect children; not an alias for task deletion; separate scope inventory and consent. |

All proposed automatic rows remain **G21/G22 P2**, not core-read prerequisites.
Existing task update previews are syntactic proposals, not an eligibility proof.
User-driven manual project edits would need a separate typed-project handoff;
weakening the task project-exclusion guard is not an acceptable shortcut.

### F. Agent usability

| Concern | Present evidence | State / next action |
| --- | --- | --- |
| Discoverability | Thirteen schema-defined tools; native enums/unknown-argument rejection | Good base; navigation, date and notes-search gaps are visible. G04 descriptors should explain per-operation reasons. |
| Defaults | Preview-first, read-only writes policy; explicit scope/history | Preserve; no automatic recurrence/permission setup. |
| Concision | Workspace notes off; structured JSON; CLI summary redaction | G06: avoid repeating full limitation strings and unnecessary fields; preserve identical structured/text semantics. |
| Unnecessary notes reads | Legacy Today/Inbox/search always call `taskRow`, which reads notes, then service strips output | Output privacy is preserved, but projection does not save underlying reads. Do not describe these as notes-unfetched. |
| Consistent identity/detail | Workspace has parent IDs; generic Task lacks them and does not enforce handoff kind guards | G02/G06; missing/unfetched must never become empty/clear values. |
| Structured errors | Fixed codes, sanitized exceptions, uncertainty/verification stages | Strong base; distinguish unsupported, empty, over-budget, unavailable and stale client. |
| Recovery | No automatic uncertain-write retry; expired/consumed handoffs stop | Preserve; avoid restoring sessions or title-based identity guesses. |
| Multi-step requests | Single operations have receipts; no batch executor | G12 explicit per-item ledger, stop on uncertainty, mark unattempted items; no rollback mutation. |
| Manual guidance | Source returns current/proposed requested values, exact ID, preserved fields | Tranche 14 source ready; registered instance stale. No live edit acceptance of the new preview was performed here. |
| Pagination efficiency | Fingerprinted rescans, page-only notes, eight process-local walks | O(pages × scope reads); measure before caching. G05/G07/G08. |
| Capability diagnostics | Server info exposes broad capability fields and write policy | G04: current write-disabled state is not a single feature-support label. |
| Language/runtime | English built-ins only, task-free lifecycle diagnostics | G24 localization; release/client marker G23. No speculative list IDs or source-hash claims of loaded-code equality. |

## Architecture assessment

Keep the current architecture. `tools.py` owns schemas/dispatch, `service.py`
coordinates policy and verification, `adapter.py` validates public transport
records, fixed AppleScripts receive JSON over stdin, `workspace.py` owns bounded
filtering/cursors, `url_creation.py` owns callback lifecycle, and `handoff.py`
owns one-use human sessions. This separation already supports incremental changes.

Strengths: frozen environment; real SDK synthetic stdio coverage; exact-ID and
kind guards on verification/workspace paths; localized failures instead of guesses;
bounded notes/cursors; privacy-preserving logs/errors; no persistent task cache;
single dispatch and no compensating mutations; independent content and placement
verification. Earlier failed AppleScript project creations remain failed receipts,
separate from later URL successes.

Necessary improvements, not a rewrite:

1. Add bounded notes matching inside WorkspaceReads, including note-sensitive
   cursor invalidation; never filter only the returned page and claim complete search.
2. Reuse the strong kind/membership checks for generic task details, and introduce
   a distinct collection-detail path for projects/areas. Do not coerce a project
   into Task because `project` inherits `to do`.
3. Add optional typed date/projection fields without changing the meaning of
   existing tuple positions or treating unrequested fields as empty strings.
4. Push supported selective predicates into bounded native reads where needed
   before the 500-result cap; retain time/byte limits and honest overflow.
5. Derive operation descriptors from existing policy/support decisions; do not
   create a second permission system or hand-maintained list that can authorize writes.
6. Keep new supported native interfaces inside the existing MCP installation.
   No user-authored helper is a dependency. The private recurrence experiment
   remains a separate, unintegrated track.

Current costs include per-item Apple Events for some project/area scans and full
rescans on each cursor page. Returned page size is not a bound on all backend work.
Large Logbooks can exceed 500 even when a requested recent subset is small. Do
not simply raise caps or replace the public reader with SQLite. Measure latency,
batch public property reads where possible, and use bounded predicate pushdown.

The callback machinery can support further creation commands, but each needs a
typed verifier and acceptance plan; a generic URL passthrough would lose the
current field/destination boundary. No new cache, queue daemon, HTTP service,
cloud connector or autonomous sub-agent launcher is required for the P0 roadmap.

## Operation-specific capability model (historical proposal)

This Tranche 15 proposal is implemented additively in Tranche 19; the
[versioned contract](capabilities.md) supersedes its proposed value names.
Historical audit tables below/above retain their original evidence scope.

Use independent dimensions: implementation state (`implemented`, `preview_only`,
`unsupported`, `isolated_not_integrated`), evidence (`synthetic`, `live_verified`,
`live_unverified` with receipt scope), requirements (write authorization,
experimental opt-in, manual action), and runtime availability/reasons. Include
operation + target kind + field combination, not just tool name.

| Example | Implementation/evidence | Requirements | Available now / explanation |
| --- | --- | --- | --- |
| Query Today | Implemented, live-verified | Ordinary read access | Available, even if result is empty; no recurrence gate. |
| Create project task with notes/tags/deadline | Implemented; one combined live acceptance | Explicit request, execute, process-local write opt-in | Preview available; registered execute disabled by READ_ONLY. |
| Direct-area optional fields | Preview-only; live-unverified | Future combination acceptance | Not executable, even with write opt-in. |
| Automatic rename / completion | Preview implementation; no safe live eligibility | Recurrence, transport, conflict and authorization gates | RECURRENCE_UNSAFE remains after write opt-in. |
| Manual completion | Implemented, historical live verification | Human edit; explicit reveal approval | Available; expiry/consumption/read failures can make a session unavailable. |
| Private recurrence read | Isolated, synthetic only | Future reviewed integration + experimental user opt-in | Not available through active tools; not permission to enable anything. |
| Checklist read | Unsupported in native MCP | Supported native readback not demonstrated; deferred | No helper setup is proposed; this does not assert Things lacks checklists. |
| Valid read with app unavailable | Implemented | Running app/Automation access | Temporarily unavailable; no data inference from failure. |

A descriptor may explain `READ_ONLY`, `RECURRENCE_UNSAFE`,
`UNSUPPORTED_CREATION_COMBINATION`, `NO_ELIGIBLE_DESTINATION`, `SNAPSHOT_LIMIT`,
`PERMISSION_DENIED` or session expiry. “Requires authorization” is a requirement,
never evidence that authorization has been granted. Empty areas do not make area
discovery unavailable. A stale client is a deployment condition, not a Things API
limitation. No descriptor, future classifier or preview overrides execution checks.

## Verification and remaining unknowns

- Full active suite: `THINGS_ALLOW_WRITES=false uv run --frozen python -m unittest discover -s tests -q`
  — PASS, **278 tests**, no failures/skips (19.097 seconds).
- Both established synthetic MCP/workspace checkers — PASS; thirteen tools,
  `tranche12.6`, writes disabled, stable synthetic instance.
- `uv run --frozen python -m compileall -q src tests scripts`,
  `sh -n scripts/run_mcp.sh` and `git diff --check` — PASS.
- `uv run --frozen python scripts/check_docs.py` — PASS, 30 Markdown files.
- Actual registered discovery: six built-ins, seven scanned projects (two returned),
  zero areas and five scanned tags (two returned). Read-only query pages passed
  for Today (empty), Logbook (two of 341 candidates) and one project (two of twelve).
  Notes were not requested, and no private content, IDs or cursors were printed in
  this audit's aggregate reports.
- No live creation, task edit, completion, cancellation, move, deletion, UI reveal,
  token retrieval, private database access or persistent configuration change.
- Third-party code was inspected but neither installed nor executed. No independent
  upstream live acceptance was performed; repository tests/claims are not that proof.

Unknowns include positive area behavior, heading membership completeness,
activation/Start equivalence, direct/inherited AS tags, checklist verification,
cross-locale behavior, API latency on large collections and concurrent/sync races.
Current inherited-tag and deadline filter positives are primarily synthetic; do
not infer broad live acceptance from a successful page read or creation receipt.
These gaps require focused acceptance, not a blanket halt to public read work.

Tranches 11–14.2 retain their original receipts; earlier stale-client and failed
placement reports were not rewritten. The isolated 14.3 track remains optional.
Only the three linked Tranche 15 audit/roadmap/comparison documents are added.
No implementation tranche, merge, commit, reset, clean or push was performed.

## Tranche 26 status addendum — 2026-11-17

Tranche 25 subsequently passed registered acceptance and one separately approved
live two-task project batch. Source `tranche26.0` adds `things_create_project`
(19 tools, 59 descriptors). Title-only unfiled project creation is implemented and
synthetically tested; optional content and exact area assignment remain
preview-only. Typed public project membership, content, direct area relationship
and zero children are required postconditions. No project creation has run live.
Current contract/evidence: [project creation](project-creation.md) and
[Tranche 26 report](tranche-26-report.md). Earlier tables describe their original
audit checkpoints. Fresh registered acceptance and separate exact-request approval
remain prerequisites to the proposed live control; recurrence guards are unchanged.
