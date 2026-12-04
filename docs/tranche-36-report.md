# Tranche 36 — everyday usability and performance

Source schema advances from `tranche34.0` to **`tranche36.0`**; package version
stays `0.1.0`, with **22 tools / 60 descriptors**. This report describes new
source work, not contents of the previously accepted release artifacts.

## Baseline and root cause

The initial suite passed **1,078 tests in 144.406 seconds**. Initial revision was
`8feb07f77e9fe1bc6381a4a917c0db32330a8ab1`. Five documentation edits already
existed and were preserved. During work, HEAD advanced externally to `55bbbdc`;
the agent issued no commit, push, pull, reset or clean command. Compare with the
captured initial revision when reviewing this tranche.

The measured real-user baseline was 23.10 seconds for seven concurrent project
queries. Repeatable local measurements on the same seven projects and 78 open
tasks confirmed this workload:

| Run | Seven sequential queries | Seven concurrent queries |
|---|---:|---:|
| First fresh service | 23.421 s | 24.077 s |
| Warm app, fresh service | 23.012 s | 23.186 s |

These times exclude discovery; both modes use the same open-status filter,
notes-free projection and one returned task per project. `matched_count` covers
the complete bounded scoped result. Every native call launches a fresh
osascript process. “Cold” here means a new service/process, not restarting Things,
clearing OS caches, simulating first-run permissions or invalidating app caches.

Instrumented native totals across the projects:

| Operation | First pass | Second pass |
|---|---:|---:|
| Typed scope resolution | 0.645 s | 0.617 s |
| Task-reference enumeration/bounds | 0.232 s | 0.236 s |
| Active-task membership | 4.649 s | 4.822 s |
| Per-task summary properties | 14.883 s | 15.092 s |

Separate three-run startup controls measured plain osascript at 0.038–0.039 s,
Foundation-only startup at 0.039–0.040 s, and dictionary extraction at
0.012–0.014 s. Compiling/running the complete workspace script with an invalid
non-dispatching operation cost 0.212–0.227 s. This last control includes parsing,
Foundation JSON work and error serialization; it is not pure process startup.

A separate layered concurrent pass took 22.751 s. Dictionary subprocesses
totaled 0.105 s; Python residual outside subprocesses and measured lock waits
totaled 0.012 s. That residual includes validation, filtering, sorting,
pagination and dispatch; it is not an isolated microbenchmark of each function.
Result serialization was about 0.08–0.75 ms per query in the initial runs.
Wire/client overhead is measured separately by the fresh-stdio acceptance,
rather than attributed to Python JSON without evidence.

`WorkspaceReads._page` serializes scans with an existing RLock. In the layered
pass, the last call waited 18.732 s before its own approximately four-second
native read. A two-task project waited 15.651 s before its 0.863-second native
read. Queue order explains small projects finishing after large ones; sequential
native work itself increases with task count. Client concurrency did not remove
that server waiting. No timeout was increased or lock/identity check weakened.

## Chosen design and semantics

Option A: `things_list_collections(kind="project", include_open_counts=true)`.
The extension is smaller than a new tool and directly answers the natural
project-summary request. Its existing discovery descriptor gains explicit mode
constraints; no descriptor or tool is removed.

The native projection reads project identity/metadata and narrow child columns,
retaining exact typed project resolution, unique active-ID resolution, ordinary
class checks, project-wrapper exclusion and exact direct parent checks. It
rechecks child columns and project collection metadata. Python validates complete
evidence groups and duplicate IDs, computes open counts and hashes relevant
evidence for cursor consistency. No native open-status count is treated as
equivalent without these checks. See [the full contract](project-summaries.md).

Counts include only observed `open` ordinary tasks present in application
to-dos and assigned directly to the exact discovered project. Completed,
canceled, logged-only/inactive children and project wrappers are excluded.
Project status is reported separately. Names may duplicate; identity never uses
title matching. Bounds are 500 projects and **500 aggregate child references**
across the entire discovery, before exclusions. Overflow, ambiguity or detected
change produces an error, without partial counts. Existing per-project queries
remain the bounded fallback for larger workspaces. No task titles, tags,
deadlines or notes are needed by this projection.

