# Tranche 12.1 — read-only recovery and verification diagnosis

**Current state is mismatched: content matches; project placement fails.** The
retest recovery ID resolves to one active supported to-do. The original retest
receipt remains `WRITE_UNVERIFIED` / `accepted_unverified`, unchanged. These later
reads are a separate diagnosis, not a reconstruction of an atomic post-creation
snapshot or a successful creation acceptance.

## Identity and independent observations

The receipt was read from the exact supplied private location. Its recovery ID
was validated privately and used for every task read; no title search was used.
The retained retest request, preflight and execution-started evidence agree on
the request and destination. That destination equals the original approved project
ID. Retest title and notes are distinct from the earlier Tranche 12 task. No
missing or ambiguous evidence required reconstruction. IDs, raw task data and
private receipt paths are excluded from this tracked report.

All live diagnostic processes used `THINGS_ALLOW_WRITES=false`.

| Check | Current read-only observation |
| --- | --- |
| Task ID | Exact recovery ID; one active match |
| Kind | Supported to-do class; zero project-kind matches for that ID |
| Title | Exact expected retest title |
| Notes | Exact expected retest notes |
| Tags | Empty; observed count zero |
| Deadline | Read successfully; known absent |
| Status | Open |
| Direct project | Read successfully; known absent; does not match approved ID |
| Area relationship | Read successfully; known absent |
| Approved project | One exact-ID match; open and eligible |
| Approved project task collection | Zero exact-ID matches for the recovery task |
| Inbox | One exact-ID match for the recovery task |

The ordinary bridge detail read succeeded. Separate, narrow supported AppleScript
reads compared each property and exact-ID collection membership independently of
the aggregate serializer. Every property was readable. No unavailable property
was converted to known absence. The different read methods agree on the mismatch.
Only comparison booleans, states, counts and fixed error codes were reported or
saved as new diagnostic evidence; task contents stayed in process memory.

## First reproduced failing stage

The production `inspect_creation` transport read completed successfully (`ok=true`).
Its record parsed successfully, the exact ID and supported kind matched, and the
adapter reached destination comparison. `get_created_task` then raised
`PLACEMENT_UNVERIFIED` because the direct project was absent and Inbox membership
was true. This happens before the service's content-comparison loop; independent
reads established content matches separately.

The current failure is therefore an actual placement mismatch. Lookup, property
serialization and record parsing work for this task. There is no demonstrated
serializer, task-kind or content-comparison defect to repair. The service previously
caught the placement error and discarded its specific diagnostic detail, emitting
only generic `WRITE_UNVERIFIED` with the recovery ID.

[Inference] The original retest failure likely reached this same destination
comparison, because read-only execution reproduces it and independent methods
agree on the mismatch. The original receipt did not retain its underlying
exception or stage; the exact historical first exception cannot be proven from
that receipt. No claim is made about a transient edit or the application's internal
creation behavior.

An initial capturing-runner probe failed locally because it did not distinguish
the dictionary preflight command from task reads. No task operation was reached
by that probe. The corrected guard explicitly permits dictionary inspection and
only the specified exact-ID read operations.

## Minimal diagnostic correction

No creation syntax or acceptance condition changed. Existing staged/unstaged
work was preserved. Production changes are limited to:

- `service.py`: split acknowledged-ID verification into `_verify_written_task`,
  a private method containing only reads and comparisons. The creation path still
  invokes its write callback once and then calls this same verification logic.
- `service.py` and `errors.py`: retain optional `verification_stage` and
  `verification_code` in `WRITE_UNVERIFIED` error details. Stages are fixed labels;
  underlying codes pass a fixed allowlist. Unexpected exception text or unknown
  codes become `UNCLASSIFIED`, without exposing messages or paths.

Stages distinguish receipt validation, identity comparison, task read-back,
content comparison and the established destination-comparison failure. The
`task_readback` stage deliberately groups failures inside that aggregate adapter
read; it does not falsely identify a particular unavailable property.

The legacy code, outcome, recovery ID and retry policy are retained. This is
additive error metadata; capability schema remains `tranche12.0`. No task-kind,
project exclusion, recurrence, read-only, single-dispatch, retry or compensation
guard was weakened. No new public tool or recovery workflow was introduced.

## Same-task verifier check and tests

The extracted read-only verifier was run against the same recovery task and
expected request. A fail-on-mutation adapter and a transport operation allowlist
restricted it to one `inspect_creation` read. It returned:

- `WRITE_UNVERIFIED`, `accepted_unverified`;
- `verification_stage=destination_comparison`;
- `verification_code=PLACEMENT_UNVERIFIED`;
- the same recovery ID retained privately;
- zero mutation attempts, with writes disabled.

It correctly rejects this mismatched task. There is no repaired-verifier success
or successful placement acceptance to claim.

The baseline full suite passed **172 tests**. The extended CLI/service/adapter/
transport regression initially failed on missing stage metadata, then passed
after the diagnostic correction. Five additional synthetic tests cover read-only
verification without a preceding creation, fixed correct/wrong observations,
receipt/content/read-back stages, recovery IDs and sanitized unexpected errors.
The final full suite passed **177 tests**. Focused subsets and intentional
pre-repair failures are not added to that count.

Passing checks:

```sh
THINGS_ALLOW_WRITES=false uv run --frozen python -m unittest discover -s tests
THINGS_ALLOW_WRITES=false uv run --frozen python -m compileall -q src tests scripts
THINGS_ALLOW_WRITES=false uv run --frozen python scripts/check_mcp.py --fake
THINGS_ALLOW_WRITES=false uv run --frozen python scripts/check_workspace.py --fake
THINGS_ALLOW_WRITES=false uv run --frozen python scripts/check_docs.py
sh -n scripts/run_mcp.sh
THINGS_ALLOW_WRITES=false osacompile -o /tmp/things-t12-1-recovery.scpt src/things3_everywhere/things.applescript
THINGS_ALLOW_WRITES=false osacompile -o /tmp/workspace-t12-1-recovery.scpt src/things3_everywhere/workspace.applescript
git diff --check
```

Execution fixtures are synthetic; live checks used only bounded exact-ID reads.
No new Things mutation, reveal, cleanup, retry, compensation, persistent write
opt-in, registration change, dependency update, commit, push, reset or clean was
performed. Original receipts and both disposable tasks were left unchanged.
No new creation was necessary for this diagnosis. Testing any future changed
creation path would require a new, separately approved exact creation; that
approval has not been assumed.
