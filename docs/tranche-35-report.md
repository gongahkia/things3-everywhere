# Tranche 35 — installation, reliability, security and release readiness

Implementation preserves public `tranche34.0`: **22 tools / 60 operation descriptors**.
No Things object was created or changed, no navigation was dispatched, and no
persistent registration/write setting was changed. No release was published.
This report records Tranche 35 separately from the untouched historical reports.

## Actual entry state and scope

Entry HEAD: `d21030e2660f11e98ded6426bdbc2e189c30b977`. The working tree already had
**51 modified tracked files and 32 untracked files**, spanning Tranches 31–34.
There was no staged diff. Entry hashes captured 186 publishable files and 2,926
protected private/configuration files. Existing changes were preserved; no pull,
reset, clean, commit, push, tag or history rewrite occurred.

Host: macOS 26.5.2 arm64, Things 3.24.1 (bundle minimum macOS 13.3), CPython
3.11.16, uv 0.9.21, Codex CLI 0.170.0. Python metadata allows >=3.11; bootstrap
accepts 3.11–3.x, with reproducible setup pinned to 3.11.16. Other OS versions,
Intel and other Python versions were not live-accepted. No separate configured
formatter, linter or type checker exists in the manifest/CI.

The first sandboxed baseline discovered 1,064 tests and failed 170 native tests
because macOS could not resolve the installed Things scripting dictionary. The
same authorized suite outside that sandbox passed **1,064 / 1,064**, with no
skips. No assertion was weakened to obtain that result.

## Changes and rationale

- `scripts/setup.py`: distinguish runtime/uv/check-out/permission failures; show
  existing/new environment intent; force checkout-local uv environment despite
  inherited project selectors; reject `.venv` symlinks; preserve --apply/--live,
  frozen dependencies, task-free default setup and disabled writes; report the
  failing stage with sanitized recovery.
- `src/things3_everywhere/transport.py`: native read subprocesses receive writes
  disabled even from an opted-in parent; missing bundled scripts fail explicitly
  before dispatch. Existing 15/20-second native/process budgets remain unchanged.
- `src/things3_everywhere/url_creation.py`: reject transfer headers and duplicate
  Content-Length framing without consuming callback state. Keep loopback, nonce,
  expiry, single-attempt, uncertainty and receipt contracts intact.
- `scripts/declaration_manifest.py`: deterministic current full declaration and
  descriptor manifest with canonical hashes, including standard MCP annotations.
- `scripts/check_registration.py`: read-only fixture inspection for current and
  legacy absolute commands, disabled writes, stale paths/configuration conflicts.
- `scripts/verify_release.py`: machine-readable evidence categories, full tests,
  all 15 synthetic checkers, compilation, docs/diff/shell/lock guards and current
  source-versus-fresh-process exact declaration comparison.
- `scripts/check_installation.py`: empty-cache, new-env source/wheel installation
  and repeat-setup checks, including spaces/Unicode and clean-shell entrypoints.
- `pyproject.toml`: explicit sdist inclusion boundary, excluding private/config
  state, historical receipts and the historical live-title fixture test file.
  The source checkout retains that file and all its historical assertions.
- `tests/test_release_hardening.py`: 14 targeted installation, registration,
  serialization, callback, notes-free child policy and subprocess regressions.
  Native-only classes in `test_area_creation.py`, `test_tag_native.py`,
  `test_tag_usage.py` and `test_independent_area_verifier.py` explicitly skip on
  non-macOS, preserving every assertion on macOS.
- `.github/workflows/offline.yml`: portable Ubuntu suite plus all 15 checkers and
  declaration generation; native dictionary acceptance is an explicit local Mac
  gate. The earlier hosted-macOS/no-dictionary assumption was unsupported.
- Documentation: README, operations, mac-setup, capabilities, Tranche 15 roadmap;
  new release-readiness guide, this report and exact final acceptance prompt.

Final production-source modification cutoff (UTC): **2026-11-19T02:26:12.211722+00:00**.
The fresh-client acceptance process must start after this cutoff; unchanged
tranche34.0 schema alone is insufficient.

