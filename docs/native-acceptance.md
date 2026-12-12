# Controlled native acceptance

Start with five disposable tasks on the iPhone and save the evidence locally. Use the same fixture on the personal Mac when it is available. This exercise uses the Things UI for fixture setup and read-only tooling for capture. Keep Shortcut automation disabled. Before creating any fixture, set up the run ledger and agree who will perform the manual teardown.

## Fixture ownership and recovery

Use a disposable library or account for recurrence and destructive experiments. In a personal library obtain explicit approval for the run, its fixture location, and the proposed cleanup before creating anything. Use a dedicated test area or project. If a documented behavior specifically requires Inbox or another top-level location, record that exception and use exact IDs. Treat a title prefix as a visual aid. Every ownership decision requires its own exact identity and creation evidence.

1. On the Mac, initialize a run in a private, persistent directory outside the repository. Do this on the work Mac before setting up phone fixtures. Replace the example library, producer and epoch with locally chosen identifiers for the actual fixture library and observation namespace. Use `personal` only for approved ordinary fixtures, or `synthetic` for offline tests.

   ```sh
   umask 077
   fixture_root="$HOME/Things3Acceptance"
   mkdir -p -m 700 "$fixture_root"
   .venv/bin/python scripts/native_fixture_ledger.py init \
     "$fixture_root" disposable fixture-library fixture-phone epoch-1
   ```

