# Tranche 14.1 — independent recurrence investigation

Investigation date: 2026-11-16. **Outcome C — insufficient information.** No
inspected supported interface positively establishes nonrecurrence for an arbitrary
existing task, including generated instances and repeating-project children.
`RECURRENCE_UNSAFE` remains intact. This is a finding about the available evidence,
not proof that all possible future public integrations are impossible.

## Baseline and runtime

- Branch `main`, HEAD `ce0b901` (`newcapturingthings`), initially clean working
  tree. Repository instructions and Tranche 13/14 reports were read. Historical
  receipts, manual handoffs and creation transports were preserved.
- Baseline suite: 273 tests passed (18.724 seconds).
- Things: `/Applications/Things3.app`, bundle ID `com.culturedcode.ThingsMac`,
  version **3.24.1**, build **32401504**.
- Registration: enabled stdio command is this checkout's
  `.venv/bin/things3-everywhere-mcp`, no arguments or explicit cwd. Its shebang
  selects this checkout's Python; fresh imports resolve server/handoff modules
  to this checkout's `src/things3_everywhere`. The optional `scripts/run_mcp.sh`
  launcher is not the configured command. No configuration was changed.
- Actual registered info still reports `tranche12.6`, writes disabled and zero
  active handoffs. Its source-disk-change flag is true and its preparation tool
  description predates Tranche 14. Reconnection is still required for those
  changes. Independent installed-app probes below do not rely on this stale
  process. No new public tools, input schemas or runtime code were added here.

## Installed scripting dictionary and `repetition rule`

`/usr/bin/sdef /Applications/Things3.app` returned SHA-256
`1b6752334207f68cdcb7e71dfc34a21407095bd239afe5df6b3cdd8e2c70cde0`, matching
the earlier evidence. All class properties, elements and command names were
inspected. No repetition, recurrence, repeating, template, generated, series or
origin attribute was found. The relevant class definitions are:

| Class | Code | Inherits | Declared properties |
| --- | --- | --- | --- |
| `to do` | `tstk` | — | See complete list below. |
| `selected to do` | `tslt` | `to do` | None. |
| `project` | `tspt` | `to do` | None. |
| `list` | `tsls` | — | `id`, `name`; contains `to do` elements. |

`to do` declares `id`, `name`, `creation date`, `modification date`, `due date`,
`activation date`, `completion date`, `cancellation date`, `status`, `tag names`,
`notes`, `project`, `area`, `contact`, and hidden `_private_experimental_ json`.
The hidden JSON and hidden current-list properties were **not queried**. There
is no public rule, template ID, series ID or parent-recurrence property.

Four **compile-only** probes used `get repetition rule of` followed by:

- `first to do`
- `first to do of list "Today"`
- `to do id "synthetic-id"`
- `first project`

Every `/usr/bin/osacompile` invocation failed with error **-2741**, “Expected end
of line but found identifier.” No compiled probe was executed or repetition-rule
property read attempted. Thus the observation is **unsupported terminology**, not an empty
rule, `missing value`, or a negative recurrence result. Using an unknown variable,
guessed raw property code, private JSON or undocumented command would not resolve
this within the authorized public-interface boundary. The same absent inherited
property cannot be tested as a supported accessor on a template or generated copy;
those live categories also lack confirmed controls here.

### Discrepancy with the other integration

