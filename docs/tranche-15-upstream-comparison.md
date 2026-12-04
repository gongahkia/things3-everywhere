# Tranche 15 — upstream source comparison

Source review date: 2026-11-16. No upstream package was installed, imported,
executed or connected to Things. No upstream tests or live mutation claims were
independently reproduced. Feature implementations, source-level checks, test-file
presence and reliable live acceptance are different evidence classes. This is a
targeted source audit, not certification of every code path or version.

| Repository | Pinned revision | Inspected implementation paths |
| --- | --- | --- |
| hald/things-mcp | `3cc3f4347c34172bfb4814cdbe1ed60d0a90f496` | `src/things_mcp/server.py`, `url_scheme.py`; source tree test inventory. |
| than/things-mcp | `c7cfb0094db774d12dc88a91f0dcff244e0ae83d` | `reads.py`, `read_backend.py`, `writes.py`, `runner.py`, token-resolution section; earlier same-revision [review](upstream-review.md). |
| nicholaspoz/things_mcp | `fd1d0540127e43c264c030b9bf206d17d02ab67c` | Gleam tool/argument definitions, `applescript.gleam`, `write_checks.gleam`, todo/project/move/list operations, Erlang subprocess runner and validation. |
| razielpanic/things-mcp | `2cb7da10e6e7ee956f6dc83b8667501b6054e3a0` | `reads.py`, `logbook.py`, `checklist.py`, `writes.py`; earlier recurrence reader review. |
| artyomsklyarov/suur-things-mcp | `018791c058c02eef6cb3f41d746e0a7d7285ed2f` | `reads.py`, `server.py`, `urlscheme.py`, organization launcher and test inventory. |

## hald: useful discovery breadth, database dependence

