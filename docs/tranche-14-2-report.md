# Tranche 14.2 — user-assisted Accessibility investigation

Date: 2026-11-16. **Outcome C for a reliable stable-ID recurrence classifier.**
Accessibility exposed positive recurrence information for the user-prepared
generated copy, but no stable Things task ID could be associated with that signal.
Nonrecurrence was not established. Automatic existing-task mutation remains blocked.

## Baseline and preparation

The checkout was clean on `main` at `214d4f9` before this experiment. The Tranche
14.1 report and relevant recurrence, handoff and identity tests were reviewed.
The Computer Use skill's interaction boundary was followed; inspection used public
AppKit process discovery and ApplicationServices Accessibility reads only.

The user was asked to open Things normally, expose its main window, manually open
an existing known example and leave it expanded. The user supplied an image of an
expanded generated copy and confirmed readiness, then requested another inspection.
The displayed UI explicitly identified a copy of a repeating to-do. No task was
created, edited or reconfigured to manufacture the control. The user-supplied image
was not copied into the repository; no screenshots were captured by the agent.

The investigation did not depend on the registered MCP implementation or use a
stale MCP response to infer anything about recurrence. No MCP schema or persistent
configuration changed.

## Window and target checks

- `AXIsProcessTrusted()` returned true; no permission prompt or grant was requested.
- Running-application discovery matched exactly one process with bundle identifier
  `com.culturedcode.ThingsMac`.
- `AXUIElementGetPid` confirmed the inspected window belonged to that process.
- The successful inspections used the unique window with `AXMain=true` and
  `AXSubrole=AXStandardWindow`; `AXMinimized=false`.
- During the retry, two windows were exposed. The first was an auxiliary
  `AXUnknown` subrole window with no children, not the main window. Selecting the
  first AX window is therefore insufficient, and that failed read was not treated
  as evidence about recurrence. Other initial reads also lacked an expanded editor.
- In the successful main-window reads, exactly one task row contained the expanded
  editor's text areas. This established the UI subtree to inspect without title
  matching or programmatically modifying selection.

Inspection first used a capped structural read with redacted text output, then
restricted description/identity reads to the expanded row and its descendants.
Task title/notes text-area values were excluded from the targeted reads. No private
task titles, notes, IDs or schedules are recorded here. No unrelated application
was inspected. The target subtree contained 67 elements, with no remaining queued
children at the end of each successful bounded read.

## Positive Accessibility observations

Two successful reads of the same user-prepared expanded UI produced matching
recurrence-related descriptions within one `AXRow` → `AXCell` subtree:

| Relative path | Role | Attribute | Observed description |
| --- | --- | --- | --- |
| `target/0/15` | `AXImage` | `AXDescription` | `Repeating Circle Fill FullColo` |
| `target/0/16` | `AXImage` | `AXDescription` | `Task Repeat Template` |
| `target/0/36` | `AXUnknown` | `AXDescription` | `This is a copy of a repeating to-do` followed by a repeat schedule. |

The schedule is intentionally omitted. The explicit copy description corroborates
the user-identified category. The image description **Task Repeat Template** is
present on this generated-copy UI too; its wording cannot safely distinguish a
template from a generated instance. These are multiple elements of one UI view,
not independent recurrence authorities.

The hierarchy associates the descriptions with the expanded row rather than a
neighboring collapsed task. That is a **UI-row association**, not a stable Things
task-ID association, and does not establish a global classification contract.

## Identity limits and controls

Read-only checks of `AXIdentifier`, `AXDocument` and `AXURL` throughout the target
subtree found no nonempty task identifier/document value or Things task URL.
The window had an identifier, but no evidence connected it to a specific task ID.
The only URL in the target subtree was an HTTPS link within the notes editor,
not a Things link. Its value was not logged or persisted. No UI custom action,
Copy Link action, menu, clipboard write, selection change or navigation was used
to obtain identity. No title matching was used.

| Known example | Recurrence observation | Stable Things ID associated? | Reproducible? |
| --- | --- | --- | --- |
| User-prepared generated repeating instance | Explicit copy description and recurrence image descriptions. | No | Two successful bounded subtree reads matched. |
| Known ordinary one-time task | Not supplied or inspected as a recognized control. | Not tested | Not tested |
| Known repeating template | Not supplied or inspected as a recognized control. | Not tested | Not tested |
| Task within a repeating project | No recognized control. | Not tested | Not tested |

The neighboring task was not assumed ordinary. No category was inferred from a
title, date, missing icon or missing property. A template/copy contrast, historical
copy coverage, cross-view consistency and repeating-project-child semantics remain
unverified. Positive nonrecurrence was not established.

## Disposition and verification

There is a useful **positive UI diagnostic** for this displayed generated copy.
However, under this tranche's outcome definitions, the lack of a supported stable-ID
association makes the reliable classifier result **C**, not A or B. This finding
does not assert that no future public API can expose identity; it records that the
inspected attributes did not establish it. No classifier or production framework
was implemented, and no automatic-write eligibility changed.

Only this documentation receipt was added. No runtime source, tests, creation
transports, manual handoff flow, safety guards, MCP tool/schema or persistent
configuration changed. The short-lived Swift probes exited after each read; no
persistent Accessibility monitor was started.

Verification: successful AX reads and process/window/unique-editor checks are
recorded above. `uv run --frozen python scripts/check_docs.py` passed for 27 Markdown
files, and `git diff --check` passed.
The 278-test suite from Tranche 14.1 was not rerun because executable source and
tests were unchanged.

No Things data was modified by the agent. No controls were clicked, tasks selected
or revealed, app activated, update URL dispatched, token retrieved, database or
private API inspected, permission changed, inquiry sent, commit made or push/reset/
clean performed. All actual UI preparation was performed manually by the user.

The minimum justified next step is to review the existing Cultured Code inquiry
and obtain an explicit supported contract for exact-ID recurrence/series identity
and safe update semantics. Do not pursue title/date/icon-absence heuristics. The
inquiry remains unsent, and `RECURRENCE_UNSAFE` remains in force for all automatic
existing-task mutations.
