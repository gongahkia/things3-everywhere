# Tranche 24B — scheduled creation contract, routing and verification

## Outcome

**REGISTERED TRANCHE 24A ACCEPTED.** Tranche 24B readiness is **B — partially
ready**. Source supports validated scheduling previews and pure URL construction;
every scheduling execution remains blocked. There is no validated live Start
reader, and no new live creation test is justified. No Things data mutation or UI
navigation was performed by this tranche. Existing executable creation remains intact.

Current source: **`tranche24b.0`, seventeen tools, 55 version-1 operation
descriptors**. Registered client: accepted **`tranche24a.0`, seventeen tools,
54 descriptors**, writes disabled. Source-ready previews are not registered or
live scheduled-creation acceptance.

## Registered acceptance

The actual registered MCP was used before implementation, not a substitute SDK
process. Information calls returned exactly `tranche24a.0`, disabled writes,
seventeen tools, 54 descriptors and stable instance
`0c5a0b33b3c2d71a8caf0b20248900b8`. All three tools expose optional
`include_activation_date`: singular details, batches and scoped queries.

Historical count-only receipts did not retain exact fixture IDs. Bounded read-only
replacement discovery requested two records each in Today, Upcoming and Anytime.
These six original-existing tasks exclude the separately created control. Four
returned full local-midnight date-times with `+08:00`; two returned null with
explicit missing state. Task/query/batch identities and values agreed. Default
query and detail fields remained identical after removing the opt-in observations;
default batches omitted them too. Explicit notes on one task agreed between
default/projected details and projected batch. Notes and parent choices remained
independent. No UI action or task mutation was dispatched.

The final registered information call retained the same identity, disabled writes
and zero active handoff sessions. It reported source disk drift after edits and
remained `tranche24a.0`. No registration change was made. Arbitrary time-of-day and
DST preservation have synthetic coverage; live positive samples were midnight.
Authoritative UI equivalence, automatic rollover, known repeating-instance and
positive Someday semantics remain incomplete rather than accepted.

## Baseline and preservation

Starting branch was `main`, HEAD
`74f119546abeec58cedaf75d852da7eb61e3a8aa`, with unpublished Tranche 23/24A work.
Before edits, 127 tracked/visible untracked files were copied and hashed under
ignored `.local/tranche24b/baseline/`. Existing ignored receipts were left intact.
The starting full suite passed **580 tests**, no skips, using:

```sh
THINGS_ALLOW_WRITES=false .venv/bin/python -m unittest discover -s tests -q
```

Manifest, repository instructions, launcher, CI commands, relevant scripts,
Tranche 15 audit/roadmap, Tranche 23 and 24A reports, scheduling observations,
creation transports, verifier, schemas, capabilities and relevant tests were
reviewed. No Makefile, formatter, linter or separate type-check command is
configured. Dependencies and lockfiles were preserved.

HEAD changed during the turn to
`df0119ab3c7b2c6e349c87e99d04c7f2021ef07b` (subject `newcapturingthingsg`). This
agent issued no commit or other history-changing command. The newer commit
contains the previous unpublished work and part of this tranche's in-progress
implementation. File accounting therefore uses the saved starting snapshot,
not only the final Git diff. That concurrent history change was preserved.
No pull/reset/clean/commit/push/merge or access to the isolated recurrence worktree
was performed by this agent.

## Original approved creation discrepancy

The local original conversation transcript was inspected for the specific control.
Relevant approval, action preview, dispatch and original read-back evidence were
copied privately into `.local/tranche24b/original-creation-evidence.json`; original
reports and receipts were not rewritten. The user approved one control after
saying no existing known UI-date fixture was available.

There was no structured `things_create_task` preview or production creation
receipt for that operation. Its prose action preview promised a known Today
assignment before verification. Correction: I made an unverified claim. Should
have been labeled. The actual command was a custom direct native
AppleScript call, structurally:

```applescript
make new to do with properties {name:controlTitle, due date:deadlineDate} at beginning of list "Today"
```

`controlTitle` was `Things3 Everywhere Tranche 24A scheduling control`;
`deadlineDate` was constructed for 20 November 2026. The script guarded duplicate
titles and returned the newly created stable ID. It did not call the production
Inbox backend or URL backend, supply a URL `when`, serialize `when=today`, call
`schedule`, or request an activation property. There was **no callback**; the
native command returned ID `FPnYYSLEEuH3qLRhQEgPX1` with exit status zero.

