# Verification checklist

See [operations](operations.md) for current checks. The historical Mac controls
below document [production creation routing](destination-creation.md).
The three AppleScript project attempts remain failed placement acceptances.
The placement reader passed its existing-task positive control. A separately
approved title-only native URL control subsequently passed exact-ID content and
direct-project placement (one project match, zero Inbox matches). That is a
separate result, not a rewrite of earlier failures. Optional project fields and Area placement were still untested at that point. A later separately approved Tranche 12.4
integrated title-only creation passed independent same-task identity, content and
placement reconciliation. The original accepted-unverified assessment is retained;
its independent checker had rejected the supported selected-to-do class. No
further creation is authorized. See the [reconciliation](destination-creation.md#tranche-124--integrated-creation-kind-reconciliation).
The separately approved Tranche 12.5 combined project request also passed
production and independent content/placement verification. Tranche 12.6 shares
that URL backend with title-only direct-area creation, with optional area fields
blocked. The original read returned zero Areas. Later, separate
[Tranche 32 controls](tranche-33-report.md) verified an empty Area, one
direct-Area task and a title-only project in the Area. The previous registered Codex process was stale despite fresh standalone
checks. On 2026-11-16, the newly launched Codex session passed actual registered-tool
checks for `tranche12.6`, thirteen tools, stable identity, disabled writes, workspace
reads and a combined project preview. No new creation is authorized. Automatic
existing-task execution remains not yet safe; see the [Tranche 13 assessment](tranche-13-report.md).

The historical development-environment statements below are retained as historical
evidence; they do not describe the installed Things runtime now.

Documentation/source review date: **2026-10-25**. Automated checks use synthetic data and mocked adapters/HTTP. No Things item was mutated and no Telegram API request or real send was made during this work. Official documentation and dependency downloads were external requests.

Tranche 04: the user confirms Things is intentionally absent on the development
Mac. This is an expected dependency limitation. No app-location search, launch,
installation, or permission prompt was attempted. See the [target-Mac runbook](mac-setup.md#portable-verification-on-a-mac-with-things-installed)
and [Tranche 04 report](tranche-04-report.md).

| Verification class | Current status |
| --- | --- |
| Offline validation | PASS — synthetic transport, missing-dependency fixtures, and mocked HTTP. |
| Live read-only MCP | BLOCKED / NOT TESTED — app absent on development Mac. |
| Live task writes | NOT TESTED. |
| Telegram delivery | NOT TESTED. |
| iPhone workflow | MANUAL VERIFICATION PENDING. |

| Check | Evidence / next action |
| --- | --- |
| No credentials or personal task data in publishable files | Ignore rules, placeholder-only .env.example, synthetic fixtures, local diff/content review. The lightweight pattern check is not a comprehensive secret scanner. |
| MCP starts and handles actual tool calls | Fake composition now runs production main/SDK/stdio: initialize, 7-tool discovery, successful reads, structured errors and validation failures. A separate real backend with an absent fixture path returns APP_NOT_FOUND without falling back. This is offline validation, not a successful Things read. |
| Read-only mode rejects live-write requests | Every mutation handler and adapter/transport gates tested with fakes. The read-only subprocess fixture fails on entry to any adapter mutation method and fails its process if an attempt occurred. Default is disabled. |
| Previews do not mutate | All three mutation contracts tested with opt-in both off and on. Existing-task previews can read their target. |
| Controlled write test remains user-invoked | [Disposable-task procedure](manual-write-test.md), never run here. Live existing-task writes remain blocked. |
| Digest preview makes no Telegram request | Fake and live-read orchestration tests inject forbidden senders. The “live-read” unit test uses a fake service. |
| Real sending requires explicit execution | send-once defaults to dry_run; only --execute requests delivery. No token or destination CLI arguments. |
| Telegram errors are safe | Mock authentication, bad-chat, rate-limit, invalid response, timeout, split-message partial delivery, and secret-in-traceback tests. |
| Shortcuts variable selections are explicit | [Guide A/B](iphone-shortcuts.md) distinguishes literals, tokens, Title/ID properties and the selected whole Item. |
| Completion receives only the chosen item | Single selection, count equals one, cancelable confirmation, then Edit Items with SelectedTask. Requires a user-run disposable-task check. |
| Phone automation has a locked-device test | Separate manual and locked tests documented. Neither has been run on an iPhone. |
| Phone Telegram length and receipt checks precede task delivery | Offline Base64 preflight and synthetic send procedure in [Guide C](iphone-telegram.md). Device tests pending; Python tests do not validate Shortcuts wiring. |
| No duplicate daily sender is enabled | No scheduler or phone automation was installed here. User must inspect their own automations before enabling one sender. |

Run from the repository root with writes disabled.

    export THINGS_ALLOW_WRITES=false
    uv run --frozen python scripts/test_offline.py -v
    uv run --frozen python -m compileall -q src/things3_everywhere tests scripts
    uv run --frozen python scripts/check_docs.py
    uv run --frozen python scripts/test_offline.py --checkers
    git diff --check

The suite uses synthetic data. On macOS, some checks require the installed
Things scripting dictionary. Record skipped checks and any recurrence of the
[projection timeout](operations.md#outstanding-projection-test-timeout).

## Integration checks still required

On a Mac with Things installed, first ensure the intended reviewed code is present;
uncommitted files are not automatically on GitHub or the other Mac. Follow the
existing [Mac setup runbook](mac-setup.md#portable-verification-on-a-mac-with-things-installed)
for dictionary inspection, diagnostics, manual Automation consent, and
`scripts/check_mcp.py --live`. That script uses production stdio MCP calls
without notes and prints only aggregate results. Add `--include-notes` only
for a deliberate note projection check. Compare actual list semantics
privately. Confirm supported fields, tags, localization and
permission errors. List names currently assume English Things. Recurrence,
start-date handling and deadline clearing remain unsupported until safely
established; do not infer Cloud sync from local success.

For this checkout, verify the following on the Mac.

1. On a fresh registered connection, compare full and compact
   [runtime evidence](operations.md#runtime-evidence-and-stale-connections).
   Both responses should show the same instance and schema with both write
   gates disabled. Only the full response should include `capabilities`.
2. On an approved scope with multiple items, compare `matched_count` with
   `count` from [`--all-pages --summary`](workspace-reads.md#pagination-and-consistency)
   using a small page size. Confirm `pages_read` exceeds one.
3. With permission to read every discovered project, use the
   [project benchmark](workspace-reads.md#discovery-and-scopes). The original
   cursor failure needs nine projects with multiple open tasks each. Record
   missing coverage if there are fewer. No fixture creation is needed.

On iPhone, build the native shortcut, check the filter and variable selections, exercise populated/empty states, then perform the separate locked-phone test. Test cancellation before trying completion on the user-identified disposable non-repeating task. Test optional Telegram with synthetic text only after the offline length preflight and review of the fixed destination and privacy boundary. Confirm malformed/mismatched receipts cannot reach the success notification. Inspect existing automations yourself; this review cannot determine whether another phone or Mac already sends your briefing.

Record the iOS/Things versions and pass/fail outcomes privately, without titles, IDs, tokens, response dumps, or screenshots. Calendar overlap/all-day behavior remains unverified and separate. See the [Tranche 03 report](tranche-03-report.md) for the exact automated checks and source review.

## Scope and source notes

The [Mac setup](mac-setup.md), [Telegram guide](telegram-setup.md), [iPhone guide](iphone-shortcuts.md), and [phone Telegram guide](iphone-telegram.md) contain primary-source links. Corrections to common assumptions: native Open List is not a task query; start-date-only filters are not a complete Today list; native Edit Items is not undoable; repeating early-start deadline properties can differ from final deadlines; a timeout can follow successful delivery.
