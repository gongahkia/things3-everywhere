# Tranche 12.1 — project placement diagnosis and candidate repair

**Later evidence:** a separately approved one-creation retest returned
`accepted_unverified`. Subsequent [read-only recovery](tranche-12-1-recovery.md)
confirmed matching content but Inbox membership and no project parent. The
candidate's recovered retest state fails placement. Both historical execution
receipts remain unchanged; the investigation sections below precede that retest.

**The original Tranche 12 live project-creation acceptance failed.** One creation
was acknowledged, content matched, but the task was in Inbox without a project
parent. Overall receipt: `accepted_unverified`. The consumed approval does not
authorize another creation. No live creation or task/container mutation occurred
during this follow-up; the existing task and original private evidence were retained.

## Evidence and implementation identity

The known saved execution request, corresponding project preview, private
preflight evidence, CLI receipt, execution outcome, read-only observation and
verification files were all present and read at their known locations. No broad
filesystem search or reconstruction was used. The requested fields/destination
matched the original preflight request and normalized preview. The recovery ID
in the receipt matched the observed task ID. Private identifiers, object names,
contents and receipt paths are excluded from this tracked report.

The retained invocation in the preceding conversation ran the existing console
script with the original JSON bytes on stdin, `execution="execute"`, and write
opt-in only in that subprocess's environment, inherited by its AppleScript child.
The parent was unchanged. The saved outcome records one CLI invocation and an
acknowledged-but-unverified response with a recovery ID.

Before this follow-up's code change, every source/resource and console-script
hash in the original preflight matched current disk bytes. The console-script
shebang selects the pinned Python 3.11.16 environment and imports the package CLI.
A new read-only process imports modules from `src/things3_everywhere`; installed
`direct_url.json` identifies an editable installation of this checkout. The
transport chooses `things.applescript` beside its imported Python module. There
is no separate installed resource in that execution path.

[Inference] These observations and the retained invocation support that the
intended Tranche 12 code/resource ran. Original per-module load paths and outgoing
Apple-event bytes were not recorded during execution. Matching disk hashes and
today's imports do not prove an earlier process's loaded-code equivalence. The
registered MCP's older schema is separate and does not identify CLI execution.

## Trace and diagnosis

CLI JSON parsing forwards top-level destination through schema validation,
service normalization, adapter creation and transport serialization. A new
capturing-runner regression exercises that complete Python path with synthetic
input; destination survives preview and creation requests, and the production
resource beside the imported module is selected. A fixed wrong-Inbox read-back
produces `accepted_unverified`, preserves the recovery ID and causes no second
creation or compensation. This does not recreate the failed live execution.

The remaining suspect boundary is the AppleScript insertion locator. The original
command used `at beginning of creationContainer`. Offline Apple-event interception
of the production command fragment shows:

- Old project form: `insh.kobj` is the **project object** (`tspt`, selected by ID).
- Candidate: `insh.kobj` is the **to-do collection** (`tstk`, all elements), whose
  `from` object is the exact typed project ID.
- Area and Inbox have corresponding typed parent descriptors.

Merely substituting a literal `project id` for the resolved variable produces the
same old insertion descriptor, so that substitution alone was rejected as a repair.
No explicit project-to-Inbox fallback or destination drop was found in Python.
The original path resolved the project but supplied an insertion relative to the
parent object rather than explicitly its child collection.

[Inference] Things' handling of that locator is a plausible explanation for the
observed Inbox placement. **Its internal fallback behavior and the complete causal
explanation cannot be proven without another separately approved live creation.**
The original event was not captured. No claim is made that the candidate has
already corrected live placement.