Today was used as an AppleScript insertion container, following a documented
example, rather than as a URL scheduling parameter. The unsupported leap was
treating that attempted insertion as an established scheduling control before
read-back. This is not evidence of a dispatched URL scheduling command failing.
The later operation report correctly recorded the failed control and did not
claim verified scheduling or attempt a correction.

Original read-back independently observed exact ID/title, open status, tags,
deadline, missing activation, direct parent IDs and native memberships. The
deadline was correct; Inbox=1, Today/Upcoming/Anytime/Someday/Logbook=0 and parents
absent. Those observations did not prove the UI's precise Start setting.

This tranche's bounded registered exact-ID read and filtered Inbox/Today queries
again found the same title/ID, open status, no parents, one Inbox match, zero
Today matches, deadline `2026-11-20` and activation null/state missing. A separate
read-only public AppleScript property query agreed, including Upcoming=false and
frontmost=false. It returned deadline local-midnight with `+08:00`. Missing
activation is not definitive proof of no Start. No repair, retry, move, schedule,
completion, cancellation or deletion was performed.

## Interface findings and verification contract

All four requested official pages were reviewed. The
[URL contract](https://culturedcode.com/things/support/articles/2803573/)
separates `when`, organizational `list-id` and `deadline`; its scheduling syntax
includes today, tomorrow, evening, anytime, someday, dates and reminders via
date-time values. This implementation deliberately admits only `today` and exact
date-only values. With neither scheduling nor a container, URL add defaults to
Inbox; a scheduling request without a container carries no Inbox promise.

The [AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents the native insertion example and separates start from deadline.
The [date-view guide](https://culturedcode.com/things/support/articles/4001304/)
explains Today membership from Start, deadline or recurrence. Organization and
date views must therefore be checked independently.

The [Shortcuts reference](https://culturedcode.com/things/support/articles/9596775/)
documents exact ID filtering plus Item Type, ID, Parent ID, Start, Start Date,
Evening and Reminder Date. [Inference] A separately validated supported read
bridge could supply the missing scheduling verifier. No such reader was
installed, executed or validated here. Permissions, bounded dynamic ID lookup,
kind guards and local-date serialization remain unverified.

The detailed five-dimension contract is in
[scheduling observations](scheduling-observations.md#required-verification-dimensions):
creation identity, exact content, organizational destination, requested Start/When
and deadline. Callback acknowledgment supplies only a recovery identity to read.
Neither deadline, view membership nor raw activation can satisfy Start. A missing
observation differs from an unrequested one. Unavailable evidence stays unknown;
mismatches or unresolved conflicting public observations retain uncertainty.
All required dimensions must pass for full verification.

## Offline implementation

The existing `things_create_task` gains optional **`fields.when`**, matching the
URL request's name without aliasing activation to Start. Omitting it preserves
all existing fields, defaults, routes and verification. Explicit null, booleans,
empty values, invalid dates, natural language and time/reminder combinations are
rejected. Deadline can accompany scheduling and remains separate.

The existing pure `prepare_add` builder percent-encodes `when` independently of
title, notes, existing tags, deadline and callback URLs. It preserves an omitted
destination selector; no `list-id` is serialized for that scheduled request.
Project and direct-area IDs remain exact independent selectors. Explicit Inbox
plus scheduling is blocked as contradictory. Scheduled notes use the URL limit
of 10,000 Unicode characters; unscheduled Inbox retains 20,000.

Previews select URL routing for scheduling, including formerly default-Inbox
requests, but describe omitted organization as unfiled rather than promising
Inbox. Existing app/tag/container eligibility reads receive content fields only.
There is no scheduling command in those reads. `SCHEDULING_UNVERIFIED` persists
under both write policies; explicit Inbox adds `INBOX_WHEN_CONFLICT` and direct
area retains `AREA_FIELDS_UNVERIFIED`. Every execute entry point rejects before
dispatch/binding. No fallback or post-creation rescheduling route exists.

`ExpectedScheduledCreation` and synthetic-only `StartObservation` feed a pure
evidence comparator with separate dimensions and structured uncertainty. The
comparator can verify a complete synthetic fixture; production has no Start
reader and cannot use that seam to authorize execution. Today expectations fix
the request's local day and treat unresolved rollover as unknown. Exact content,
tag-set comparison, destination guards and deadline defaults are retained.

Existing callback correlation, TTL/header/request limits, private recovery IDs,
single dispatch and no automatic retry remain. Existing-task mutation and
`RECURRENCE_UNSAFE` were not relaxed. No competing public creation tool was added.

## Verification

The full suite passes **617 tests = 580 baseline + 37 new**, no skips. Focused
tests, subtests and separate SDK checks are not added to that count.

| Check | Result |
| --- | --- |
| Full Python suite | PASS: 617 tests, no skips; command above. |
| Existing synthetic MCP, workspace, lifecycle, batch, sorting, UI, capability, projections and activation checks | PASS, using `scripts/check_*.py --fake` for those nine checkers. |
| Scheduled creation SDK checker | PASS, `scripts/check_scheduled_creation.py --fake`; two previews and blocked executions, no live mode. |
| Creation/callback regressions | PASS within the full suite: existing integrated project/area/Inbox routing, content, uncertainty, callback bounds/loss/duplicates and new scheduling gates. |
| Fresh source capability diagnostics | PASS, `scripts/check_capabilities.py --live`; source schema 24B, seventeen tools, 55 descriptors, disabled writes, stable instance; no task-tool calls. |
| Python compilation | PASS, `.venv/bin/python -m compileall -q src tests scripts`. |
| AppleScript compilation | PASS, all six repository scripts through `/usr/bin/osacompile`; compile only, no mutation/navigation source executed. |
| Shell syntax | PASS, `sh -n scripts/run_mcp.sh` and `zsh -n scripts/run_mcp.sh`. |
| Documentation and diff checks | PASS, `scripts/check_docs.py`, `git diff --check`, snapshot-relative hygiene and protected-file hashes. |
| Live reads | Registered 24A projections plus bounded existing-control recovery inspection; no new live fixture. |

The projection check still reports its positive synthetic Inbox notes comparison
INCOMPLETE because that fixture's Inbox is empty. UI-date equivalence, automatic
activation rollover and known repeating controls remain INCOMPLETE. No live
scheduled creation, positive area placement, Shortcuts execution or Linux run was
performed. No configured formatter/linter/type checker was omitted.

An intermediate full run failed only the existing 35,000-character diagnostic
budget. The new descriptor was shortened; the test limit and all creation
acceptance criteria were retained. Later focused and complete runs passed.

## Files changed relative to the starting snapshot

| Files | Purpose |
| --- | --- |
| `validation.py`, `url_creation.py`, `service.py`, `adapter.py` in `src/things3_everywhere/` | Creation-only syntax, URL serialization, omission-aware preview routing and unchanged native eligibility inputs. |
| `scheduled_creation.py` in the same package (new) | Blocked preview contract and independent synthetic evidence dimensions. |
| `tools.py`, `capabilities.py`, `diagnostics.py` in the same package | One optional preview field, one descriptor, updated acceptance evidence and source schema. |
| `tests/test_scheduled_creation.py` (new) | 37 synthetic regressions, exact Tranche 24A compatibility digest and SDK checks. |
| `tests/test_scheduling.py`, `test_url_creation.py`, `test_lifecycle.py`, `test_projections.py`, `test_protocol.py`, `test_sorting.py` | Normalize only the authorized preview addition; current schema/inventory assertions; replace obsolete rejection of now-supported offline `when=today` with unsupported `tomorrow`. |
| `scripts/check_scheduled_creation.py` (new), `scripts/check_scheduling.py` | Synthetic preview SDK checker and current source-schema expectation. |
| `README.txt`, `docs/capabilities.md`, `docs/destination-creation.md`, `docs/scheduling-observations.md` | Public contract, routing, sources, limits, acceptance and verification gaps. |
| `docs/tranche-15-roadmap.md`, `docs/tranche-15-capability-audit.md`, this report | Current status, evidence, readiness and next recommendation. |

All earlier reports, historical receipts, dependencies, native scripts, write
safety, manual handoffs and launcher remain preserved. File changes are measured
against the saved dirty baseline because of the external mid-turn commit.

## Stop boundary and recommendation

**B — partially ready.** URL requests are understood and offline-tested; no
selected scheduling combination is enabled or live-verified. No exact future
live creation request is proposed while the independent Start reader is missing.
The documented synthetic example is not a request for approval or execution.

Recommend a separately scoped read-only exact-ID Start verification investigation,
including approval for any needed Shortcut setup/execution, before revisiting
scheduled-creation live acceptance. No later tranche has been started. This agent
performed no Things mutation, navigation, token retrieval, private database read,
service installation, persistent write/configuration change or Git history write.
Public reads cannot attribute unrelated concurrent user/device/UI changes.
