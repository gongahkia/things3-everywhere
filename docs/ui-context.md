# Explicit navigation and selected-task context (Tranche 23)

Source schema `tranche23.0`, package 0.1.0, exposes seventeen MCP tools.
The fifteen Tranche 22 tools are unchanged. Registered Tranche 22 acceptance
passed; registered Tranche 23 acceptance needs a fresh client. No registration
or persistent write setting is changed by this tranche.

## Three distinct operations

| Operation | Approval and effects |
| --- | --- |
| Read a task, collection or selected ordinary tasks | Read-only. Selection is UI-dependent, but inspection does not activate Things, select anything or open windows. |
| Preview navigation | Read-only typed resolution. No `show` or `activate`, notes access or handoff session. |
| Explicit navigation | Changes visible Things UI, potentially selection and foreground focus. Requires an explicit user navigation request or separate approval. Does not modify Things task data. Write opt-in and recurrence eligibility are unrelated. |

A task read is not an implicit request to open it. `THINGS_ALLOW_WRITES=true`
does not grant navigation intent. The MCP caller must obtain that intent before
requesting `execution="show"`; the server cannot authenticate a human conversation.
There is no new approval boolean or permanent navigation/write opt-in.

## `things_show_item`

```json
{"kind":"task","id":"EXACT_STABLE_ID","execution":"preview"}
```

`kind` accepts `task`, `project`, `area`. `execution` defaults to `preview`;
`show` is available only for later explicitly authorized navigation.
All unknown arguments and malformed IDs fail before Things access. IDs use the
existing 1–128 ASCII letter/digit/dot/underscore/hyphen contract.

Preview resolves the typed target and confirms exact, case-sensitive identity.
It returns `outcome="preview"`, `target`, a proposed UI action,
`execution_blockers=["EXPLICIT_USER_INTENT_REQUIRED"]`, `mutated=false`,
`ui_action_attempted=false`, and `retry_safe=false`. Missing, wrong-kind,
ambiguous, inaccessible or mismatched targets return a sanitized structured error;
these are blockers, not a successful preview. Preview is neither a lock nor approval.

`execution="show"` resolves the target again in that operation and sends the
public AppleScript `show` command exactly once. A successful receipt returns
`outcome="shown"`, `mutated=false`, `ui_action_attempted=true`, and
`retry_safe=false`. The receipt acknowledges the command, not independently
verified focus or selection. No `activate` or `edit` is added. Process timeout,
lost/malformed receipt or error after dispatch reports an unknown outcome; no
retry, title search or URL fallback is attempted. A known pre-dispatch rejection
reports `not_attempted`. Neither outcome grants permission for another attempt.

Task targets must have one ordinary typed active/Logbook match, accepting native
`tstk` or `tslt` and excluding project/area identities. Duplicate underlying
matches are rejected, including identical active/Logbook observations. Projects
and areas resolve from their respective application collections and require
`tspt`/`tsaa` plus exact IDs. Logged-only projects/areas, built-in lists and tags
are not supported navigation kinds in this tranche. Recurring tasks may be read
or shown; this never authorizes changing them.

MCP annotations are `readOnlyHint=false`, `destructiveHint=false`,
`idempotentHint=false`. Navigation is a UI side effect, independently of data
writes. Operation descriptors `navigate.task`, `navigate.project`, and
`navigate.area` require `explicit_user_action`, with no write or recurrence gate.

Manual editing remains separate: no fake handoff preparation, token consumption,
expiry change, baseline bypass or editing. The existing one-use reveal is unchanged.
The new paths share fixed typed guards, not handoff session state.

## `things_get_selected_tasks`

```json
{"include_notes":false}
```

Read zero to 25 selected ordinary tasks. Notes default to false. No IDs, limits,
cursors, selected collection arguments or raw AppleScript are accepted.
The public `selected to dos` collection is sampled once on invocation; count
checks before and after capture reject more than 25 without truncation. There
is no watcher, background service, polling, selection manipulation or activation.
If Things is not running, the operation fails without launching it.

