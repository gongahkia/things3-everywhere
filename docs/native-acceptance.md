# Controlled native acceptance

Run native acceptance on the Mac with a dedicated fixture-scoped stdio
instance. Set up the private ledger before creation. Use exact-ID native
readback and the cleanup planner after success or failure.

## Fixture ownership and recovery

Use a disposable library or account for recurrence and destructive experiments. In a personal library obtain explicit approval for the run, its fixture location, and the proposed cleanup before creating anything. Use a dedicated test area or project. If a documented behavior specifically requires Inbox or another top-level location, record that exception and use exact IDs. Treat a title prefix as a visual aid. Every ownership decision requires its own exact identity and creation evidence.

1. Initialize a run in a private, persistent directory outside the repository. Replace the example library, producer and epoch with locally chosen identifiers for the actual fixture library and observation namespace. Use `personal` only for approved ordinary fixtures, or `synthetic` for offline tests.

   ```sh
   umask 077
   fixture_root="$HOME/Things3Acceptance"
   mkdir -p -m 700 "$fixture_root"
   .venv/bin/python scripts/native_fixture_ledger.py init \
     "$fixture_root" disposable fixture-library fixture-mac epoch-1
   ```

2. Save the returned run ID and ledger path. Prepare one entry before every creation, including the area or project, headings, checklist entries and actions that may generate a repeating copy. Record the exact new ID, kind, parent, template relationship and creation receipt as soon as known, before the next operation. For manual creation, record the exact-ID link taken from the item you just created and the action, time and expected parent. Preserve a callback or timeout receipt separately from any later confirming evidence. A missing receipt or ID stays unresolved. A same-title match cannot claim ownership.
3. After success, a failed assertion, or an exception, stop the test and enter the same teardown procedure below. On a later launch after an interruption, reopen the existing run directory and inspect the records before creating anything. In a crash gap, a prepared creation without an exact receipt is ambiguous, and a begun cleanup may have executed. Preserve both. Resume only the verification of an uncertain step, using fresh exact-ID evidence. Even a currently visible item does not authorize retry of a possibly dispatched cleanup.

### Offline ledger commands

The CLI performs local file operations only. To prepare entry `A1` after confirming the dedicated parent, save the first JSON below as `prepare.json`. After controlled creation, save the second as `receipt.json`, replacing the example IDs and receipt evidence. A root project or area uses a null parent. Use `outcome=ambiguous` with the original receipt when the ID cannot be established, omitting `ref` if none was returned. For a definitively rejected creation, record `not_created` and the evidence.

```json
{"event":"prepare","label":"A1","kind":"task","parent":{"kind":"project","native_id":"EXACT_PROJECT_ID"}}
```

```json
{"event":"receipt","label":"A1","outcome":"confirmed","ref":{"kind":"task","native_id":"EXACT_TASK_ID"},"evidence":{"method":"manual_create_then_copy_link","record":"A1 creation in local run log"}}
```

```sh
ledger='/replace/with/run/fixtures.sqlite3'
.venv/bin/python scripts/native_fixture_ledger.py record "$ledger" prepare.json
.venv/bin/python scripts/native_fixture_ledger.py record "$ledger" receipt.json
.venv/bin/python scripts/native_fixture_ledger.py show "$ledger"
.venv/bin/python scripts/native_fixture_ledger.py preview "$ledger" fresh-capture.json
```

An input capture contains `run_id`, the exact ledger `source` object, a new `capture_id`, and `items`. Each item contains `ref`, `scopes`, `identity_verified`, `parent`, `role`, `template`, `generation`, `children` and `generated`. The scopes are `active` and `logbook`, plus `repeating` for recurrence roles, each with `present`, `absent` or `unavailable`. Use `absent` only after a dependable exact-ID check in the stated scope. A capped query, query error, unsupported field, or missing coverage gives `unavailable`. Use null for incomplete child or generation inventories. Use an empty array only when the corresponding scope was completely checked and found empty. `role` is `ordinary`, `template`, `occurrence`, `unknown` or null. `generation` is `active`, `paused` or null. Enumerate generated objects that remain, and keep the links to past copies in their ledger records. A preview does not change the ledger and its candidates need confirmation immediately before any approved UI action. [Synthetic capture examples](../tests/test_fixture_ledger.py)

### Exact-ID manual teardown

