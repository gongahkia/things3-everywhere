# Native MCP release verification

For the current checkout, see [operations](operations.md) and
[permissions](permissions.md). Fresh acceptance in a registered client is
pending. Since the accepted `tranche34.0` candidate, the source added Touch ID approval, guarded task and project edits, delete and Put Back through Things' Trash, checklist and heading reads, start lists, projects with headings, and a shared-folder route for assistants that can only use files. Historical evidence does not cover these. See [permissions](permissions.md) and [command-line assistants](command-line-assistants.md).

The historical Tranche 35 candidate used `tranche34.0`, 22 tools and
60 operation descriptors. Both it and this checkout have package version
`0.1.0`. Check the schema and manifest to distinguish them.
The owner selected MIT for project-owned material and accepted Classification B
evidence equivalence for this v0.1.0 candidate. The [release-gate record](v0.1.0-release-gate.md)
is the current decision record; the Tranche 35 report and acceptance prompt remain
historical evidence. See [license scope and dependencies](license-dependencies.md).

## Requirements and installation

The historical Mac baseline was macOS 26.5.2 arm64, Things 3.24.1, CPython 3.11.16,
uv 0.9.21 and Codex CLI 0.170.0. The installed Things bundle declares macOS 13.3
as its minimum. Treat macOS 13.3+ with compatible Things as the deployment target,
not a claim of testing every OS release. Intel Macs, other macOS releases and
Python 3.12–3.14 have not been exercised in this tranche. Package metadata permits
Python >=3.11; bootstrap accepts Python 3.x >=3.11. Use the pinned 3.11.18 runtime
for reproducible installation and release verification. Live access requires macOS;
portable synthetic checks do not establish native or live compatibility.