Public tools.py declarations, descriptions/defaults/annotations and capability
operation descriptors are unchanged from entry. No schema bump is made for
installation/transport changes. Original historical source golden assertions are
retained, including Tranche 34's exact preservation of the previous 21 declarations.

## Tranche 34 qualifications reconciled independently

**B1:** native tag lookup searches exact IDs in application tags. If no tag member
exists, it returns native 7115 → `NOT_FOUND`, including a project ID. It does not
search unrelated collections to classify absence. A found member must be `tstg`,
with exact ID, one typed membership and checked hierarchy. Synthetic wrong-class,
duplicate, malformed and missing-ID tests reject before task scans. No concrete
acceptance defect was found; the existing error contract is preserved. A known
project's NOT_FOUND is safe rejection but not distinct wrong-kind evidence.

**B2:** historical source canonical hashes and normalized contract assertions are
available in test_capabilities, test_native_mcp_startup, test_tag_creation and
test_tag_usage plus contract_fixture. The current canonical manifest is captured
under `.local/tranche35/declarations.json`. Raw standard-client source/standalone
and fresh configured-command parity are separately verified. Historical registered
Tranche 33 tools/list serialization remains unavailable; no manifest was fabricated.

**B3:** raw annotations are observable through mcp.ClientSession tools/list from
fresh stdio processes and match source. Tag usage advertises readOnlyHint=true,
destructiveHint=false, idempotentHint=false, openWorldHint=false. The active
connector exposes reduced declarations, so raw annotation parity on that older
actual client connection remains unavailable. Hints grant no permission, imply no
stable snapshot and do not replace explicit navigation approval. Existing manual
reveal's readOnly hint concerns task-data mutation; its UI action remains explicit.

**B4:** production launcher → bootstrap/server → runtime/service → fixed native
adapter and validated URL transports has no Shortcuts/private-DB/Cloud dependency.
Import/process guards and an empty-cache isolated install corroborate source
inspection. Optional Telegram is CLI-only, absent from MCP dispatch and not needed
for setup. Archived Shortcuts reports were not edited or mistaken for dependencies.

**B5:** positive matching, paging, request-bound cursor continuation/replay/expiry
and change detection remain covered synthetically. The live Inbox control is empty.
One small known project was inspected notes-free: all 12 candidates were
returned, with no observed tags and no further page. No positive fixture was
available in the two inspected scopes. An older query cursor returned explicit
CURSOR_UNAVAILABLE after its five-minute expiry; a fresh bounded query succeeded. No global scan or fixture creation occurred.

**B6:** prior Area/task/project IDs reported missing in Tranche 34 remain historical
acceptance plus later supported-read absence. Their old receipts/reports are
preserved. No deletion/sync explanation, recreation or recovery investigation is
asserted or attempted.

## Installation, security, privacy and reliability findings

See [release readiness](release-readiness.md) for the complete supported/limited
operations, permission matrix, budgets, security boundaries and reproduction
commands. Review covered setup/bootstrap/package/lock/resources, every creation
and manual gate, stdio/callback/process lifecycle, notes projections/search,
workspace/exact-ID/batch/tag reads and receipt/log state.

Initial clean installation passed from fresh source and wheel environments,
empty dependency cache, spaces/Unicode path, clean shell, repeated setup, wheel
resources and both entrypoints. The host's pinned interpreter and installed Things
were prerequisites. This is not a clean-machine, new-TCC or Intel claim. Final
artifact installation results and hashes are recorded in the machine summary.
The wheel contains six native scripts; all twelve production/verifier AppleScripts
are compiled in the release workflow without executing mutation scripts.

No global Python or real registration was changed. Actual registration still uses
the supported absolute legacy console script with THINGS_ALLOW_WRITES=false.
Local CLI help verifies add/get/remove syntax and --no-daemon; no mcp restart
command exists. Synthetic fixtures reject wrong/stale paths, unknown extra
arguments/environment and missing/enabled write policy. Repeated fixture review
makes no change or duplicate. Upgrade preserves configuration, requires finishing
handoffs and a fresh client process. Removal is a deliberate user action only.