1. Stop other fixture actors and suspend automation. Preview using fresh exact-ID checks against the local ledger. Verify the known creation receipt, entity kind, exact ID, current parent and where applicable the template link. Match the ID copied from the selected item before touching it. Check active views and Logbook, including canceled items and logged projects, plus Repeating for native recurrence fixtures. When a scope cannot establish exact identity, leave that step unresolved. [Getting IDs from Things](https://culturedcode.com/things/support/articles/2803573/#getting-ids) · [Things Logbook](https://culturedcode.com/things/support/articles/4001304/)
2. In the disposable recurrence run, check the template and the complete set of existing copies and project descendants before changing generation. Pause only the exact owned template when the effect is understood. Inspect the Repeating list again and verify that generation is paused before handling observed copies, including the children of generated projects. Take care with completion-relative fixtures because completing an occurrence can schedule a successor. Keep the template until every known descendant and copy is accounted for. If template or generated-copy coverage is unavailable, preserve the fixture and evidence for review. [Things repetition controls](https://culturedcode.com/things/support/articles/2803564/)
3. Work leaf-first, one item at a time. Before an approved action, save a `begin` event with the fixture `label`, `action` (`move_to_trash` or `pause_recurrence`) and a new `capture` object from the fresh read. Record it with the CLI. A duplicate response (`new: false`) requires reconciliation only. If using the approved Mac UI, select the single exact item and use its Delete command to move it to Trash where that behavior is established. Leave Things Trash intact. [Things deletion and recovery behavior](https://culturedcode.com/things/support/articles/2967034/)
4. Re-inspect both scopes after the action, including Repeating when applicable, with a new capture ID. Record a `verify` event with the returned `attempt` ID and new `capture`. For an already absent exact ID with full relevant coverage and no outstanding attempt, use `record_absent` with `label` and `capture`. Record discrepancies, failed actions and read limitations in the local run log. Keep uncertain attempts open through restart. No time-based retry is allowed.
5. Recheck a heading or container separately. The planner requires it to be empty across relevant active and Logbook contents and known child IDs to be verified absent. Foreign, unknown and ambiguous contents are blockers. Leave them untouched. A heading without a usable exact ID remains unresolved. A checklist row lacking a native ID is recorded as ambiguous under its exact task. Never target a row by text or position alone. If cleanup requires removing the whole task with its checklist, the operator must separately verify the task's exact ID and positively account for every row as run-created. Do this only in the isolated disposable library with separate authorization and record the evidence and outcome manually. Otherwise retain the task.

### Automated ordinary fixture control on the Mac

For an authorized run on Things 3.24.1 build 32401504, run
`.venv/bin/python scripts/native_fixture_campaign.py --run "$HOME/Things3Acceptance"`
with an existing private ledger root. The controller uses a separate stdio
instance to create one project and two ordinary to-dos. Exact owned IDs guard
the native lifecycle and Trash controls. It verifies changes through MCP reads
and keeps local cleanup evidence in the fixture ledger. The build-scoped
observer reads the live SQLite store through a read-only WAL snapshot and uses
only the known fixture IDs and their direct relationships. These observations
provide no general recurrence classification or production write authority.

The campaign records a correlated callback as a pending recovery ID. Only the
same typed ID with verified content and placement receives a confirmed
`verified_creation_readback` receipt. A crash, mismatch or missing readback
leaves the attempt unresolved. Older callback-only receipts cannot authorize
native controls or automatic Trash even if the old ledger says `owned`. Review
the original evidence manually and leave uncertain objects untouched. These
checks also run under optimized Python.

Use `--cleanup <ledger-path>` to reconcile an interrupted campaign. A journaled,
uncertain dispatch only receives fresh verification. The controller exits
nonzero if any authorized fixture remains unresolved. Things Trash is retained.

With `--run`, `--deadline-probe` uses one project and one task to check a
fixture-scoped MCP deadline update and independently verify native clearing with
`delete due date of targetItem`. The tested assignment-style clear returned
`-1700`. The `--move-probe` adds a second owned project and verifies a native
move through the production manual handoff. Positive placement is recorded in
the ledger before teardown. These probes establish fixture behavior only.

## A. Basic identity and lifecycle

Create two exact-ID fixtures with the same title in the owned project. Read both
IDs before changing either. Verify one completion and one cancellation, including
Logbook membership when native logging occurs. Use one synthetic missing ID as
the negative control. The automated Mac campaign covers these cases.

## B. Structure and recurrence

Prefer a disposable library for this stage. A personal-library recurrence run requires explicit approval with a recorded generation bound, existing stop controls, and an exact-ID teardown procedure. Record that review with the fixture's creation intent. For a generated item, record its ID and the evidence linking it to its template before changing or completing it. Record children of a repeating project as children of the exact template or occurrence project.

Mac build 32401504 can replace an ordinary task ID when Repeat is enabled.
Stopping can produce another ID for a detached copy. A generated to-do can be
live with `leavesTombstone=1`. Converting a project can instead retain its
original ID as an occurrence, link it to a new template project, and create a
second set of children. Confirm the full exact-ID inventory after each
transition. The individual project children in the control had no own repeat
rule or template link.

For headings on this build, a task can carry only a heading ID in the store.
The heading carries the project ID, and AppleScript reports the containing
project on the task. Inventory both direct and heading-mediated children
before project cleanup. An empty heading can remain linked to a project in
Trash even when the heading row itself has no Trash flag.

Keep fixture creation bounded and use the recorded generation controls.
Classify each template, generated occurrence and descendant from its own exact
record and project ancestry. An unavailable ID or relationship is inconclusive.

## Personal Mac · native reads

Run from the repository only when Things is installed on the authorized personal Mac and the fixture is ready. Confirm the app bundle path. Replace every `FIXTURE_…` placeholder with a ledger ID before submitting a command. Keep the private output directory for that run. `doctor` checks the bundle and dictionary. A read tests the actual Automation permission. Record a denial, missing app or unsupported dictionary and stop that phase.

```sh
umask 077
export THINGS_ALLOW_WRITES=false
app='/Applications/Things3.app'
export THINGS_APP_PATH="$app"
capture_dir="$(mktemp -d "${TMPDIR:-/tmp}/things-m6a.XXXXXX")"

/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Info.plist" > "$capture_dir/things-version.txt"
/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$app/Contents/Info.plist" > "$capture_dir/things-build.txt"
sw_vers -productVersion > "$capture_dir/macos-version.txt"
.venv/bin/python -m things3_everywhere.cli doctor > "$capture_dir/doctor.json"
```

Use a ledger-scoped batch for each phase. Include the synthetic miss only when probing availability. The command accepts up to 25 distinct IDs. Preserve the original outcome for every requested ID and the timing output.

```sh
cat > "$capture_dir/mac-ids.json" <<'JSON'
{"ids":["FIXTURE_A1","FIXTURE_A2","FIXTURE_A3","FIXTURE_D1","FIXTURE_D2","m6a-no-such-disposable-id"],"include_notes":false,"include_parent":true,"include_activation_date":true}
JSON
/usr/bin/time -l .venv/bin/python -m things3_everywhere.cli call things_get_tasks \
  < "$capture_dir/mac-ids.json" > "$capture_dir/mac-raw.json" 2> "$capture_dir/mac-time.txt"
```

After building P1, use the following exact project probes and the singular A1 read as a timing control. Do not run the project query until every item in P1 is disposable. Record the returned coverage and `next_cursor` if present. Keep one session for any later multi-page test. The small fixture needs one page.

```sh
.venv/bin/python -m things3_everywhere.cli call things_get_task > "$capture_dir/mac-single.json" <<'JSON'
{"id":"FIXTURE_A1","include_notes":false,"include_parent":true,"include_activation_date":true}
JSON
.venv/bin/python -m things3_everywhere.cli call things_get_collection > "$capture_dir/mac-project.json" <<'JSON'
{"kind":"project","id":"FIXTURE_P1","include_notes":false}
JSON
/usr/bin/time -l .venv/bin/python -m things3_everywhere.cli call things_query_tasks \
  > "$capture_dir/mac-project-tasks.json" 2> "$capture_dir/mac-project-time.txt" <<'JSON'
{"scope":{"kind":"project","id":"FIXTURE_P1"},"page_size":25,"include_notes":false}
JSON
```

For found tasks record exact ID, typed task acceptance, status, nullable deadline, optional `activation_date` and `activation_date_state`, and `parent_context.project_id` or `area_id`. Record heading placement separately in the UI. The task projection does not expose reminder time, checklist rows, lifecycle dates or recurrence evidence, and returns recurrence `unknown`. The activation projection reflects the native AppleScript date. A project may be found by the collection command while its ID is unsupported by the task command. A missed, unavailable or ambiguous lookup does not establish deletion. The exact batch is bounded and non-atomic. Preserve separate scope for the active project query and its scanned/matched counts. [Exact-ID batches](batch-reads.md) · [Scheduling observations](scheduling-observations.md) · [Native CLI](../src/things3_everywhere/cli.py)