Each selected object must be `to do` (`tstk`) or `selected to do` (`tslt`). Its
stable ID must independently resolve to exactly one active/Logbook ordinary task.
A project can appear through a to-do wrapper because projects inherit from to-do;
explicit project/area rejection remains mandatory. No title-based ID inference.
Missing IDs, duplicate selected IDs, duplicate underlying matches, contradictory
rows, unsupported kinds and unavailable properties reject the entire read.
Task properties are read from the canonical typed task, not guessed from a title
or arbitrary UI object. The selected reference ID is checked again after that read.

The response contains `tasks`, `count`, `notes_state`, `selection_state`,
`ui_dependent=true`, `consistency="bounded_non_atomic"`, and explicit limitations.
Tasks use the existing structured task shape with exact ID, title, status, tags,
deadline and `recurrence="unknown"`; no parent/collection expansion. Empty success
means `selection_state="no_selected_to_dos"`. It does **not** establish whether a
project or area is selected. The public interface has no independent selection-
accessibility flag. Reported read/permission/stale-object failures return errors,
never fabricated empty results; a successfully empty collection cannot explain
why it is empty. Native `-1728` maps to `SELECTION_UNAVAILABLE`.

These are sequential UI-dependent observations, not an atomic snapshot. Selection
may change during the operation or immediately afterward; rechecking a reference
cannot establish continuous or global selection stability. The returned order is
the observed collection order, without a new native visual-order guarantee.

`include_notes=false` neither reads nor returns notes; it never substitutes empty
strings. Explicit notes preserve actual Unicode and multiline text. Bounds are
25 tasks, 20,000 characters per note, 512 KiB aggregate UTF-8 notes, 200,000
encoded bytes per entry, 2,000,000 response bytes, and 4,000,000 serialized MCP
result bytes including duplicate text/structured content. Transport retains
15-second Apple Event and 20-second subprocess timeouts. Overflow returns
`SELECTION_LIMIT`, with no partial selection. Errors are sanitized. Task IDs and
notes are not persisted in diagnostic logs or selection state. CLI `--summary`
returns counts/state only.

Selection uses `readOnlyHint=true`, `destructiveHint=false`; its
`read.selected_tasks` capability describes identity, budgets, notes and UI dependence.
Support for arbitrary selected projects/areas is not exposed.

## Public API evidence and limits

The installed Things dictionary exposes a read-only `selected to do` application
collection (`tslt`, inheriting `to do`) and inherited read-only stable IDs. It also
exposes `show` (`THGSshow`), `to do` (`tstk`), project (`tspt`, inheriting `to do`),
and area (`tsaa`). Runtime preflight checks the selection/show dictionary terms.

The [official AppleScript documentation](https://culturedcode.com/things/support/articles/4562654/)
documents plural selection and navigation: showing a task selects it in the
appropriate list; showing a project/area selects its sidebar entry and displays
contents. Actual foreground behavior remains unverified because no live show
was authorized. Treat focus as potentially changed. The
[official URL show command](https://culturedcode.com/things/support/articles/2803573/#show)
also supports stable IDs, including additional target kinds. It was considered
but is not dispatched: AppleScript covers the required typed targets, and an
automatic fallback would introduce a second navigation attempt.

Compile and synthetic checks establish the navigation implementation; no real
show test was executed. See the [Tranche 23 report](tranche-23-report.md) for
selection acceptance evidence and remaining live controls. Registered Tranche 23
acceptance is separate from fresh source SDK checks.

A proposed later show control is the user-prepared selected ordinary task, whose
exact ID and notes passed independent live checks and whose navigation preview
passed without UI action. It still requires separate navigation approval. The
existing Dev Roadmap project is another candidate after a fresh
typed preview and separate explicit user approval. It was discovered read-only;
that discovery is not navigation approval. Use its freshly resolved stable ID
with `{"kind":"project","id":"RESOLVED_ID","execution":"show"}` exactly once.
Stop before execution in this tranche. No approved live-show target has been
provided. No task creation, editing, scheduling, completion, movement or deletion
is included; `RECURRENCE_UNSAFE` and all creation/manual safeguards remain.