Native health reads installation/dictionary metadata, not tasks, and does not
activate Things. Missing app, denied Automation, timeouts, unsupported interfaces,
missing native resources and unavailable properties have synthetic tests. Actual
installed/running reads passed; stopped/not-yet-granted/denied consent and real
Apple Event timeouts were not induced. No TCC reset, Full Disk Access,
Accessibility or Cloud credential request occurred.

Callback tests cover loopback, correlation, paths, malformed/oversize headers,
slow streams, body/transfer/duplicate framing, methods, conflicting/duplicate/
error/cancel/expired callbacks, port collision and receiver close. These are
synthetic, not a new live creation. No callbacks start in read-only/preview paths.
No retry, compensation, fallback or additional write authorization is introduced.

Stdout remains protocol-only; stderr is sanitized. Normal EOF/restarts, invalid
protocol requests and identity changes are covered. A paused synthetic read child
is killed/reaped on timeout. Abrupt parent death is not guaranteed to reap native
children immediately; default SIGTERM/SIGKILL and cancellation are distinct from
clean EOF. Bounded native timeouts remain the limit for unfinished reads; no live
Things process was interrupted to test this. AnyIO's pinned default limits worker
threads to 40; service writes and per-state locks are process-local.

Notes-free reads omit notes at source. No new telemetry/index/daemon/private DB or
remote listener exists. Cursor TTL remains 300 seconds, handoff TTL 900 seconds,
with original capacities and lazy cleanup. Exact-ID reads' default notes behavior
is documented; this tranche's live task reads explicitly disable notes. Historical
creation receipts remain private/preserved; machine summaries contain declarations,
counts, statuses and hashes, not user task content or configuration secrets.

## Verification and current readiness

Final verification is recorded in `.local/tranche35/verification.json`, isolated
installation in `.local/tranche35/installation.json`, public declarations in
`.local/tranche35/declarations.json` and local artifacts in
`.local/tranche35/dist/`. These evidence files are ignored and not release payload.
The final workflow returned **PASS for its source/synthetic/fresh-standalone scope**,
with 31 passed checks and three explicitly skipped external evidence categories.
Those skips are actual-client raw declarations, live reads and historical receipts;
separate read-only observations and receipt review are recorded here and in
`registered-readonly.json`. No skipped category is promoted to a workflow pass.

| Verification | Result / evidence |
| --- | --- |
| Entry Python suite | 1,064 passed, zero skips outside the sandbox. The initial sandbox run found 170 dictionary-resolution failures; the authorized ordinary-access rerun passed unchanged assertions. |
| Final Python suite | **1,078 passed**, zero failures/errors/skips; 14 focused regressions added. |
| Synthetic MCP checkers | **15/15 passed**, including all creation, batch, workspace, sorting, history, projections, UI and tag paths. Synthetic execution is not a real Things write. |
| Python compilation | `compileall -q src tests scripts` passed. No separate formatter/linter/type-check command is configured. |
| AppleScript compilation | **12/12 passed**, compiled only; no mutation scripts executed. |
| Shell/docs/diff | sh/zsh syntax, 62 Markdown docs checks and git diff --check passed. |
| Frozen environment | Final `uv sync --frozen --check --python 3.11.16` passed. Initial verification correctly failed after packaging metadata changed; checkout-local setup synchronized the editable installation before the final complete run. Lockfile unchanged. |
| Final isolated installation | **13/13 checks passed**, new source/wheel environments, empty dependency cache, repeated setup, spaces/Unicode, native resources, task-free health and clean EOF. |
| Standard MCP protocol | Raw full schemas/annotations and operation descriptors match the source manifest for fresh wrapper, console and validated registered-command launches; writes false, stable per-process identity. |
| Active registered runtime | Original instance still reports tranche34.0, 22/60 and writes false, with on-disk drift true. No restart or claim that it loaded transport hardening. |
| Actual registered live reads | Exact accepted tag remains one genuine tstg with expected name and absent parent; Inbox usage 0 candidates/matches/status totals, scoped completeness true, no notes/items/UI/mutation. Known project: 12 notes-free summaries, none tagged. Area/tag previews returned preview with READ_ONLY and no mutation. |
| Lifecycle | Clean client EOF/relaunch and malformed/unknown/missing protocol controls pass; synthetic read timeout kills/reaps its owned child. Default SIGTERM/SIGKILL during a real native read was not induced. |
| Preservation | No entry files removed; staged diff, all 2,926 protected private/config files, original public declarations/descriptors, historical reports/receipts and uv.lock retained. |
| External verification omitted | No remote GitHub Actions or local Linux/Intel/other-Python run; no external vulnerability-database audit; no real denied/new-consent/timeout lifecycle experiment; no new live write. |