[Issue 42](https://github.com/hald/things-mcp/issues/42) contains the claim that
`repetition rule` is readable. The
[changelog](https://github.com/hald/things-mcp/blob/3cc3f4347c34172bfb4814cdbe1ed60d0a90f496/CHANGELOG.md)
repeats the read-only claim. At revision
`3cc3f4347c34172bfb4814cdbe1ed60d0a90f496`, a read-only text search of its
`src/` Python files, README and changelog found the phrase only in the changelog,
not in executing source. No extracted dictionary, property code, app-version
reproduction or generated-copy control substantiated it in the inspected evidence.
The repository's default branch is `master`; the initial `main` tree request failed
and was corrected after reading repository metadata. This is provenance research,
not reliance on another integration's claims as API documentation.

The [official AppleScript guide](https://culturedcode.com/things/support/articles/4562654/)
documents `to dos`, project collections and ordinary property operations, and
directs readers to the installed dictionary. It supplies no recurrence discriminator.

## Repeating collection

Supported `exists`, `count` and list-reference operations were used without any
navigation or UI commands:

| Probe | Observed result |
| --- | --- |
| `exists list "Repeating"` | `false` |
| `count of (lists whose name is "Repeating")` | `0` |
| `exists list id "repeating"` | `false` |
| `count of to dos of list "Repeating"` | Error **-1728** (object unavailable). |
| `Upcoming`, `Today`, `Logbook` controls | Each exists and its to-do count is readable. |

The lowercase ID comes from the documented URL scheme, not a guessed internal
identifier; it does not establish an AppleScript list contract. No raw internal
list IDs were guessed. The installed English list-name controls succeeded.

The [official URL scheme](https://culturedcode.com/things/support/articles/2803573/)
supports `show?id=repeating`, which navigates to a list and returns no task
dataset. It was not invoked. Update restrictions are not a read-only recurrence
probe or a conditional nonrepeating precondition.

The [repeating-item guide](https://culturedcode.com/things/support/articles/2803564/)
describes templates and copies together in the UI list. The
[3.23 announcement](https://culturedcode.com/things/blog/2026/08/repeating-to-dos-refined/)
specifically mentions upcoming copies and the grey repeat icon on generated copies.
Neither establishes a complete machine-readable set covering active, completed,
canceled and project-child cases. Since no readable Repeating collection was
obtained, per-task membership is **unavailable**, not false. No absence establishes
nonrecurrence. Completed/canceled instance inclusion and project-child coverage
remain unverified.

The [Shortcuts documentation](https://culturedcode.com/things/support/articles/9596775/)
was also reviewed: its Item properties/Find filters expose IDs and parents but no
documented recurrence/series discriminator. Its List type includes Repeating but
can only be used in Open List and exposes no accessible properties. No shortcut
was installed or executed. Shortcuts' separately documented direct/inherited tag
properties do not establish AppleScript tag semantics or recurrence.

## Read-only Accessibility observations

The Computer Use skill's interaction boundary was reviewed. Inspection used only
public ApplicationServices reads and AppKit running-application discovery; no
Computer Use UI action or screenshot was taken.

- Apple's [AXIsProcessTrusted](https://developer.apple.com/documentation/applicationservices/1460720-axisprocesstrusted)
  returned `true`; no permission prompt or grant request was made.
- Exactly one running Things process matched the bundle ID.
- [AXUIElementCopyAttributeValue](https://developer.apple.com/documentation/applicationservices/1462085-axuielementcopyattributevalue)
  returned success (`0`) for `AXRole`, `AXWindows` and `AXChildren` on the app root.
  `AXWindows` contained **zero** elements; root `AXChildren` contained one.
- The app was not hidden and was not active. No window was opened or app activated.
  The window-bounded inspection stopped instead of traversing menus or unrelated UI.

Therefore there is no observed task icon, recurrence description, stable task-ID
association, template/copy contrast or cross-view consistency result. **I cannot
verify this** with no accessible task window. An absent window is not an absent
icon and is not evidence of nonrecurrence. Deliberate user interaction to expose
an existing sample would be needed for a further bounded AX investigation.
Permission and window availability are separate checks; neither was bypassed.

## Identity observations and evidence matrix

The user had no independently recognized category examples to supply. No tasks
were classified using names, schedules, historical creation or arbitrary dates.
One content-free candidate each from Today, Upcoming and Logbook was inspected;
only IDs (in memory), class, membership, status and project presence were read.
Titles, notes, tags and dates were not fetched by these probes. Private IDs were
compared exactly but are not persisted here.

The production `handoffTasks`, `requireHandoffKind` and
`requireHandoffMembership` handlers were reused in a read-only probe, without the
production mutation dispatcher. Direct `to do id` and typed collection references
were compared; a separate first-project wrapper served as a kind-rejection control.

| Live sample | Ground truth | Exact ID | Direct / typed class | Explicit project exclusion | Active / Logbook evidence | Parent project | Classification |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Today candidate | Unknown | Compared, not published | `tslt` / `tslt` | Passed | One active match; one guarded combined match | None | Unknown |
| Upcoming candidate | Unknown | Compared, not published | `tslt` / `tslt` | Passed | One active match; one guarded combined match | None | Unknown |
| Logbook candidate | Completed; recurrence unknown | Compared, not published | `tslt` / `tslt` | Passed | Zero active matches; one guarded combined match | None | Unknown |
| Project wrapper | Project collection identifies project | Compared, not published | Direct to-do reference reports `tslt` | Rejected, error **7104** | No eligible task returned | Not applicable | Rejected |

For all three accepted task samples: recurrence accessor is unsupported, Repeating
membership unavailable, AX association unavailable, and series/template relation
unavailable. No conflicting recurrence observations could be assessed. Multiple
reference forms demonstrate identity consistency, **not independent recurrence
evidence**. The IDs could overlap across source lists; distinct-task count was
not established or used as evidence.

| Required control category | Live validation | Positively establishes nonrecurrence? |
| --- | --- | --- |
| Known ordinary one-time task | Incomplete: no recognized current control. | No |
| Known repeating template | Incomplete: no recognized control or public accessor. | No |
| Generated repeating instance | Incomplete: no recognized control or series link. | No |
| Ordinary task in nonrepeating project | Incomplete: parent nonrecurrence unestablished. | No |
| Task inside repeating project | Incomplete: no recognized child/parent controls. | No |
| Completed generated copy | Incomplete: sampled completed task has unknown origin. | No |
| Task with unknown recurrence | Three source-list observations above. | No |

Generated copies may lack a visible rule in an interface even when templates have
one; this investigation does **not** claim to have observed that behavior on a
confirmed live pair. There is no public field here to test the proposed distinction.
Likewise, a missing parent on the sampled tasks says nothing about their own
recurrence. No repeating-project child was identified or ruled out by a parent
classification contract.

## Diagnostic decision and synthetic regressions

No useful supported recurrence signal was demonstrated, so no live task classifier
or new diagnostic endpoint was added. A function that merely always returns
unknown would add no detection capability. The evidence design remains: validate
the exact ID, require typed membership and explicit project exclusion, collect only
documented recurrence facts if a contract becomes available, and otherwise return
unknown. No negative property/list/icon observation is a nonrepeating proof.
No diagnostic feeds any eligibility or write path.

`tests/test_recurrence_boundary.py` adds five synthetic regressions:

- Fixture ground truth spans ordinary tasks, templates, generated copies, ordinary
  and repeating-project children, and unknown tasks with open/completed/canceled
  statuses. Identical supported six-field records remain unknown and both service
  operations stop after the single read with `RECURRENCE_UNSAFE`.
- Empty, missing-like or claimed rule/series/membership data cannot silently extend
  that record format; malformed extra fields are rejected.
- Absent membership, empty rules, absent icons, stale/ambiguous UI associations,
  contradictory claims and claimed nonrecurrence are not public eligibility inputs; validation rejects them
  before adapter calls.
- Permission failures, timeouts and interrupted reads cause no mutation or retry.
- Even a hypothetical internal verified-nonrepeating result leaves the production
  adapter's unconditional block in force.

These fixtures do not claim the app actually returns a rule, series link, stable
AX indicator or a verified nonrepeating signal. Positive classification tests are
not implementable against a nonexistent supported contract. Existing synthetic
guard tests cover both `tstk` and `tslt`, wrapped projects, ID mismatches, ambiguous
membership, read-only defaults, session concurrency/expiry, and Logbook completion.

## Verification and disposition

- `THINGS_ALLOW_WRITES=false uv run --frozen python -m unittest discover -s tests -q`:
  PASS, **278 tests**, no failures or skips (273 existing plus five new tests).
- Targeted `test_recurrence_boundary.py`: PASS, five tests, including the final
  contradictory-evidence case.
- `THINGS_ALLOW_WRITES=false uv run --frozen python scripts/check_mcp.py --fake`:
  PASS, thirteen tools, stable synthetic identity, `tranche12.6`, writes disabled.
- `THINGS_ALLOW_WRITES=false uv run --frozen python scripts/check_workspace.py --fake`:
  PASS.
- `uv run --frozen python -m compileall -q src tests scripts`: PASS.
- `uv run --frozen python scripts/check_docs.py`: PASS, 26 Markdown files.
- `sh -n scripts/run_mcp.sh` and `git diff --check`: PASS.

Read-only results above include the installed dictionary extraction, compile-only
terminology checks, list-reference controls, content-free exact-ID/class/parent
probes, guarded project-wrapper rejection, registered runtime info, launcher/import
inspection, public source research and no-prompt AX reads. Positive live recurrence
controls and cross-view AX checks are **incomplete**; no classifier acceptance is
claimed. No live write acceptance was performed or authorized.

Changed files: this report and `tests/test_recurrence_boundary.py` only. No runtime,
manual handoff, creation transport, schema, configuration or inquiry draft changed.
No Things data was created, edited, completed, moved or deleted. No token was
retrieved, inquiry sent, screenshot taken, permission granted, write opt-in enabled,
mutation probe issued, repository reset/cleaned, commit made or push performed.

The missing capability is an authoritative read-only exact-ID series/origin
classification, including parent-project recurrence and generated/historical copies,
plus semantics adequate to establish a safe nonrepeating state. There is no
evidence-backed eligible subset yet. Even such a classification would leave
read-to-write races and field side effects for a later assessment.

The smallest independent follow-up is a separately user-assisted, read-only AX
session with recognized existing template/copy/project-child controls and an open
window. Its first question should be stable-ID association, not inferred titles;
it may provide positive diagnostics but cannot turn missing icons into proof.
It is optional, not a demonstrated route to safe automatic editing. For a supported
API path, the existing vendor inquiry is now justified by concrete negative API
evidence. It remains unsent. Keep all automatic existing-task writes blocked.