The current [official commands guide](https://culturedcode.com/things/support/articles/4562654/)
documents direct project/area creation, including `at beginning of project` and
`tell project` forms. The installed Things 3.24.1 dictionary exposes standard
`make`, a location-specifier parameter, property records, stable text IDs and
project/area to-do collections. Thus the old form resembled vendor documentation;
compilation and that resemblance did not prove placement. Explicit child-collection
insertion is the narrow candidate based on the dictionary's object model; its
actual Things behavior remains unverified.

## Repair and coverage

The production change is limited to the two existing deadline/no-deadline `make`
expressions: `at beginning of to dos of creationContainer`, plus an explanatory
comment. No backend, tool, schema argument, recurrence policy or post-creation
move was added. Capability schema remains `tranche12.0`. Public omission still
normalizes to Inbox; explicit typed destinations still resolve uniquely and are
revalidated for eligibility before dispatch. Verification still rejects wrong or
unavailable placement and retains valid recovery IDs privately.

The new macOS test helper installs an OSA send callback before executing the
production command fragment. Every outgoing event is captured and rejected;
none is forwarded to Things. It inspects actual compiler-generated insertion
descriptors for synthetic project/area IDs and Inbox, with both deadline branches
covered for projects. It reads only dictionary terminology during compilation.
It needs macOS, clang and the installed Things dictionary; elsewhere these three
tests explicitly skip. It is not an application-behavior emulator.

The three descriptor regressions fail against the original command form and pass
with the candidate. An early harness draft failed before reaching `make` because
it intercepted `current date`; the corrected fixture uses a synthetic deadline
value and demonstrates the intended descriptor failure instead. This evidence is
about command construction, not live placement.

The earlier 167 tests validated JSON forwarding, scalar AppleScript guards and
mocked read-back. The happy-path fake assigned placement from the requested
parent. It could not detect the production locator behavior. Its negative
placement tests did correctly reject the actual failure pattern, but were not
proof that creation would place the task correctly. New tests also check the
real CLI/service/adapter/transport path and reject contradictory or missing
Inbox-membership information without retry or compensation.

## Independent read-only observations

Exact-ID queries of only the recovery task, approved project and their relevant
collections confirmed:

- One supported to-do, matching the recovery ID and excluded from project kind.
- Direct project and area relationships both absent.
- Exactly one exact-ID match in Inbox.
- Zero exact-ID matches in the approved project's to-do collection.
- The destination project resolves uniquely by the approved ID and is open.

This confirms a placement mismatch across independent methods, rather than a
single unavailable relationship property. No unrelated project tasks were dumped.
Two initial diagnostic probes failed: one collided with AppleScript terminology
and another attempted to return an insertion locator as a value. The corrected
bounded read-only probe succeeded. These failures are not repair evidence.

A fresh production read-only CLI preview after the candidate change resolves the
same approved project ID and reports READ_ONLY, no mutation, and unchanged
normalized fields/defaults. It does not exercise the changed creation command.
No live area creation or preview was added to populate coverage.

## Verification and approval boundary

The baseline full suite passed **167 tests**. The final full suite passed **172
tests**; focused subsets and intentional old-form regression failures are not
added to that count. Checks executed:

```sh
uv run --frozen python -m unittest discover -s tests
uv run --frozen python -m compileall -q src tests scripts
uv run --frozen python scripts/check_mcp.py --fake
uv run --frozen python scripts/check_workspace.py --fake
uv run --frozen python scripts/check_docs.py
sh -n scripts/run_mcp.sh
osacompile -o /tmp/things-t12-1.scpt src/things3_everywhere/things.applescript
osacompile -o /tmp/workspace-t12-1.scpt src/things3_everywhere/workspace.applescript
git diff --check
```

Existing work was preserved; no staging or history operations were performed.
No dependencies, frozen lockfile, MCP
registration or persistent write configuration were changed. No commit, push,
reset, clean, Telegram request or additional Codex client occurred.

**Another exact, separately approved creation is required to establish whether
this candidate repairs direct placement.** It would be a new acceptance attempt,
not a retry under the consumed approval. No such creation was executed, and the
existing Inbox task was not moved, edited, completed or deleted.