With uv 0.13.12 and the pinned Python, a cross-platform resolution targeting
macOS 13.3 found wheels for all 29 runtime dependencies on Apple Silicon.
For Intel, [cryptography 50.0.2](https://pypi.org/project/cryptography/50.0.2/#files)
has no compatible wheel. The same lock resolves with source builds allowed.
The [build prerequisites](https://cryptography.io/en/50.0.2/installation/)
then apply. An Intel build and native execution remain unverified.

Run from the complete checkout:

```sh
python3 scripts/setup.py
python3 scripts/setup.py --apply
```

Default setup inspects prerequisites and proposes actions without spawning an
installer, registering MCP or reading tasks. Apply synchronizes the frozen lock
into `.venv`, checks task-free health and runs the synthetic MCP checker. The
script reports the failing stage and recovery without printing raw subprocess
errors. Python, uv, complete native resources and executable launcher permissions
are checked. Existing `.venv` is synchronized; a symlink is rejected for review.
Inherited uv project selectors cannot redirect the installation. uv may download
the pinned interpreter and dependencies and use its normal cache; no sudo or
global Python installation is required. No lock regeneration occurs.

`--apply --live` adds an optional bounded check of real tasks without notes.
To exercise a note projection separately, use
`scripts/check_mcp.py --live --include-notes` with the checkout Python.
Health reads app metadata and the public scripting dictionary, not task content;
it does not activate Things or test Automation consent. Missing Things makes
health fail even if dependency installation succeeded.

Native AppleScript files ship inside the wheel. The source archive uses an
explicit code/tests/scripts/setup-document allowlist, excluding `.local`, receipts,
credentials, configuration and historical live reports. Tests contain synthetic
data; `test_tag_creation.py`, containing a historical live tag-title fixture, is
excluded from the sdist. The complete source-checkout test suite retains it.
A source archive is not the complete development documentation checkout.

## Registration, upgrades and removal

The syntax below was checked against local Codex CLI 0.170.0 help and the
[official MCP guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli):

```sh
repo_root="$(pwd -P)"
codex mcp get things3-everywhere --json
# First installation only, after reviewing any existing registration:
codex mcp add things3-everywhere --env THINGS_ALLOW_WRITES=false -- "$repo_root/scripts/run_mcp.sh"
```

These registration commands are user actions; setup and verification do not run
`add` or `remove`. If already registered, inspect rather than adding a duplicate.
The existing absolute `.venv/bin/things3-everywhere-mcp` console command remains
supported. The wrapper is preferred for new registrations because it re-resolves
the checkout environment. A wrong checkout path, extra arguments, inherited
write-policy variables, write-enabled/missing write settings or disabled tool
selection require review. `scripts/check_registration.py PRIVATE_FIXTURE.json`
inspects `codex mcp get --json` output without printing paths or secrets.

Upgrade deliberately: finish manual handoffs, obtain the chosen source revision,
rerun setup and start a new client. Keep registration and its false write setting.
No installer pulls, resets, cleans or replaces user configuration. Moving a
checkout requires the user to update the absolute registered path; do not silently
rewrite it. Uninstallation is deliberate `codex mcp remove things3-everywhere`
followed by manual removal of the chosen checkout/environment. Review private
receipts before removing local files. No removal is performed automatically.

A running interpreter does not reload source edits, a recreated `.venv`, or new
tool schemas. Distinguish source declarations, a fresh standalone process, the
actual registered client connection, and startup disk observations. Finish active
handoffs, exit the CLI with `/quit`, and launch `THINGS_ALLOW_WRITES=false codex
--no-daemon` from the checkout. CLI help confirms `--no-daemon` avoids the shared
background server; there is no `codex mcp restart` command. In that new session,
inspect `/mcp`, declarations and two `things_server_info` results. A matching disk
hash is not loaded-code identity. The [final prompt](tranche-35-acceptance.md)
provides the separate registered gate. No process is killed by verification.

## Automation and native errors

| Condition | Evidence and recovery |
| --- | --- |
| Things absent | App discovery/health returns `APP_NOT_FOUND` without task access. Install Things or review `THINGS_APP_PATH`. |
| Installed, not running | Task-free health still reads bundle/dictionary only. Explicit task operations may start Things through normal Apple Event behavior; health does not send them. This stopped-app transition was not exercised live. |
| Running normally | Explicit bounded notes-free reads are supported. Their success applies only to that launching app's current permissions. |
| Consent not granted | The first explicit native access may prompt for Automation. Not reproduced by resetting TCC. |
| Consent denied | Synthetic `-1743` maps to `PERMISSION_DENIED`; allow the launching app to control Things under Privacy & Security → Automation. No automatic TCC reset. |
| Apple Event timeout | Native `-1712` or subprocess deadline maps to `TIMEOUT`. Read failures are not empty success. Never automatically retry an uncertain write. |
| Incompatible dictionary | Public term/feature checks return `UNSUPPORTED_INTERFACE` before requested dispatch. |
| Unavailable property | Operation-specific `PROPERTY_UNAVAILABLE`/`UNSUPPORTED_INTERFACE` is distinct from an absent object. |
| Unknown/inaccessible ID | Typed lookup absence returns `NOT_FOUND`; this establishes neither deletion, completion nor sync causation. |
| Missing bundled script | `SCRIPT_UNAVAILABLE` directs reinstallation before dispatch. |

No Things Cloud token, private database, Accessibility permission or Full Disk
Access is required. Real denied/not-yet-granted consent, stopped-app behavior and
real timeouts remain unexercised; their error paths have synthetic coverage.

## Reliability, security and privacy

The stdio launcher executes a checkout-local Python without runtime installation.
JSON-RPC uses stdout; sanitized diagnostics use stderr. Standard-client checks
observe raw tools/list schemas/annotations, two stable diagnostic calls and clean
EOF. Independent launches get independent instance identities. Invalid JSON,
unknown tools, missing arguments and rejected private fields are tested without
logging rejected values. CLI logs suppress raw SDK tracebacks and arguments.

AnyIO's pinned default thread limiter bounds concurrent synchronous handlers to
40 workers; per-service write locking serializes creation attempts. Workspace and
handoff state have their own locks and capacities. These are process-local bounds,
not cross-process serialization. Cancellation of a thread-backed native read can
wait for its existing subprocess deadline. `subprocess.run` timeout kills/reaps
its owned child (tested with a paused synthetic process); Apple Event and process
budgets remain 15/20 seconds. Abrupt SIGKILL or default SIGTERM can terminate the
parent before a native child completes; no cross-process exactly-once or OS-wide
cleanup guarantee is made. EOF and controlled shutdown are distinct from a crash.
No live process was interrupted during a real Things operation.

Creation gates require explicit execution and process-local write opt-in before
dispatch; human authorization of the exact request remains external. A preview is
neither approval nor a reservation. Native read children receive writes disabled,
even from an opted-in parent. Fixed scripts receive JSON through stdin with no
shell interpolation. URL construction accepts validated fields, never raw URLs
or callback endpoints. Existing-task edits retain `RECURRENCE_UNSAFE`; scheduled
creation retains `SCHEDULING_UNVERIFIED`. There is no retry, fallback, compensation
or automatic repair after uncertain creation.

Callbacks bind `127.0.0.1` only, reserve an ephemeral port, use 256-bit correlation,
validate paths/Host/peer and consume one result. Wrong correlation, duplicates,
conflicts, errors, cancel, expiry, malformed requests, header budgets, body or
transfer headers, duplicate Content-Length, port collisions and shutdown have
synthetic coverage. Unexpected methods have no mutation handler. Request headers
are bounded to 8 KiB and the original operation deadline; HTTP logging is disabled.
Read-only operations and previews never start this receiver. The receiver is an
operation-scoped correlated local acknowledgement channel, not a remote MCP
server or a permanently running service. A callback alone does not verify creation;
private exact-ID read-back and the uncertainty model remain authoritative.

Notes-free projections omit note access at the source. Explicit workspace note
search is bounded to 100 candidates, 20,000 characters per note and 512 KiB total;
notes-free summaries are not permission to search notes. Exact-ID task reads
include notes by default unless explicitly disabled. Batch note access is opt-in
and bounded. Workspace/tag-usage scans require explicit scope, cap candidates at
500, and fail without fabricated partial counts when over budget. Tag usage
returns no titles or notes, distinguishes candidates/observed matches/filtered
matches/page entries and declares scoped rather than global completeness.
Direct/inherited provenance and Things UI-filter equivalence remain unestablished.

Cursors expire after five minutes, are request/process-bound and single-use on
continuation, and reject detected changes without claiming atomicity. Manual
snapshots expire after 15 minutes, with capacity 32 and bounded tombstones; cursor
capacity is eight. Expiry cleanup is lazy at the next relevant operation, and all
state disappears on process exit. There is no expiry daemon, persistent task
index or task-content telemetry. Private creation receipts are deliberately
preserved, not treated as ephemeral logs. The optional Telegram CLI is separate
from MCP and not reachable through MCP dispatch; it is not a setup dependency.
No Shortcuts modules, CLI route, server, Cloud tokens or private DB are reachable
from native MCP startup and supported operations.

MCP annotations are advisory. Stateful handoffs and cursor-bearing reads use
non-idempotent hints. Both `things_reveal_manual_change` and `things_show_item`
declare `readOnlyHint=false`. They can change focus or selection. Neither
changes task data. Each UI action needs explicit user intent.

## Reproducible verification

```sh
mkdir -p .local/release-v0.1.0
.venv/bin/python scripts/verify_release.py \
  --output .local/release-v0.1.0/verification.json \
  --manifest .local/release-v0.1.0/declarations.json
uv build --out-dir .local/release-v0.1.0/dist
.venv/bin/python scripts/check_installation.py \
  --sdist .local/release-v0.1.0/dist/things3_everywhere-0.1.0.tar.gz \
  --wheel .local/release-v0.1.0/dist/things3_everywhere-0.1.0-py3-none-any.whl \
  --output .local/release-v0.1.0/installation.json
```

The release verifier runs the full suite, all 18 synthetic MCP checkers,
compilation, shell syntax, documentation, diff and frozen environment checks.
It also compares source declarations with two new standalone processes.
AppleScript compilation requires macOS and the Things dictionary. On Linux,
skipped platform requirements leave the overall status `INCOMPLETE`.

The CI matrix runs offline tests on Ubuntu and macOS. The Mac job exercises
app-free AppleScript handlers and skips tests that need a missing Things
dictionary. A passing matrix alone cannot establish live compatibility.

The installation checker starts with new virtual environments and an empty uv
dependency cache, downloads frozen dependencies, checks repeated setup and wheel
entrypoints in a spaces/Unicode path, then removes only its own temporary files.
The host's existing pinned Python is allowed. This is isolated install acceptance,
not a clean-machine/TCC/Intel acceptance claim. No task access occurs.

For configuration comparison, privately capture `codex mcp get
things3-everywhere --json` and pass its path with `--registered-config`. Only a
validated local wrapper/legacy console command with explicitly disabled writes
is launched. This is a **fresh process using registered configuration**, not the
existing client's MCP connection. Raw current tools/list annotations are observed
there; historical registered Tranche 33 declarations remain unavailable. Canonical
manifests include descriptions, complete input schemas, available annotations,
operation descriptors and SHA-256 hashes over sorted compact ASCII JSON. Existing
historical source golden assertions remain in the full suite.

Machine summaries label source-only, synthetic, fresh standalone, actual registered,
live read-only and historical live-write evidence separately. Skips/failures remain
visible; a verifier PASS covers its stated scope, not overall release approval.
Install/package checks and registered evidence are separate mandatory gates.
The owner-approved Classification B policy below applies only to this v0.1.0
candidate; skipped raw actual-connection checks remain skipped in machine reports.
Keep `.local/tranche35/` and its original artifacts untouched when rebuilding.

| Readiness status | Required evidence |
| --- | --- |
| Source-ready | All source and synthetic checks pass, with platform scope disclosed. |
| Install-ready | Isolated source/wheel installation passes with documented prerequisites. |
| Registered-ready | Original strict requirement: a new actual Codex client loads the intended implementation and exact declarations. For this v0.1.0 candidate only, the owner accepts the documented Classification B equivalent evidence. |
| Live read-ready | Explicit supported read workflows pass against actual Things data, with fixture gaps disclosed. |
| Live write-verified | Historical separately approved exact creation controls retain their independent receipts; no new write is required here. |
| Release-ready | Mandatory security/install/docs checks and the applicable registered gate pass; licensing is applied to artifacts and platform/permission/fixture limitations are disclosed within the tested scope. Publication requires a separate owner action. |

## v0.1.0 owner-approved evidence equivalence

On 2026-11-19 the owner explicitly accepted Classification B as sufficient
registered-declaration evidence for this candidate. This replaces the strict
raw registered-parity gate for this release decision only; it does not claim that
the original strict requirement was met or change historical acceptance results.

| Evidence category | Acceptance result |
| --- | --- |
| Current source-generated declarations | Full canonical equality verified. |
| Fresh standalone raw MCP wire declarations | Full equality verified, including schemas and annotations. Separate process. |
| Actual registered runtime | Fresh identity, configured launcher, disabled writes and launch provenance corroborated. |
| Registered model-facing declarations | All 22 names/descriptions, 60 descriptors and 21 exposed schema shapes match. |
| Actual registered raw declarations | Unavailable; complete raw constraints, defaults, annotations and the manual-change conditional schema remain unverified on that connection. |

The rationale is independent source/wire agreement and corroborated actual-runtime
provenance, with no demonstrated mismatch and unchanged safety policy. Codex
0.170.0's embedded connection lacks an accessible raw-catalog endpoint. The
separate shared daemon does not own that thread, so its catalog is not equivalent
evidence. A future supported same-connection interface may permit a stronger
check; no monitoring, restart, proxy or implementation change is scheduled.

The resulting classification is **Registered-ready under owner-approved
Classification B evidence equivalence**, not exact raw registered parity.
Production or public-interface changes invalidate reuse of this acceptance and
require fresh registered acceptance. Licensing, metadata and documentation edits
alone preserve the existing implementation evidence when production hashes and
declarations remain unchanged.

Intel execution, other macOS/Python configurations, real first-run/denied
Automation, positive live tag matching/nonempty cursor continuation and abrupt
parent-death cleanup retain their stated limits. Under the existing host-scoped
release policy these are mandatory disclosures, not mandatory additional live
experiments for v0.1.0. Synthetic coverage is not equivalent live evidence and no
broader platform or cleanup guarantee is granted. A genuine installation,
declaration, authorization, licensing or security failure remains a blocker.

See the [current release-gate record](v0.1.0-release-gate.md) for verification and
the separate readiness classifications. [Tranche 35 findings](tranche-35-report.md)
retain the historical pre-decision state.