Reads remain non-atomic. All projects are scanned before project pagination,
allowing changes outside a returned page to invalidate continuation even if
counts stay numerically equal. A later membership change or transient edit may
escape detection; this is not an atomic/global snapshot. No full application
task enumeration, private database access, persistent cache or background index
was introduced.

## Results

The final direct summary measurements were **6.999 s, 6.985 s and 7.165 s**,
returning `[9, 3, 3, 40, 2, 7, 14]`, total 78. A separate instrumented native
projection took **6.729 s**, with 5.213 s in narrow count work, including 1.407 s
in active membership, and 0.350 s in typed scope resolution. The active
membership subphase overlaps its enclosing count phase and must not be added
twice. Its accompanying uninstrumented call took 6.797 s.

The final membership reader projects IDs directly from the exact native
predicate in one event, validates zero/one/ambiguous matches and exact returned
ID, then keeps a reference for the existing active class/wrapper checks. This
avoids fetching references and then issuing a separate ID event. The class,
unique identity, active scope and parent requirements remain. Native synthetic
controls cover missing, duplicate, wrong and case-mismatched returned IDs.

Before that last event reduction, the narrow count projection still varied
between approximately 8.1 and 10.9 s. Final correlated wire measurements were
**6.814 s and 6.975 s**, including **15 ms and 6 ms** outside server dispatch.
That residual includes worker scheduling, response construction, temporary
instrumentation output, protocol and client processing, not pure network cost.
Fresh-process initialization took 0.213 s. The final six-request stdio check's
summary took **6.775 s**. Further paired equivalent-workload runs, including
project discovery in the legacy timing, measured **24.263 s → 11.262 s** and
**23.972 s → 6.860 s**. The reproducible CLI comparison additionally measured
**24.287 s → 6.757 s**, with equal complete counts in all three pairs. The slower
11.262-second result spent its time in the native subprocess, not Python or
wire serialization; its specific cause was not isolated. The under-ten-second
target is achieved in multiple final samples but **not consistently**. Native
per-child identity/class/wrapper Apple Events remain the main limiting work;
maximum-size or other-load latency is not established. No timeout was increased.

The same complete scoped queries, with page size 100 and no notes, independently
matched every real count. Synthetic cases cover all statuses, logged-only
children, wrappers, empty and large projects, overflow, duplicate identities,
wrong kinds, missing/extra coverage, concurrency and changed pagination evidence.
Native helper fixtures replace every application event and cover narrow-column
change detection, bounds, kinds and parents. No destructive live fixtures exist.

Project discovery plus seven count queries becomes **one call instead of eight**.
The original five-request workflow becomes **five calls instead of 14** by also
avoiding builtin discovery and the rejected preview. These are equivalent
workflow call requirements; the new six-request acceptance actually measured
six application calls plus one diagnostic call. Diagnostic/discovery protocol
messages and independent verification queries are reported separately.

## Destination and response usability

The public creation description now contains the smallest valid Inbox preview,
states that omitted destination defaults to Inbox without `fields.when`, and
explicitly rejects native collection identity as a creation destination. Builtin
discovery preserves native ID and canonical scope, adding an Inbox-only
`creation_destination`; other builtin destinations are null. Runtime validation
remains strict and its sanitized error now explains canonical Inbox selection.
Project/area stable IDs and all scheduling/recurrence/write restrictions remain.

Protocol text and structured results remain complete, equivalent JSON payloads.
The installed MCP SDK itself serializes structured results into JSON text; both
representations are retained for compatible clients. Compact JSON whitespace
changes formatting only. Generic limitations on existing default responses are
preserved. New count responses include concise relevant coverage and limitations.

Measured serialized MCP result bytes for equivalent project summaries:

