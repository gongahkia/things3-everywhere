# Manual iPhone observation export

This recipe is for disposable Things tasks. It builds two manual Shortcuts. **Capture Things observation** saves an observation on the iPhone. **Deliver Things observation** retries that saved file once an approved HTTPS endpoint exists. Start with Capture alone. The current TLS fixture listens on the work Mac's loopback interface. The same address on an iPhone points to the iPhone itself.

## What the actions expose

Cultured Code lists Things 3.17 and iOS 17 as the minimum for these actions. A Things Item exposes its type, ID, title and status. **Find Items** supports status and exact ID filters and returns at most 500 items. Use a standalone query against Things. An input list turns Find into a filter with documented limitations on Type and Status. The first export requests 50 open to-dos. Treat even a below-limit result as incomplete during this experiment. [Things Shortcuts Actions](https://culturedcode.com/things/support/articles/9596775/)

In these steps, insert outputs as Magic Variables. Tap a Things Item token to select a property. Dictionary entries that are numbers, arrays or dictionaries need their corresponding value type. Action labels can differ by iOS version or language. Check the actual serialization on the phone before adding delivery. [Apple variable guide](https://support.apple.com/guide/shortcuts/apda36b9018b/ios) · [Apple Dictionary guide](https://support.apple.com/en-za/guide/shortcuts/apd43b69f337/9.0/ios/26) · [Apple list guide](https://support.apple.com/en-is/guide/shortcuts/apd9ba41d21b/ios)

## Set up the local outbox

1. In **Files**, create a dedicated folder on **On My iPhone** such as `Things3Observation/fixture-epoch-1/`. Use a local folder available to Shortcuts. Keep this fixture out of shared folders. [Apple Files guide](https://support.apple.com/en-ie/guide/iphone/-iphab82e0798/ios)
2. Choose the disposable library ID, source ID and epoch. Use the example values below for a local fixture. A network trial must use the provisioned binding and a new folder for any new epoch.
3. Initialize `receipt.json` once, in a new outbox. An easy setup is a temporary Shortcut containing a **Text** action with the JSON below, then **Set Name** to `receipt.json` and **Save File** to the folder. Leave overwrite off for initialization. There is no `export.json` yet.

   ```json
   {
     "source": {
       "library_id": "fixture-library",
       "source_id": "fixture-iphone",
       "epoch": "fixture-epoch-1"
     },
     "generation": 0,
     "outcome": "enrolled"
   }
   ```

4. Use the following check at the start of both Shortcuts. **Get File from Folder** for `receipt.json`, then **Get Dictionary from Input**. Extract **source**, its three identity values, **generation** and **outcome** with **Get Dictionary Value**. Require the exact configured identity. The local seed has generation 0 and outcome `enrolled`. A later marker requires a positive integer generation, outcome `published` and a positive integer **revision**. A missing or invalid marker stops the run.
5. Use **Get Contents of Folder**, **Filter Files** with **Name is export.json**, then **Count**. Zero results is allowed only with the initial marker. If one file exists, read it with **Get Dictionary from Input**. Check version 1, the same library/source/epoch, and that the saved generation is either the marker's generation or exactly one greater. The saved generation must be positive. More than one match, malformed JSON, or a missing file after initialization stops the run. Use **Show Alert** and **Stop This Shortcut** for an unexpected state. A parse action that stops the run is also safe. The marker is never reconstructed from a missing or broken file.

## Build Capture Things observation

1. Perform the outbox checks above. If the saved file is one generation ahead of the marker, it is pending. Display its generation and stop. With an acknowledged file or a freshly initialized outbox, calculate `NextGeneration = receipt.generation + 1` using **Calculate**. Use its numeric output in the envelope. Open samples and exact-ID checks share this sequence.
2. Add **Choose from Menu** with **Open task sample** and **Check one known ID**. In **Open task sample**, use Things **Find Items** with **All** filters **Type is To-Do** and **Status is Open**. Clear any preceding input. Set **Sort by Title**, ascending, and enable **Limit 50**. Store the output as **Found**, the number 50 as **RequestedLimit**, the literal text `open` as **Mode**, and a **Dictionary** containing text `status` = `open` as **Filters**.
3. In **Check one known ID**, add **Ask for Input**, Text, for an opaque ID previously observed on this same enrolled phone. Stop for a blank ID. Save the input as **KnownID**. Add a separate Things **Find Items** action with **All** filters **Type is To-Do** and **ID is** the **KnownID** token. Clear any preceding input. Leave the Status filter absent. Set **Limit 2** so duplicate matches are visible. Store the results as **Found**, the number 2 as **RequestedLimit**, the literal text `id` as **Mode**, and a **Dictionary** containing text `native_id` = **KnownID** as **Filters**.
4. After the menu, use **Count** with **Found** in Items mode. Save the numeric **ReturnedCount**. In open mode, choose `query_limit_reached` at 50 and `unverified_filtered_query` below 50, including zero. Stop if the result exceeds 50. In ID mode, more than one match stops the run. Zero uses `item_unavailable_in_scope`. One exact match uses `unverified_exact_id_query`. Both modes set **Coverage** to `incomplete`.
5. For nonempty results, use **Repeat with Each** on **Found**. Make four copies of **Repeat Item** in **Set Variable** actions and tap each value token to select one property. Use **Type**, **ID**, **Title**, and **Status**. Check that Type corresponds to **To-Do** and ID is nonempty. In exact ID mode, check that the returned ID matches the original input. Normalize the observed status with **If** branches. Map the tested native labels **Open**, **Completed**, and **Canceled** to `open`, `completed`, and `canceled` respectively. Open mode requires the actual observed Open status. Test localizations on the phone and stop on an unrecognized or unavailable property. Do not interpolate a missing property as null, infer a status from the query, or silently drop a row.
6. Make the following **Dictionary** the last action in the repeat body. Give **fields**, **title**, and **status** the Dictionary type. Use the title and normalized status Magic Variables for the two `value` entries. All leaves here are Text.

   | Dictionary key | Value |
   | --- | --- |
   | `kind` | Literal `task` after confirming the native To-Do type |
   | `native_id` | ID Magic Variable |
   | `fields.title.state` | Literal `observed` |
   | `fields.title.value` | Title Magic Variable |
   | `fields.status.state` | Literal `observed` |
   | `fields.status.value` | Normalized status Magic Variable |

7. Use **Repeat Results** as the entity array. Keep an empty Array as the default for zero results, and use **Repeat Results** as the Array value for nonempty results, including one result. In the outer **Dictionary**, set these keys and types. Use **Set Dictionary Value** to insert dynamically produced dictionaries and the list as whole values if the Dictionary editor does not let you select the variables directly. If a variable is being treated as Text, correct its type before continuing.

   | Key | Type and value |
   | --- | --- |
   | `version` | Number 1 |
   | `library_id`, `source_id`, `epoch` | Text, configured enrollment values |
   | `generation` | Number, **NextGeneration** |
   | `scope` | Dictionary with `kind` Text `task`, `filters` Dictionary **Filters**, `requested_limit` Number **RequestedLimit**, `returned_count` Number **ReturnedCount**, `coverage` Text `incomplete`, and `reason` Text from step 4 |
   | `entities` | Array of entity dictionaries |

   Leave `observed_at`, recurrence, deadline, notes, checklist and parent out of this export. The server fills the enrolled producer kind.

8. Pass the outer **Dictionary** to **Get Text from Input**. Pass the resulting text to **Get Dictionary from Input** as a check, then inspect it in **Quick Look** or **Show Result**. Verify it parses as JSON with numeric version, generation and counts, a nested scope object, and an array of entities. Check that one row is still an array, zero rows is `[]`, and quotes, Unicode and line breaks in titles round-trip. Do not hand-concatenate JSON from raw titles. Apple's Dictionary action can construct and copy JSON results. The exact variable-to-text behavior and array shape must pass this local check on the target iOS version. [Apple Dictionary guide](https://support.apple.com/en-za/guide/shortcuts/apd43b69f337/9.0/ios/26) · [Apple JSON guide](https://support.apple.com/en-ca/guide/shortcuts/apd0f2e057df/ios)
9. Use **Set Name** on the original serialized text, set `export.json`, then **Save File** to the outbox. Turn **Ask Where to Save** off and allow replacement only after the initial state check has established there is no pending file. Reopen the saved file, parse it and check the identity, generation, scope and array count again. Keep the just-saved file and the previous marker. Capture ends locally, including if the network is unavailable.

[Exact synthetic example](../tests/fixtures/iphone-open-observation.json). The same file is posted as bytes in the loopback regression.

## Build Deliver Things observation after endpoint approval

1. Add the same outbox checks. Proceed only when `export.json` is exactly one generation ahead of the marker. Keep the file token and read its contents as a separate text token for the final local comparison. A delivery run never calls Things or increments the generation.
2. Set the approved endpoint URL with the exact path `/v1/observations`. A documentation placeholder is `https://ingest.example.invalid/v1/observations`. Use **Ask for Input**, Text, to supply a test observation-only bearer at run time. Keep it out of Shortcut definitions, shared files and logs.
3. Add **Get Contents of URL**. Expand options. Set Method **POST**, header `Authorization` to literal `Bearer ` followed by the credential token, and header `Content-Type` to literal `application/json`. Set **Request Body → File** to the exact `export.json` file token. Use File mode to send the saved JSON bytes. Do not convert it back to a newly built request dictionary or upload form fields. Verify in the separately approved wire trial that the action sends a raw JSON file with the expected content type. Keep normal TLS verification. [Apple API requests](https://support.apple.com/en-lk/guide/shortcuts/apd58d46713f/ios)
4. If a response is available, use **Get Dictionary from Input**, then **Get Dictionary Value** for `receipt`. Compare the nested `source.library_id`, `source.source_id` and `source.epoch` with the export and enrollment. Require the pending generation, outcome `published` and a positive numeric revision. The first acceptance returns HTTP 201 and a replay returns HTTP 200 with the same receipt. Shortcuts may stop on an HTTP or network error. Neither an error object nor the `replayed` flag alone advances the marker.
5. Reopen both local files and confirm the marker and serialized export still match the values read at the start. If anything changed, stop for review. Otherwise serialize the returned **receipt** dictionary, save it as `receipt.json` with replacement, then reopen and validate it. Retain `export.json` until the next valid capture replaces it. A later run derives the next generation from the acknowledged receipt. A damaged or contradictory file pair stops for manual review.

Exactly one Capture or Deliver run may be active. Wait for each to finish. File checks and readback help detect damage and some overlap. They supply no atomic lock or compare-and-swap. Keep all triggers disabled in this trial, especially if two runs could overwrite or acknowledge different files for the same generation.

## Recovery decisions

| Situation | Next manual run |
| --- | --- |
| Network unavailable or the HTTPS response was lost | Keep both files. Deliver the existing file again, unchanged, even days later. |
| Capture or Delivery was terminated | Reopen and validate both files. A valid pending file can be delivered. A valid acknowledged pair allows the next capture. Stop on contradictory, malformed or missing state. |
| Credential expired or was revoked | Keep the pending file. Use a replacement credential for the same active library, source and epoch if enrollment authorizes it. |
| Server returns `BATCH_CONFLICT` or `GENERATION_BEHIND` | Preserve the pending file and ask the enrollment operator to reconcile the checkpoint. Do not re-stamp the capture with a higher generation. |
| Epoch retired | Set the old folder aside unchanged. Authorized enrollment creates a new active epoch and a fresh local folder. Capture again under that binding after initialization. |
| Concurrent runs were detected or file integrity is uncertain | Stop both shortcuts. Compare the retained export and receipt against authorized server evidence before capture resumes. A shared generation with different content is a server conflict, even if both local files parse. |

Server replay equivalence is based on the parsed version 1 envelope, including semantic fields and scope. JSON formatting or object key order does not establish a different observation. File delivery also preserves the producer's actual saved bytes. Readback checks are local guards. An abrupt write interruption can leave an invalid file that requires review.

## Lifecycle interpretation

| Query result | What it establishes |
| --- | --- |
| An exact same-source ID matches and the item reports Completed | An explicit `completed` observation for that ID. |
| An exact same-source ID matches and the item reports Canceled | An explicit `canceled` observation for that ID. |
| An item is missing from the open-task sample | No status observation for that item. Its last evidence remains. |
| No result from the exact-ID query | An incomplete scope with reason `item_unavailable_in_scope` and an empty entity array. No status change or deletion is inferred. |

Use the known ID from the same phone until device-to-device ID equivalence is verified. Things documents the ID filter. Whether it finds a particular logged item, including after cancellation or logging, is a live acceptance check. If exact-ID lookup is unavailable on the tested device, preserve the open sample and record the targeted lookup as unsupported. Name matching cannot substitute for identity. [Things Shortcuts Actions](https://culturedcode.com/things/support/articles/9596775/)

## Manual live acceptance

- **Local only first.** Use a disposable workspace or a temporary query restricted to a disposable test project or tag. A restriction added for that run changes the query scope. Keep those results local and out of the delivery outbox unless the corresponding scope can be represented accurately. Enable the actual configured query only when the entire queried sample is disposable.
- Confirm Things actions and the **Type**, **ID**, **Title** and **Status** property choices exist for a returned to-do. Record the device OS and app version, action labels, actual value types and status labels privately. Verify the native ID stays stable for controlled lifecycle changes.
- Capture examples with zero, one and several results. Include quotes, Unicode and line breaks in a disposable title. Inspect the file's JSON and the numeric types, count, exact filename and array shape. Confirm that missing or unexpected properties halt the capture. Confirm no private task content or additional native fields are included.
- Exercise an explicit completed result, canceled result and open result via the same known ID and record when an item is logged. Exercise a nonexistent known test ID. Then check the open query and confirm an item dropping out produces no fabricated status. Change the disposable tasks manually in Things.
- Temporarily lower the test limit to exercise truncation with a few items, making the local fixture scope and count agree. Confirm the cap flag and measure the query and save durations. The full documented 500-result ceiling is optional to corroborate with adequate disposable data. A small live fixture cannot establish that ceiling on the device.
- Close the capture or delivery Shortcut between phases, test damaged or missing files on a throwaway copy, and verify a saved unacknowledged export prevents another capture. If the phone is offline, verify local capture and retention only.
- Stop at display or local save unless a separately approved reachable HTTPS endpoint with valid certificate verification exists. Do not expose the loopback fixture or use personal data for delivery experiments. Once an endpoint is approved, validate the raw File body, content type, accepted and replayed receipts, expiry and epoch handling against disposable bytes before relying on phone uploads.

## Candidate automation triggers

Manual refresh is the first operating mode. **App → Things → Is Closed** may offer refresh on leaving Things. **Time of Day** can provide periodic reconciliation opportunities. Treat both as best-effort triggers. Apple documents the trigger choices, and individual actions can still have execution restrictions. Before unattended use, test execution with the phone locked, permissions and prompts, foreground transitions, overlapping triggers, interrupted file operations, offline delivery and reconnect. Require a verified single-writer design before enabling overlapping triggers. This recipe configures no automatic execution. [Apple settings triggers](https://support.apple.com/guide/shortcuts/setting-triggers-apde31e9638b/ios) · [Apple automation guide](https://support.apple.com/guide/shortcuts/add-automations-apdfbdbd7123/ios) · [Things automation guide](https://culturedcode.com/things/support/articles/8085279/)