2. Save the returned run ID and ledger path. Prepare one entry before every creation, including the area or project, headings, checklist entries and actions that may generate a repeating copy. Record the exact new ID, kind, parent, template relationship and creation receipt as soon as known, before the next operation. For manual creation, record the exact-ID link taken from the item you just created and the action, time and expected parent. Preserve a callback or timeout receipt separately from any later confirming evidence. A missing receipt or ID stays unresolved. A same-title match or a copied object from another device cannot claim ownership.
3. For phone-only operation, keep a durable private event file or one event file per step in **On My iPhone**. Write the preparation entry before touching the UI and the receipt immediately afterward. Use the same run and namespace from initialization, then import the events on the Mac in original order. If another device will perform teardown, independently establish the same fixtures' exact identities in its namespace before using a ledger with that binding. Without that evidence, clean only in the original authorized namespace or leave the items unresolved.
4. After success, a failed assertion, or an exception, stop the test and enter the same teardown procedure below. On a later launch after an interruption, reopen the existing run directory and inspect the records before creating anything. In a crash gap, a prepared creation without an exact receipt is ambiguous, and a begun cleanup may have executed. Preserve both. Resume only the verification of an uncertain step, using fresh exact-ID evidence. Even a currently visible item does not authorize retry of a possibly dispatched cleanup.
5. Use disposable, separate databases, credentials, source bindings and service instances for any synthetic VPS integration. Put its replica, journal and outbox under the same new run directory. Every synthetic case must use that run's library namespace and independently configured test credentials. Never point fixture tooling at a deployed replica, production enrollment, Things database or a personal task export.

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
3. Work leaf-first, one item at a time. Before an approved action, save a `begin` event with the fixture `label`, `action` (`move_to_trash` or `pause_recurrence`) and a new `capture` object from the fresh read. Record it with the CLI. A duplicate response (`new:false`) requires reconciliation only. If using the approved Mac UI, select the single exact item and use its Delete command to move it to Trash where that behavior is established. Leave Things Trash intact. iOS has no Things Trash. Leave the iPhone fixtures for the Mac unless the run is in a disposable library and permanent removal of the specific verified fixture has separate approval. [Things deletion and recovery behavior](https://culturedcode.com/things/support/articles/2967034/)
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

1. Use the generated run ID as the run label and replace `M6A-01` in the examples below. Record iOS and Things versions, language and time zone. Create the five to-dos in the dedicated fixture project with the Things **+** button. For this stage leave scheduling, tags, notes and repetition unset.

   | Ledger label | Title | Manual change after the first capture |
   | --- | --- | --- |
   | A1 | `M6A-01 Open "雪"` | Leave open |
   | A2 | `M6A-01 Complete` | Complete |
   | A3 | `M6A-01 Cancel` | Cancel |
   | D1 | `M6A-01 Duplicate` | Leave open |
   | D2 | `M6A-01 Duplicate` | Leave open |

2. After creating each task, open it and use the bottom toolbar menu → **Share → Copy Link**. Copy the `id` query value into the ledger beside its fixture label. Collect D1's ID before creating D2, then check that the two IDs differ. For a project, use the menu at the top of its list. Copying the link gives a way to identify the item without navigating through the URL. [Getting IDs from Things](https://culturedcode.com/things/support/articles/2803573/#getting-ids)
3. Capture each ID while it is open using the recipe below. Complete A2 with its checkbox. For A3, hold its checkbox and use **Cancel** if offered. With a hardware keyboard, select A3 and press **Option–Command–K**. If neither option is available, leave A3 open and record the cancellation probe as untested. [Things for iPhone release notes](https://culturedcode.com/things/support/articles/2409121/) · [Things keyboard shortcuts](https://culturedcode.com/things/support/articles/2939808/)
4. Capture A2 and A3 again with their original IDs, immediately after the transitions and later after the app logs them if that occurs. Keep the before and after files. Record when the UI shows the expected state, and whether the query returned a matching row, an empty array or an action error. Also run a deliberate miss using `m6a-no-such-disposable-id`. Keep A1 and the two duplicate-title items as open controls.

When the personal Mac is ready, first check whether these specific disposable items are present. Derive their Mac IDs independently with **Control-click → Share → Copy Link** on each known fixture. If the phone fixture is unavailable on the Mac, record cross-device comparison as inconclusive. A separately created Mac fixture is useful as a Mac control. It cannot establish cross-device identity. If the Mac first sees the fixture after the lifecycle changes, its evidence covers the after phase only. [Getting IDs from Things](https://culturedcode.com/things/support/articles/2803573/#getting-ids)

## B. Structure and recurrence

Set up this stage in the disposable library after the exact-ID diagnostic works. Use a new run ledger and prefix each title with its run label. For a generated item, record the ID and the UI evidence linking it to its template before changing or completing it. Record children of a repeating project as children of the exact template or occurrence project.

| Fixture | Manual setup and control |
| --- | --- |
| P1, B1 | On iPhone, tap **+ → New Project** and create `M6A-01 Structure`. Inside P1 create `M6A-01 Direct` above any heading. On B1 set **When** to tomorrow, a reminder at 09:00 if available, and a deadline two days from today. Record the actual calendar dates, time and offset. Keep a control without these fields. |
| H1, B2, B3 | Open P1's menu → **New Heading**, name it `M6A-01 Heading`, then drag the Magic Plus below it and create `M6A-01 Under Heading`. Add `M6A-01 Checklist` beneath it the same way. In B3 open **Checklist**, add `first` and `second`, and tick only `first`. |
| R1 template and occurrence | Create `M6A-01 Weekly`, open it, dismiss the keyboard, then use the bottom menu → **Repeat → Regularly** and choose weekly. Open its template from Quick Find → **Repeating**, record the rule, then tap it and choose **Create Next Copy** if offered. Otherwise wait for the scheduled copy. Record template and native copy separately when visible. |
| R2 template and occurrence | Create `M6A-01 After Completion` and choose **Repeat → After Completion → 1 day**. Open the first generated copy in Today and record its ID and template link. Complete only that copy. Record the next generated copy and its schedule when visible. Capture the completed first copy separately. |
| RP project template and children | Create `M6A-01 Repeating Project` containing `M6A-01 Repeating Child` without a child rule. Open the project menu → **Repeat** and choose a regular weekly schedule. Record the template project and its child. If the template rule offers **Create Next Copy**, use it. Otherwise wait for the regular copy. Record the generated project and its child as separate controls. |

Mark any unavailable template or occurrence ID as inconclusive, even when the UI establishes its role. Keep copies generated by Things distinct from manually created controls. Follow the exact-ID teardown gates before pausing a template or removing a copy. [Headings](https://culturedcode.com/things/support/articles/2803577/) · [Scheduling](https://culturedcode.com/things/support/articles/2803579/) · [Reminders](https://culturedcode.com/things/support/articles/2803585/) · [Repeating to-dos and projects](https://culturedcode.com/things/support/articles/2803564/) · [Repeat patterns](https://culturedcode.com/things/support/articles/3743733/)

## iPhone · exact-ID diagnostic

Create a separate manual Shortcut named **Inspect disposable Things ID**. It stops at **Quick Look** or saves to a private **On My iPhone** folder. Use the dictionary construction in steps 5–8 of the [export guide](iphone-observation-export.md), with the scope and local settings below.

1. Add **Ask for Input** (Text) for the fixture ID. Save it as **KnownID** and stop on blank input. Add **Ask for Input** (Number) for a positive capture ordinal. Use a new, increasing ordinal for every retained capture on this source. Add **Current Date** as **StartTime**.
2. Add a standalone Things **Find Items** with **All** filters **Type is To-Do** and **ID is KnownID**. Leave its input and Status filter unset. Enable **Limit 2** so an unexpected duplicate can be detected. Save output as **Found**. Add **Current Date** as **EndTime**, then **Get Time Between Dates** in seconds and **Count** in Items mode. Record query seconds and item count in the ledger. If the Find action errors, keep the error as a separate diagnostic.
3. For one result, tap separate **Repeat Item** Magic Variables to select **ID**, **Type**, **Title**, and **Status**. Require the exact KnownID, a To-Do type, and an observed title and status. Map the tested localized status labels to `open`, `completed`, or `canceled`. Stop on an unrecognized or missing required property, an unexpected ID, or multiple results. Build one `task` dictionary using the verified ID and `observed` title and status.
4. Build the version 1 dictionary using the keys and value types from the export guide. Use `library_id=m6a-fixture`, `source_id=acceptance-iphone`, `epoch=manual-1`, `producer_kind=shortcuts` and the numeric capture ordinal for `generation`. In `scope`, use `kind=task`, `filters={"native_id": KnownID}`, `requested_limit=2`, the numeric `returned_count`, `coverage=incomplete`, and reason `unverified_exact_id_query` for a match or `item_unavailable_in_scope` for a successful zero result. Keep `entities` an array, including `[]` for zero. Leave `observed_at` and native modification time unset.
5. Convert the dictionary to text with **Get Text from Input**, then check it with **Get Dictionary from Input** and inspect in **Quick Look**. Check the entity array shape, numeric types and A1's quoted Unicode title. Use **Set Name → Save File** with a unique local filename such as `iphone-a2-before.json` and overwrite disabled. A zero match establishes only unavailability through this query. Only statuses actually reported by Things establish completion or cancellation.
6. After creating P1, duplicate this diagnostic into a separate local cap probe. Replace the ID filter with **Parent ID is** the fixture P1 ID and retain **Type is To-Do**. Run with limit **1**, then **10**. Inspect the serialized arrays and compare returned IDs with the ledger. A result at the limit is capped even if it happens to include every known item. A query below the limit gives evidence only for this scope and run. Keep the result as a supplemental JSON diagnostic with the parent ID, limit, count, matching IDs, elapsed time and `incomplete` coverage. The version 1 envelope has no parent-filter key. Things documents the 500-item ceiling. The small fixture checks configured truncation and multiple-item serialization. [Things Shortcuts Actions](https://culturedcode.com/things/support/articles/9596775/) · [Apple Dictionary guide](https://support.apple.com/en-za/guide/shortcuts/apd43b69f337/9.0/ios/26)

For Stage B, use separate exact-ID runs for the known To-Dos and Projects. An exact Heading lookup is useful if its ID is observable. For Project or Heading, change **Type is To-Do** to the applicable type and record output as a supplemental diagnostic. Probe optional properties one at a time using the returned Item token, so an unavailable property cannot erase the core capture. In a local supplement record the native value/type, empty result, unavailable picker entry, not-applicable field, or action error. Check **Parent ID**, **Heading** (and its ID if selectable), **Checklist**, **Start**, **Start Date**, **Evening**, **Reminder Date**, **Deadline**, **Completion Date**, and **Is Logged** where applicable. The checklist property is documented as newline-separated text. Test what it says about order and completion without inferring checklist-row identities. Keep recurrence labels and template/copy relationships from the UI in the ledger. The documented Item properties provide no recurrence rule or template link. [Things Item properties](https://culturedcode.com/things/support/articles/9596775/)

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

For found tasks record exact ID, typed task acceptance, status, nullable deadline, optional `activation_date` and `activation_date_state`, and `parent_context.project_id` or `area_id`. Record heading placement separately in the UI. The task projection does not expose reminder time, checklist rows, lifecycle dates or recurrence evidence, and returns recurrence `unknown`. A calendar date from the activation projection needs a native semantic check before comparing it with the Shortcut's Start Date. A project may be found by the collection command while its ID is unsupported by the task command. A missed, unavailable or ambiguous lookup does not establish deletion. The exact batch is bounded and non-atomic. Preserve separate scope for the active project query and its scanned/matched counts. [Exact-ID batches](batch-reads.md) · [Scheduling observations](scheduling-observations.md) · [Native CLI](../src/things3_everywhere/cli.py)

## Compare disposable files offline

Transfer only confirmed fixture files into the private capture directory through a user-controlled local transfer. Keep the original raw Mac outcomes and the iPhone supplements. Use a distinct output file for each temporal phase.

```sh
.venv/bin/python scripts/compare_native_observations.py normalize-mac-batch \
  "$capture_dir/mac-raw.json" --library-id m6a-fixture --generation 1 > "$capture_dir/mac-v1.json"
.venv/bin/python scripts/compare_native_observations.py compare \
  --iphone "$capture_dir/iphone-a2-before.json" --mac "$capture_dir/mac-v1.json" \
  > "$capture_dir/comparison.json"
```

Compare the same phases when possible. To examine lifecycle stability, use the after files as `--iphone` and `--mac` and pass `--iphone-before` and/or `--mac-before` for the applicable source. Use the same per-source epoch and a higher generation for the after file. If independently identified counterparts have different raw IDs, use repeatable `--pair task IPHONE_ID MAC_ID`. Typed matches and operator pairs are candidates for review. Equal titles alone do not produce pairs, and a comparison never writes aliases. Keep activation, recurrence UI evidence and project query details with the original files. [File-only comparator](../scripts/compare_native_observations.py)