| Result | Bytes |
|---|---:|
| Original project discovery | 3,777 |
| Seven original count-query results | 16,035 |
| Original combined workflow | **19,812** |
| New complete project summary | **4,210** |

That is **78.75% fewer serialized result bytes**. Whitespace compaction alone
reduces the same discovery body from 3,777 to 3,664 bytes, only 2.99%. Payload
projection matters far more here than whitespace; serialization was not the
measured latency bottleneck. Errors, stable IDs, completeness, scope, mutation
outcomes, blockers, uncertainty and recovery details remain available.

## Acceptance and verification

Fresh-source stdio handled the six everyday requests in **11.435 s**, with six
application calls, no failed argument attempts and no unnecessary discovery.
Individual calls: Today 0.557 s; Inbox 0.377 s; summary 6.775 s; tags 0.667 s;
one complete project's open tasks 2.698 s; Inbox preview 0.361 s. Responses
totaled 15,478 serialized result bytes. All seven additional complete scoped
comparison reads passed; those are validation calls, excluded from user-workflow
timing/call counts. This is scripted expected-tool selection, not an independent
natural-language model test. [The acceptance checklist](tranche-36-acceptance.md)
tests natural selection through the actual registered MCP after reconnecting.

The actual registered connection still reported `tranche34.0`, 22/60, disabled
writes, stable instance identity and source drift. It did not advertise the new
argument. Legacy controls passed: Today 0.637 s, Inbox 0.414 s, tags 3.355 s,
one project 2.722 s, omitted-destination preview 0.374 s. Four reads were issued
concurrently; these timings include waiting. No unsupported argument was sent.
**Fresh registered acceptance of tranche36.0 is pending.** Its raw declaration
parity and independent natural-language selection cannot be verified in this
stale connection. No global registration changes or service restart were made.

The final source suite passed **1,101 tests**, with zero failures and zero skips
(23 additional tests). All 16 synthetic MCP checkers passed: mcp, workspace,
capabilities, projections, batch, sorting, lifecycle, scheduling,
scheduled_creation, batch_creation, project_creation, area_creation, ui,
tag_creation, tag_usage and everyday. Compilation of all 12 AppleScript files
passed. Python compileall, sh/zsh syntax, setup preflight, documentation/link and
privacy checks, and Git whitespace checks passed. The full suite includes
security/privacy, recurrence, scheduling, authorization, callback/recovery,
manual handoff, packaging and public-contract regressions.

A frozen-environment check initially failed because adding documentation to the
source-package manifest invalidated the editable install's metadata. A frozen
local `uv sync --frozen --python 3.11.16` refreshed only this project;
`uv sync --frozen --check --python 3.11.16` then passed, auditing 30 packages
without changes. Dependencies, lockfile and timeouts were not changed.
Intermediate new-test failures included an overly broad privacy substring
assertion, the historical declaration guard needing exact normalization of the
authorized extension, and a slow synthetic 500-row fixture. These were corrected
and passed; the fixture was made linear rather than increasing its timeout.
There are no known remaining test failures or flaky final controls.

Current source declarations and both fresh standalone entrypoints matched the
same canonical manifest, including annotations and all raw input schemas:
`b7598f1359915b74117677fd7198b174daadd767ac7cea0d67d0f0793ba7939d`.
The public tool set and other pre-existing contracts remain guarded by exact
historical declaration normalization; no old contract hash was replaced to hide
unrelated changes. The existing discovery descriptor now documents its opt-in
count mode, preserving 60 descriptors.

Separate disposable packaging checks built a new source archive/wheel under
`.local/ux-performance/packaging-final/`, then passed isolated source/wheel
installation, clean dependency cache, repeated setup, frozen dependencies,
spaces/Unicode paths, bootstrap/entrypoint EOF behavior, manifest parity, health
and six bundled native-script checks. These are verification artifacts, **not a
rebuilt or accepted v0.1.0 release candidate**. The accepted candidate was not
overwritten. A new candidate must be rebuilt and separately revalidated **after
fresh registered acceptance**; no publication occurred.