Current canonical manifest SHA-256:
`248944678724e78c021619177c1e6637c0e5334cb2cc8d40e8ea33f620b9b698`.
The exact tool-declaration hash is
`1f8ec83a770c29b4b0974b571a6b5a88783ba87157300bc90098044bf545fa4b`;
operation-capabilities hash:
`31f0a564b4d070b9912ad2b2ec46a01fec8e7f373276df171ab4125d6f91a338`.
These are declaration evidence, not loaded-code disk-hash claims.

Final local artifacts (not published):

- `things3_everywhere-0.1.0.tar.gz`: SHA-256 `396523528e04ec086dce4d48f4cf67b1c73604c76a3a8801e83fb6ee49960269`.
- `things3_everywhere-0.1.0-py3-none-any.whl`: SHA-256 `9966b76ef625ecabeb1e79f53ba9ce8f69b47523eeee35b5a94208d75e3a029c`.

The source archive contains 134 members. Archive inspection found no `.local`,
private/config payload, local /Users path or known historical live-title fixture;
the wheel contains six packaged native resources. Artifacts contain no private
receipts or task data. The archive excludes one historical fixture-bearing test
file, so it is not a substitute for the complete checkout regression suite.

| Readiness | Classification |
| --- | --- |
| Source-ready | **PASS on the verified macOS host**, including full synthetic/native regressions. |
| Install-ready | **PASS for isolated source/wheel installation on this host**, not clean-machine/TCC or Intel acceptance. |
| Registered-ready | **PENDING for Tranche 35 hardening**: fresh configured-process parity passes; the actual active client remains older. |
| Live read-ready | **Qualified PASS for inspected registered Tranche 34 workflows**; new-client Tranche 35 read acceptance remains pending and positive tag/cursor fixture unavailable. |
| Live write-verified | **Historical scope retained**; exact accepted creation controls/independent receipts remain separate, with no new write. Native tag production/independent receipts were inspected and agree on genuine unique tstg identity; persistent false policy was recorded. |
| Release-ready | **BLOCKED** pending fresh actual-client acceptance and the owner license decision; architecture/permission/live-fixture limitations remain disclosed. |

The [exact final acceptance prompt](tranche-35-acceptance.md) is the separate
new-client handoff. It authorizes read-only reads/previews and guarded disabled-write
rejection only; it authorizes no Things mutation, navigation, registration change,
publication or new tranche. Complete implementation verification and stop.

The currently connected registered instance remains
`bd58b226038da8467c11bbc83d8ea21b`, started `2026-11-19T02:03:05.513425+00:00`.
It reports tranche34.0, 22/60, writes false and on-disk drift after Tranche 35 edits.
It was not restarted. Exact current implementation acceptance therefore requires
the [separate fresh-client prompt](tranche-35-acceptance.md). A fresh process using
its configured command does not upgrade this older connection.

Historical live creation coverage is preserved per original dated reports and
private receipts, not reclassified as new writes. Missing currently available
Area fixtures and prior unverified optional-Area/movement/canceled controls remain
limited; this tranche creates no objects to repeat or manufacture coverage.

Release publication is blocked by the missing owner-selected license grant and
pending fresh actual-client acceptance of the hardening implementation. No
publication approval is requested here. Choosing a license is a separate owner
decision; restarting a user's client/registration is not performed automatically.