[Server source](https://github.com/hald/things-mcp/blob/3cc3f4347c34172bfb4814cdbe1ed60d0a90f496/src/things_mcp/server.py)
implements title/notes search, combined date/status/tag/parent filters, headings,
tag usage, recent activity, date-windowed Logbook and optional compact pagination
through `things` library reads (private SQLite). Logbook code deliberately filters
completion/cancellation time rather than creation time. Pagination often slices
already-fetched lists; an output limit is not a backend-work budget.

[URL source](https://github.com/hald/things-mcp/blob/3cc3f4347c34172bfb4814cdbe1ed60d0a90f496/src/things_mcp/url_scheme.py)
supports public creation, projects, checklists, scheduling, updates, JSON and show.
It can dispatch again through `open` after an AppleScript-shell dispatch failure.
No exact-field post-verification is established by that runner. Token redaction
and encoding address different concerns from recurrence eligibility and delivery
uncertainty. Do not copy the retry fallback or assume an executed URL was applied.

Takeaway: adopt bounded notes discovery and lifecycle-period UX through public
reads; retain our callback/verification and no-retry boundary. Relevant filtering,
formatter and URL tests exist but were not run here; live reliability is unverified.

## than: interchangeable read surfaces have unequal semantics

[Backend selection](https://github.com/than/things-mcp/blob/c7cfb0094db774d12dc88a91f0dcff244e0ae83d/src/things_mcp/read_backend.py)
defaults to auto-probing SQLite, otherwise AppleScript, caching its choice. Thin
database wrappers provide search, filters, recent activity and collection/detail
reads. Backend interchangeability does not prove identical fields or filter scope.
Our earlier pinned review documents those differences and database token fallback.

[Write code](https://github.com/than/things-mcp/blob/c7cfb0094db774d12dc88a91f0dcff244e0ae83d/src/things_mcp/writes.py)
uses public URLs. Creation compares pre/post UUID sets and requires a unique new
same-title match, but returns `ok: true` even if no match was verified. Updates
return success after dispatch without checking intended fields; token-bearing
URLs are redacted. This is better described as dispatch acknowledgement, not
verified mutation. Do not adopt automatic database probing or title-based creation
identity instead of our correlated callback ID.

Takeaway: consistent tool UX is useful, but transport-specific capability and
evidence reporting is necessary. Public-only mode must not secretly read settings
to obtain a token. Existing upstream tests do not constitute our live acceptance.

## nicholaspoz: public AppleScript with meaningful read-back work

[AppleScript adapter](https://github.com/nicholaspoz/things_mcp/blob/fd1d0540127e43c264c030b9bf206d17d02ab67c/src/things_mcp/applescript.gleam)
and [tool operations](https://github.com/nicholaspoz/things_mcp/tree/fd1d0540127e43c264c030b9bf206d17d02ab67c/src/things_mcp/tools)
use local public AppleScript, not a cloud API. Capabilities include project details,
project creation/completion, task movement/detachment, tags, areas and title search.
Task operations use stable IDs; some container choices remain name-based.
The Erlang runner bounds time/output and sanitizes errors; date construction is
locale-aware rather than relying on arbitrary date parsing.

[Write checks](https://github.com/nicholaspoz/things_mcp/blob/fd1d0540127e43c264c030b9bf206d17d02ab67c/src/things_mcp/write_checks.gleam)
provide supplied-field/placement/status read-back and status preservation. That is
substantive verification work, not merely URL dispatch success. It still does not
establish our required recurrence eligibility, atomic precondition or exact target
class contract for all operations. No independent live acceptance was performed.

Takeaway: project reads/navigation/organization need not require SQLite. Borrow
the public-interface direction, not unverified safety assumptions or name-based
destination targeting. No source was copied.

## razielpanic: rich diagnostics with a different eligibility policy

[Read/logbook modules](https://github.com/razielpanic/things-mcp/tree/2cb7da10e6e7ee956f6dc83b8667501b6054e3a0/src/things_mcp)
use `things` and direct SQLite for rich context, evening, checklist, recurrence and
history. These capabilities are not evidence that our public adapter exposes the
same data. [Write code](https://github.com/razielpanic/things-mcp/blob/2cb7da10e6e7ee956f6dc83b8667501b6054e3a0/src/things_mcp/writes.py)
combines public AppleScript/URL dispatch with database read-back, temporal/status
checks and anomaly reporting. It explicitly reports unexpected closure without
automatically reopening the item; preserving that no-compensation principle is useful.

Its template-move refusal permits unknown recurrence and generated instances to
proceed, unlike our fail-closed policy. Private repeat fields and temporary read
failure are not a proven nonrecurrence contract. A delayed post-read is not atomic
attribution of a change. Do not transplant that eligibility decision or persistent
task-containing anomaly logs without a separate privacy assessment.

Takeaway: per-operation state feedback and honest uncertainty are valuable. Rich
database context remains optional experimental work; source comments about prior
live checks are upstream claims, not independent verification here.

## suur: compact workflows and partial verification

[Read source](https://github.com/artyomsklyarov/suur-things-mcp/blob/018791c058c02eef6cb3f41d746e0a7d7285ed2f/src/suur_things_mcp/reads.py)
uses private SQLite/`things` for compact cards, dashboards, overview and stale-work
cohorts. Some raw queries use immutable mode; do not adopt it as a general promise
of fresh live WAL data. [Server source](https://github.com/artyomsklyarov/suur-things-mcp/blob/018791c058c02eef6cb3f41d746e0a7d7285ed2f/src/suur_things_mcp/server.py)
adds public-URL batches, new projects, checklists, scheduling, show and repository
workflow features. Batches have count/size caps but acknowledge dispatch rather
than each object's verified contents.

Update handling checks existence/tags and polls a modification stamp. This is
partial evidence, not exact requested-field verification: concurrent changes can
move that stamp, and a failed post-read returns `None`, which also differs from a
previous non-None stamp. Nested agent organization and a dashboard are product
choices, not requirements for this MCP's core. Neither was executed here.

Takeaway: compact projections and small explicit batches are useful. Preserve
exact-field verification, privacy boundaries and independent user authorization.
Do not infer recurrence safety from existence or a changed timestamp.

## Interface and reliability summary

| Candidate | Public-interface capabilities | Private reads | Unofficial Things cloud | Verification assessment |
| --- | --- | --- | --- | --- |
| hald | URL creation/update/navigation; some AS organization | Broad `things` reader | Not observed in inspected paths | Output pagination/tests exist; dispatch runner has repeat-dispatch fallback; no independent live validation. |
| than | AS fallback reads; URL writes | Auto SQLite and token fallback | Not observed | New-UUID/title reconciliation for creates; unverified update success. |
| nicholaspoz | AS reads/writes/navigation/organization | Not observed in inspected paths | Not observed | Real read-back/status-check architecture; recurrence eligibility unproven. |
| razielpanic | AS/URL writes | Broad database-backed diagnostics | Not observed | Status/content feedback and no auto-reopen; unknown recurrence may proceed. |
| suur | URL writes/navigation/batches | Broad database-backed context | Not observed | Bounded batch payloads and timestamp polling; not full field/per-item proof. |

“Not observed” is limited to the reviewed paths, not a whole-repository security
guarantee. No project is classified reliably live-verified solely from tests or
README claims. No unofficial Things Cloud connectivity, broad private reader,
native helper, UI automation framework or competing MCP server is proposed for
the main P0/P1 read improvements. Public API coverage should be expanded directly.