Aggregate verification explicitly skips persistent registration policy when no
private registration fixture is supplied, actual registered raw declarations,
its generic live-read phase and historical creation receipts. Independent
notes-free live comparisons and actual registered legacy controls are recorded
above. No new real creation receipt is sought or authorized. First-run/denied
Automation, other Macs/locales and maximum-size live performance were not
exercised. Raw registered declarations and independent new-schema natural
language tool selection remain unavailable until reconnecting.

Source is ready for fresh registered read-only acceptance. It is not a claim of
registered-ready or release-ready status. The remaining source limitations are
non-atomic observations, aggregate candidate bounds, native per-child event
cost and serialized workspace scans. Direct project task listings retain their
existing per-task property costs. Default tag/list responses retain generic
metadata to preserve their contracts. No persistent cache or global scan is
proposed to evade these boundaries.

Local sanitized measurement evidence is under `.local/ux-performance/` and is
ignored by Git. It contains timings/counts/byte sizes, not task titles, notes or
child IDs. No live write, UI navigation, persistent write opt-in, note request,
Shortcuts dependency, database read, background service or publication occurred.


## Files changed

Relative to the initial revision, the implementation and verification changes
are listed below. The five initially dirty documentation files also contain
pre-existing owner edits; these were preserved. The report and contract/checklist
are new repository documentation, and measurement artifacts stay ignored.

- Runtime: `src/things3_everywhere/workspace.py`, `workspace.applescript`,
  `project_summary.py`, `adapter.py`, `service.py`, `transport.py`, `tools.py`,
  `validation.py`, `server.py`, `capabilities.py`, `diagnostics.py`.
- Measurement/checking: `scripts/benchmark_projects.py`, `check_everyday.py`,
  `verify_release.py`, and schema-version expectations in `check_area_creation.py`,
  `check_project_creation.py`, `check_scheduling.py`, `check_tag_creation.py`,
  `check_tag_usage.py`.
- Tests/fixtures: `tests/test_project_summary.py`, `test_project_summary_native.py`,
  `project_summary_fixture.py`, `project_summary_native_fixture.py`,
  `workspace_fixture.py`, `contract_fixture.py`; authorized schema/version
  expectations in `test_batch_creation.py`, `test_lifecycle.py`,
  `test_native_mcp_startup.py`, `test_protocol.py`, `test_sorting.py`,
  `test_tag_usage.py`.
- Documentation/package inventory: `README.txt`, `pyproject.toml`,
  `docs/project-summaries.md`, `tranche-36-report.md`, `tranche-36-acceptance.md`,
  `workspace-reads.md`, `operations.md`, `capabilities.md`,
  `destination-creation.md`, `scheduling-observations.md`, `tag-creation.md`,
  `tag-usage.md`, `release-readiness.md`, `v0.1.0-release-gate.md`.

## Reproduce the completed checks

```sh
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python scripts/verify_release.py --output .local/ux-performance/verification-ready.json --manifest .local/ux-performance/declarations-ready.json
.venv/bin/python scripts/check_everyday.py --live-read-only --compare-scoped --output .local/ux-performance/everyday-final.json
.venv/bin/python scripts/benchmark_projects.py --live-read-only --summary-only --repeats 3 --output .local/ux-performance/optimized-final.json
.venv/bin/python scripts/benchmark_projects.py --live-read-only --compare --repeats 2 --output .local/ux-performance/compare-cli.json
.venv/bin/python scripts/benchmark_projects.py --live-read-only --wire-only --repeats 2 --output .local/ux-performance/wire-final.json
```

The benchmark now includes discovery in timed legacy workflows; the original
baseline artifact above timed seven queries alone, as explicitly labeled.
The standalone checks do not attach to the registered connection. Use the
[separate acceptance prompt](tranche-36-acceptance.md) there after reconnecting,
then rebuild/revalidate the local candidate in a separate step.
