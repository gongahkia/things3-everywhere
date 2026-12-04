# Tranche 09 reliability report

## Baseline and implementation

Verified clean `main` at `7cb690f` on 2026-11-15. Origin matched
`gongahkia/things3-everywhere`. Python 3.11.16, uv 0.9.21, unchanged frozen
lockfile, and 117 baseline tests passed. No pre-existing uncommitted changes
were found. The existing registration selected the checkout virtualenv executable
with `THINGS_ALLOW_WRITES=false`. No configuration was edited.

The existing low-level MCP server retains one service per stdio connection.
All handoff stages, Logbook guards, creation contracts and recurrence restrictions
were reused. The new `things_server_info` tool has an empty, strict input schema
and read-only annotation. There are now eleven tools; installed package version
remains 0.1.0 and explicit bridge schema is `tranche09.1`.

Diagnostics report runtime/platform, a non-secret service instance identifier,
service start/uptime, write policy, task-free app detection, capabilities and
session counts/limits. Source revision and source hash are frozen startup disk
evidence, not a claim about imported code; later source drift is explicit.
No task content, IDs, session handles, private paths, command lines or credentials
are returned. `health` adds task-free dictionary validation and forces read-only
composition. Missing app/platform diagnostics remain structured.

Recovery guidance now accompanies known operational/session errors. It preserves
unknown causes, uncertain write outcomes, user approval and no automatic replay.
No handoff handle, expiry, capacity, tombstone or recurrence restriction changed.

## Process lifecycle evidence

Installed CLI: `codex-cli 0.169.0`. Its help exposes list/get/add/remove/login/
logout and no restart subcommand. Official configuration documentation defines
stdio as a local process launched using the registered command and documents
`env`, `args`, `cwd`, `/mcp`, and client restart actions:
[official MCP guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

One registered bridge process was observed during inspection. This connection's
available tool catalog still had ten tools after implementation. That establishes
that the new schema was not discovered here; it does not identify a historical
failure or prove whether server state versus client discovery is stale.

Fresh production stdio processes and the synthetic protocol tests established
stable instance identity for consecutive calls, distinct identity after process
replacement, loss of in-memory snapshots, and rejection of cross-instance
handles. The launcher was exercised from a different working directory.
These tests closed only their own subprocesses normally; no existing bridge was
killed. The registered client was not restarted or reconfigured.

Multiple arbitrary Codex sessions, desktop restart/routing, executable replacement
while running, and arbitrary reconnection continuity remain **unverified**. A
registered command selects what starts next; it cannot replace already imported
Python code. A recreated environment is not automatically adopted by a running
interpreter. No claim is made that every Codex conversation owns a separate
process. The earlier `SESSION_UNAVAILABLE` root cause remains **unknown**.

## Deployment and CI

A checkout-relative shell launcher resolves the local Python interpreter and
uses a stdlib startup boundary with sanitized errors, runtime/dependency checks
and checkout validation. It does not run uv or install packages on connection.
The previous absolute console script remains supported; the launcher avoids its
embedded shebang dependency when the checkout virtualenv is recreated.

Setup validates platform/Python/uv, defaults to preflight, and requires explicit
`--apply` to sync the pinned interpreter/lockfile, run health and verify synthetic
MCP. An additional `--live` opts into bounded task reads. It never registers MCP,
changes write policy persistently, installs services, deletes data or sends
messages. Preflight and frozen environment consistency were checked here;
installation on a fresh Mac remains unverified. `uv sync --frozen --check`
reported no changes required for the existing 30-package environment.

A Linux/macOS GitHub Actions workflow was added with pinned Python and uv,
frozen dependencies, the full offline suite, synthetic MCP, compilation,
documentation and shell/diff checks. AppleScript helper tests are platform-gated
and synthetic; full app-dictionary compilation is local only. **GitHub execution
has not occurred** because nothing was committed or pushed.

## Verification outcomes

| Category | Result |
| --- | --- |
| Implemented | Diagnostic tool, health CLI, recovery guidance, launcher/bootstrap, setup, CI and operational documentation. |
| Offline-tested | 127 tests passed, including nine diagnostic tests, existing lifecycle tests and process-replacement integration. 34 focused handoff tests passed. Synthetic MCP discovered eleven tools and passed with zero Telegram requests. |
| Local static checks | Python compilation, AppleScript compilation, documentation checks, shell syntax and `git diff --check` passed. |
| Live-tested read-only | Things detection/dictionary, repeated diagnostic identity, all eleven tools, Today (three results, truncated), Inbox, synthetic no-match title search, one stable-ID read and digest formatting passed. Writes disabled, zero Telegram requests. Launcher passed from another working directory with distinct identities for separate processes. |
| Logged lookup today | **Unavailable positive verification:** the previous disposable ID returned `NOT_FOUND`; a bounded exact-ID Logbook count was zero. No disappearance-based completion inference was made, no title substitution was used, and nothing was restored or recreated. Tranche 08.1 synthetic regression tests pass; its earlier live read-only evidence remains historical. |
| Manually verified | No new manual task edit or Cloud sync test was performed. Previously verified reading/creation/iPhone sync/title/notes/deadline results remain historical evidence. |
| Formal completion handoff | Still unverified after Tranche 08.1. The failed historical session remains consumed. |

The first post-change suite exposed checker fixtures expecting the original
read-only call set; those fixtures now include the new diagnostic calls and
retain their no-mutation assertions. All final offline checks pass.

## Files and next actions

Runtime changes: `diagnostics.py`, `bootstrap.py`, `service.py`, `server.py`,
`tools.py`, `cli.py`, `errors.py`, `handoff.py`. Developer tooling:
`scripts/run_mcp.sh`, `scripts/setup.py`, `scripts/check_mcp.py`,
`.github/workflows/offline.yml`. Tests: `test_diagnostics.py`, `test_protocol.py`,
`test_mcp_check.py`, `fake_server.py`. Documentation: `README.txt`,
`docs/operations.md`, `docs/mac-setup.md`, `docs/manual-handoff.md`, this report.

The registered MCP needs a user-controlled reconnect/restart to discover the new
tool. Finish any handoff first, reconnect, call `things_server_info` twice on that
connection and check eleven tools, schema, stable instance and writes disabled.
Changing registration to use the wrapper is optional and manual; the existing
command can load the implementation after reconnect. No global write opt-in,
real task mutation, snapshot persistence, background service, remote hosting,
Telegram request, commit or push occurred.

Recommended Tranche 10 scope: a separately approved formal completion handoff on
a user-selected disposable open task after reconnection, plus a documented CLI/
desktop multi-session/restart matrix. Establish routing and lifecycle evidence
before considering new editing capabilities. A new live logged-task positive
check requires an accessible, explicitly selected target; none was fabricated.
