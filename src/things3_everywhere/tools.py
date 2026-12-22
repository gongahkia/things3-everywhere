"""Narrow MCP definitions and dispatch; no task-editing logic lives here."""

from jsonschema import Draft202012Validator

from .errors import BridgeError, unexpected_error
from . import validation as v
from .workspace import SORT_MODES


def object_schema(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


LIST = {"limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
        "include_notes": {"type": "boolean", "default": False}}
ID = {"type": "string", "pattern": "^[A-Za-z0-9._-]{1,128}$",
      "description": "Stable Things ID from a read tool; never a title."}
EXECUTION = {"type": "string", "enum": ["preview", "execute"], "default": "preview",
             "description": "Preview never mutates. Execute requires server authorization for the operation."}
FIELDS = object_schema({
    "title": {"type": "string", "minLength": 1, "maxLength": 500},
    "notes": {"type": "string", "maxLength": 20000, "description": "Replace notes; empty string clears. No append mode."},
    "tags": {"type": "array", "maxItems": 25, "uniqueItems": True,
             "items": {"type": "string", "minLength": 1, "maxLength": 80},
             "description": "Replace with existing tag names; [] clears. No merge mode."},
    "deadline": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
                 "description": "Local calendar deadline, not start date. Clearing is unsupported."},
})
FIELDS["minProperties"] = 1
TASK_WHEN = '^((today|evening|[0-9]{4}-[0-9]{2}-[0-9]{2})(@([01][0-9]|2[0-3]):[0-5][0-9])?|anytime|someday)$'
CREATE_FIELDS = {**FIELDS, "required": ["title"], "properties": {**FIELDS['properties'],
    'when': {'type': 'string', 'pattern': '^(today|evening|anytime|someday|[0-9]{4}-[0-9]{2}-[0-9]{2})$',
             'description': 'Start the new task in Today, This Evening, Anytime or Someday (created through a Things link and '
                            'verified). A YYYY-MM-DD date stays preview-only.'}}}
CHECKLIST = {'type': 'array', 'minItems': 1, 'maxItems': 100, 'items': {'type': 'string', 'minLength': 1, 'maxLength': 500},
             'description': 'Titles of open checklist items, in order. Set only when creating; existing checklists are read-only.'}
TASK_CREATE_FIELDS = {**CREATE_FIELDS, 'properties': {**CREATE_FIELDS['properties'],
    'when': {**CREATE_FIELDS['properties']['when'], 'pattern': TASK_WHEN,
             'description': 'Start the new task in Today, This Evening, Anytime or Someday, or on a YYYY-MM-DD date '
                            '(today or later). Not the deadline. Add @HH:MM to today, evening or a date for a reminder.'},
    'checklist': CHECKLIST}}
UPDATE_FIELDS = {**FIELDS, "properties": {**FIELDS["properties"],
    "deadline": {"anyOf": [FIELDS["properties"]["deadline"] | {"description": "Set the local calendar deadline."},
                           {"type": "null", "description": "Clear the deadline."}]},
    "status": {"enum": ["open", "completed", "canceled"], "description": "Reopen, complete or cancel."},
    "when": {"type": "string", "pattern": "^(today|anytime|someday|[0-9]{4}-[0-9]{2}-[0-9]{2})$",
             "description": "Schedule an open task for a local date, or move it to Today, Anytime or Someday. "
                            "This Evening can only be set when creating a task."},
    "project_id": ID | {"description": "Move an open task into this exact open ordinary project, in an area or not. Its start, dates and checklist stay."},
    "destination": object_schema({"kind": {"const": "builtin"}, "id": {"const": "Inbox"}}, ["kind", "id"]) |
                   {"description": "Move an open unscheduled task from an ordinary project to Inbox."},
    "area_id": {"anyOf": [ID | {"description": "Move an open task that is not in a project into this exact area (an Inbox task moves to Anytime)."},
                          {"type": "null", "description": "Take an open task out of its area; it stays in Anytime."}]}}}


def definition(name, description, schema, *, writing=False, navigation=False):
    read_only = not (writing or navigation)
    return {"name": name, "description": description, "inputSchema": schema,
            "annotations": {"readOnlyHint": read_only, "destructiveHint": writing,
                            "idempotentHint": read_only, "openWorldHint": False}}


TOOL_DEFINITIONS = [
    definition("things_today", "Read the actual Things Today list. Up to 100 tasks; has_more flags truncation. Notes are fetched and returned only with include_notes=true.", object_schema(LIST)),
    definition("things_inbox", "Read Things Inbox. Up to 100 tasks; has_more flags truncation. Notes are fetched and returned only with include_notes=true.", object_schema(LIST)),
    definition("things_search", "Search open task titles using Things AppleScript contains semantics. Does not search notes or Logbook; at most 100 results. Notes are fetched and returned only with include_notes=true.",
               object_schema({**LIST, "query": {"type": "string", "minLength": 1, "maxLength": 500}}, ["query"])),
    definition("things_get_task", "Retrieve one ordinary task by stable ID. Notes are fetched and included by default; include_notes=false omits them at the source. Projects and areas require things_get_collection. Optional include_parent returns direct parent IDs without parent notes.", object_schema({"id": ID, "include_parent": {"type": "boolean", "default": False}, "include_notes": {"type": "boolean", "default": True}}, ["id"])),
    definition("things_create_task", "Preview one task. Without fields.when, omitted destination defaults to Inbox; no discovery is needed. Simplest Inbox preview: {\"fields\":{\"title\":\"Example task\"},\"execution\":\"preview\"}. Explicit Inbox destination is {\"kind\":\"builtin\",\"id\":\"Inbox\"}; native collection ID TMInboxListSource is invalid here. Project and area destinations require their exact stable IDs. Execute supports title, notes, existing tags and date-only deadline in Inbox or an exact project ID. Direct area execution supports title only; optional area fields remain preview-only. Notes max 10000 Unicode characters for URL destinations, 20000 for Inbox. Recurrence remains unknown. Title required; start_date unsupported. Execute requires process-local write opt-in and read-back verification. Never retry an uncertain write automatically.",
               object_schema({"fields": TASK_CREATE_FIELDS, "execution": EXECUTION, "destination": object_schema({"kind": {"enum": ["builtin", "project", "area"]}, "id": ID}, ["kind", "id"])}, ["fields"]), writing=True),
    definition("things_update_task", "Preview or change one field on an exact ordinary task. Tags replace the current set. Use existing exact names or [] to clear. Use deadline=null to clear, when to schedule a task without a reminder, and status=canceled or status=open to cancel or reopen. Use project_id to move from Inbox or an open unfiled project. To move an unscheduled unfiled project task to Inbox, set destination kind=builtin and id=Inbox. Heading-bound tasks with verified ancestry are eligible for edits. Movement requires an unheaded task. Execution requires local write opt-in and a reviewed Things build. Never retry an uncertain write.",
               object_schema({"id": ID, "fields": UPDATE_FIELDS, "execution": EXECUTION}, ["id", "fields"]), writing=True),
    definition("things_complete_task", "Preview or complete one exact ordinary task. Execution requires local write opt-in, a reviewed Things build and ordinary task and project evidence. Never retry an uncertain write.",
               object_schema({"id": ID, "execution": EXECUTION}, ["id"]), writing=True),
]
SESSION = {"session_id": {"type": "string", "pattern": "^[A-Za-z0-9._-]{1,128}$"}}
TOOL_DEFINITIONS.extend([
    definition("things_prepare_manual_change", "Prepare one human edit with exact ID, current/proposed value and manual instructions. Reads only; never reveals or edits. Snapshot lasts 15 minutes in this server process. Recurrence remains unknown. Move requires a typed open-project destination and omitted value; task, parent and membership are revalidated non-atomically. Changed observed tags block complete verification. No movement dispatch.",
               {**object_schema({"id": ID, "operation": {"enum": ["rename", "replace_notes", "change_deadline", "complete", "clear_deadline", "cancel", "move"]},
                                 "destination": object_schema({'kind': {'const': 'project'}, 'id': ID}, ['kind', 'id']),
                                 "value": {"type": "string"}}, ["id", "operation"]),
                "allOf": [{"if": {"properties": {"operation": {"const": "clear_deadline"}}},
                           "then": {"not": {"required": ["value"]}}},
                          {"if": {"properties": {"operation": {"const": "cancel"}}},
                           "then": {"not": {"required": ["value"]}}},
                          {"if": {"properties": {"operation": {"const": "move"}}},
                           "then": {"required": ["destination"], "not": {"required": ["value"]}},
                           "else": {"not": {"required": ["destination"]}}}]}),
    definition("things_reveal_manual_change", "Explicit user-invoked UI reveal for a prepared handoff. Require user approval before calling. No task mutation. One reveal attempt; never retry automatically.",
               object_schema(SESSION, ["session_id"]), navigation=True),
    definition("things_verify_manual_change", "After the user edits manually, compare the same ID with the private snapshot. Consumes the session even on failure. Never edits or infers success from reveal.",
               object_schema(SESSION, ["session_id"])),
])
for tool in TOOL_DEFINITIONS[-3:]:
    tool["annotations"]["idempotentHint"] = False

TOOL_DEFINITIONS.append(definition(
    "things_server_info", "Read private-data-free runtime and lifecycle diagnostics; no task reads or UI actions. Use compact=true for routine checks.",
    object_schema({"compact": {"type": "boolean", "default": False, "description": "Omit the capability catalog."}})))

PAGE = {'page_size': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 25},
        'cursor': {'type': 'string', 'maxLength': 128}}
SCOPE = object_schema({'kind': {'enum': ['builtin', 'project', 'area']},
                       'id': {'type': 'string', 'minLength': 1, 'maxLength': 128}}, ['kind', 'id'])
FILTERS = object_schema({
    'title_contains': {'type': 'string', 'minLength': 1, 'maxLength': 500},
    'notes_contains': {'type': 'string', 'minLength': 1, 'maxLength': 500,
                       'description': 'Case-sensitive Unicode substring; searches all summary-filtered candidate notes before pagination. Max 100 candidates and 512 KiB UTF-8; notes returned only with include_notes=true.'},
    'status': {'enum': ['open', 'completed', 'canceled']},
    'tags_all': {'type': 'array', 'maxItems': 25, 'uniqueItems': True,
                 'items': {'type': 'string', 'minLength': 1, 'maxLength': 80}},
    'deadline_from': {'type': 'string'}, 'deadline_through': {'type': 'string'},
    'completed_from': {'type': 'string', 'description': 'Inclusive local date; requires completed_before, status=completed and explicit Logbook scope.'},
    'completed_before': {'type': 'string', 'description': 'Exclusive local date, YYYY-MM-DD.'},
    'canceled_from': {'type': 'string', 'description': 'Inclusive local date; requires canceled_before, status=canceled and explicit Logbook scope.'},
    'canceled_before': {'type': 'string', 'description': 'Exclusive local date, YYYY-MM-DD.'},
    'project_id': {**ID, 'description': 'Exact observed parent project ID within explicit Logbook; no original-assignment reconstruction.'},
    'direct_area_id': {**ID, 'description': 'Exact observed direct area ID within explicit Logbook; excludes project children. Cannot combine with project_id.'},
})
TOOL_DEFINITIONS.extend([
    definition('things_list_collections',
               'Discover one bounded kind: builtin, project, area or tag. To list projects and open-task counts in one call, use kind=project and include_open_counts=true. Counts cover active ordinary tasks with open status, excluding wrappers and logged-only children. No task notes, titles or tags are read for counts. Maximum 500 projects and 500 aggregate child candidates across all discovered projects; overflow fails without partial counts. Sequential non-atomic observations. Projects use the application projects collection, excluding logged-only projects. Stable-ID order; repeat original arguments with next_cursor. English built-in names only; no Trash. Builtin id is native collection identity; scope is canonical query identity. Inbox creation accepts creation_destination or omitted destination, never the native collection id. Cursors expire in five minutes and reject detected changes.',
               object_schema({**PAGE, 'kind': {'enum': ['builtin', 'project', 'area', 'tag']},
                              'include_open_counts': {'type': 'boolean', 'default': False,
                                  'description': 'Project discovery only: complete bounded open ordinary-task counts without task contents. Repeat on continuation.'}}, ['kind'])),
    definition('things_query_tasks',
               'Query one explicit scope: builtin Inbox/Today/Anytime/Upcoming/Someday/Logbook, project ID or area ID. Project/area tasks require active typed membership; area includes direct tasks only. Logbook must be explicit. Filters AND: case-sensitive Unicode title/notes substrings, status, all exact observed tag names, inclusive deadlines. notes_contains searches before pagination: max 100 summary-filtered notes, 20000 characters each, 512 KiB UTF-8 total; errors never imply zero matches. Notes omitted unless include_notes=true, which returns matched-page notes only. Without notes_contains, notes are fetched only for an explicitly requested page. Historical windows require explicit Logbook and matching status, paired completed_from/completed_before or canceled_from/canceled_before local dates [from,before). Native date selection precedes the 500-candidate cap; other filters follow it. Results cover Logbook only, excluding unlogged completed items. Optional exact project_id or direct_area_id matches observed relationships, not original assignment. Lifecycle dates participate in cursor checks. Repeat identical arguments with next_cursor; detected summary or searched-note changes invalidate the walk. Non-atomic reads.',
               object_schema({**PAGE, 'scope': SCOPE, 'filters': FILTERS,
                              'sort': {'type': 'string', 'enum': list(SORT_MODES), 'default': 'stable_id_asc',
                                  'description': 'Sort all matches before pagination. Titles use case-sensitive Unicode code point order without normalization. Dates use local calendar dates; missing dates last in either direction. Ties use stable ID ascending. completed/canceled sorts require explicit Logbook and matching status; sorting alone does not expose lifecycle dates. Repeat the same sort on continuation. Bounded non-atomic results; no native visual ordering.'},
                              'include_notes': {'type': 'boolean', 'default': False},
                              'include_lifecycle_dates': {'type': 'boolean', 'default': False,
                                  'description': 'Logbook only. Return applicable observed completion/cancellation local dates; date filters automatically include their date. Missing and not-applicable states are explicit.'}}, ['scope'])),
])
for tool in TOOL_DEFINITIONS[-2:]:
    tool['annotations']['idempotentHint'] = False

TOOL_DEFINITIONS.append(definition(
    'things_get_collection',
    'Read one project or area by exact typed stable ID from application projects/areas (logged-only collections excluded). No child tasks or UI reveal. Project notes require include_notes=true; areas do not support notes. Observed tags have no established direct/inherited distinction. Sequential non-atomic read; unavailable properties produce a sanitized error, not empty values.',
    object_schema({'kind': {'enum': ['project', 'area']}, 'id': ID,
                   'include_notes': {'type': 'boolean', 'default': False}}, ['kind', 'id'])))

TOOL_DEFINITIONS.append(definition(
    'things_get_tasks',
    'Read 1–25 distinct ordinary tasks by exact stable ID in caller order, in one bounded read-only operation. Notes are not accessed or returned unless include_notes=true (20000 characters per task, 512 KiB aggregate UTF-8). Optional include_parent returns direct IDs without parent notes. Missing IDs and unsupported kinds have per-item outcomes; transport, identity, property and budget failures reject the entire batch. No title fallback. Active/Logbook lookup; bounded_non_atomic consistency. Projects and areas require things_get_collection.',
    object_schema({'ids': {'type': 'array', 'minItems': 1, 'maxItems': 25,
                           'uniqueItems': True, 'items': ID},
                   'include_notes': {'type': 'boolean', 'default': False},
                   'include_parent': {'type': 'boolean', 'default': False}}, ['ids'])))

TOOL_DEFINITIONS.append(definition(
    'things_show_item',
    'Preview exact typed navigation to an existing task, project or area. Preview resolves identity without UI action or notes. execution=show requires an explicit user navigation request or separate approval: changes Things UI selection and may change foreground focus. No data modification or edit mode; no recurrence prerequisite or write opt-in. One show attempt; never retry automatically after failure or uncertainty. No title fallback. Preview is not authorization or a lock.',
    object_schema({'kind': {'enum': ['task', 'project', 'area']}, 'id': ID,
                   'execution': {'enum': ['preview', 'show'], 'default': 'preview'}}, ['kind', 'id']), navigation=True))

TOOL_DEFINITIONS.append(definition(
    'things_get_selected_tasks',
    'Read zero to 25 currently selected ordinary tasks through public selected to dos; selection is UI-dependent and sampled once, with non-atomic task reads. Exact stable-ID active/Logbook membership, tstk/tslt only, project wrappers and duplicate identities rejected. Oversize or inaccessible selection fails without truncation; empty means no selected to-dos, not no selected project or area. No activation, navigation or windows. Notes are neither accessed nor returned unless include_notes=true: 20000 characters each, 512 KiB aggregate UTF-8; bounded responses. No watcher, polling or title fallback.',
    object_schema({'include_notes': {'type': 'boolean', 'default': False}})))
TOOL_DEFINITIONS[-1]['annotations']['idempotentHint'] = False

ACTIVATION = {'type': 'boolean', 'default': False,
              'description': 'Observe the public AppleScript activation date as a local ISO date-time with offset; missing is explicit, failed/unsupported reads are errors. Not an authoritative UI Start/When date or reminder. No activation filtering.'}
for tool in TOOL_DEFINITIONS:
    if tool['name'] in {'things_get_task', 'things_get_tasks', 'things_query_tasks'}:
        tool['inputSchema']['properties']['include_activation_date'] = ACTIVATION
        tool['description'] += ' Optional include_activation_date observes AppleScript activation_date only; it does not establish UI Start/When or reminders. Default omits the property at source; missing values are explicit and unavailable reads fail.'
    if tool['name'] == 'things_get_tasks':
        tool['inputSchema']['properties']['include_membership'] = {
            'type': 'boolean', 'default': False,
            'description': 'Observe exact IDs in application, Logbook and top-level Trash to-do collections.'}
        tool['description'] += (' Optional include_membership reports exact-ID observations per scope, including for a missed ID. '
                                'Trash does not expand trashed containers. A non-observation does not establish deletion or type.')
    if tool['name'] == 'things_query_tasks':
        tool['description'] = tool['description'].replace(
            'Native date selection precedes the 500-candidate cap; other filters follow it.',
            'Native Logbook date-window and exact project_id selection precede the 500-candidate cap; other filters follow it.')

METHODS = {"things_get_tasks": "get_tasks", "things_server_info": "server_info", "things_today": "today", "things_inbox": "inbox", "things_search": "search",
           "things_get_task": "get_task", "things_get_collection": "get_collection", "things_create_task": "create_task",
           "things_update_task": "update_task", "things_complete_task": "complete_task"}
METHODS.update({"things_show_item": "show_item", "things_get_selected_tasks": "get_selected_tasks"})
METHODS.update({"things_list_collections": "list_collections", "things_query_tasks": "query_tasks"})
METHODS.update({"things_prepare_manual_change": "prepare_manual_change",
                "things_reveal_manual_change": "reveal_manual_change",
                "things_verify_manual_change": "verify_manual_change"})
SCHEDULE_PREVIEW_SUFFIX = ' Optional fields.when (today, evening, anytime, someday or a date from today on) and fields.checklist (item titles in order) execute in every destination, direct areas included, with any other field; both are verified afterwards. With when, a task without a project or area leaves the Inbox. Notes max 10000 with either.'
for tool in TOOL_DEFINITIONS:
    if tool['name'] == 'things_create_task':
        tool['description'] += SCHEDULE_PREVIEW_SUFFIX
BATCH_ITEM = object_schema({'fields': CREATE_FIELDS,
    'destination': object_schema({'kind': {'enum': ['builtin', 'project', 'area']}, 'id': ID}, ['kind', 'id'])}, ['fields'])
TOOL_DEFINITIONS.append(definition(
    'things_create_tasks',
    'Preview 1–5 distinct-title tasks in caller order, default preview. All-item preflight reuses singular creation validation, exact destination eligibility and existing tags. Execute supports Inbox (AppleScript, notes max 20000) and project IDs (Things URL, notes max 10000), title/notes/tags/date-only deadline only. Any when or area blocks the entire batch execution. Separate explicit approval of the exact batch and process-local write opt-in required. Sequential non-atomic execution reuses single-task stable-ID content and placement verification. Stop at the first nonverified outcome, preserve receipts/private recovery IDs and mark remaining tasks not_attempted. Never retry, roll back, repair or restart automatically. Preview binds no receiver and dispatches no creation. Preflight is not a reservation or approval. No global exactly-once or cross-process atomicity.',
    object_schema({'tasks': {'type': 'array', 'minItems': 1, 'maxItems': 5, 'items': BATCH_ITEM},
                   'execution': EXECUTION}, ['tasks']), writing=True))
METHODS['things_create_tasks'] = 'create_tasks'
PROJECT_FIELDS = object_schema({**FIELDS['properties'],
    'notes': {'type': 'string', 'maxLength': 10000}}, ['title'])
TOOL_DEFINITIONS.append(definition(
    'things_create_project',
    'Preview one new project container, not a task in a project. Title required; notes max 10000 Unicode characters, existing tags and date-only deadline supported in every unfiled subset. Exact area_id supports title-only execution; supplied optional area fields remain preview-only under PROJECT_AREA_UNVERIFIED. Scheduling, children and raw URL parameters are rejected. Exact existing project names in application projects/Logbook and ambiguous history name matches block execution; preflight is not a reservation. Separate exact-request approval, process-local write opt-in and explicit execute required. One add-project URL with bounded correlated callback; genuine typed project, content, exact direct area or unfiled absence and zero children verified by exact returned ID. Area placement also requires unique tsaa identity and one matching project in a bounded reverse membership scan. Never retry, fall back, compensate or reconstruct identity by title. Preview binds no callback and dispatches no creation. Historical Mac checks verified unfiled projects and title-only Area placement.',
    object_schema({'fields': PROJECT_FIELDS, 'area_id': ID, 'execution': EXECUTION}, ['fields']), writing=True))
METHODS['things_create_project'] = 'create_project'
TOOL_DEFINITIONS.append(definition(
    'things_create_area',
    'Preview one empty native area, distinct from a project or task. Required title maps to AppleScript name; no other fields, tags, children, projects, scheduling or raw parameters. Exact existing area names block execution. Zero areas is valid. Separate exact-request approval, process-local write opt-in and execution=execute are required. One make new area dispatch; capture its returned ID and verify unique typed tsaa application-area membership, exact name, empty observed tags, zero direct tasks and zero assigned projects. No callback, automatic retry, fallback, repair, deletion or title-based identity recovery. Preview never mutates or navigates. Historical Mac checks verified empty Area creation.',
    object_schema({'fields': object_schema({'title': {'type': 'string', 'minLength': 1, 'maxLength': 500}}, ['title']),
                   'execution': EXECUTION}, ['fields']), writing=True))
METHODS['things_create_area'] = 'create_area'
TOOL_DEFINITIONS.append(definition(
    'things_create_tag',
    'Preview one new top-level native tag. Required title maps exactly to AppleScript name: 1–80 Unicode characters, nonblank, no comma, line break or surrounding whitespace. No parent, item assignment or raw parameters. A complete bounded typed application-tags scan rejects exact and case/Unicode-equivalent names; preflight is sequential, non-atomic and not a reservation. Separate exact-request approval, process-local write opt-in and explicit execute are required. One native make new tag; capture its returned ID and verify unique tstg membership, exact name and observed parent absence. No callbacks, navigation, automatic retry, fallback, repair, deletion or name-based identity recovery. Historical Mac checks verified top-level tag creation. No usage counts or direct/inherited tag provenance claims.',
    object_schema({'fields': object_schema({'title': {'type': 'string', 'minLength': 1, 'maxLength': 80}}, ['title']),
                   'execution': EXECUTION}, ['fields']), writing=True))
METHODS['things_create_tag'] = 'create_tag'
from .tag_usage import FILTER_NAMES as TAG_USAGE_FILTER_NAMES
TOOL_DEFINITIONS.append(definition(
    'things_tag_usage',
    'Read one explicit scope for one exact existing native tag ID. Resolve unique genuine tstg identity and current name before any task scan; reject conflicting exact/case/Unicode names. Summary only by default; include_items=true returns bounded stable-ID/status pages, never titles or notes. Counts cover the complete bounded supported scope or explicit native Logbook date window, with status/deadline/history filters applied before pagination. Area means direct tasks only, excluding project children and container matches. Observed tag-name equality does not establish direct/inherited provenance, tag-hierarchy expansion or UI-filter equivalence. No global scan or aggregation of overlapping builtin views. Two scope scans bracketed by tag identity/hierarchy checks remain non-atomic. Repeat identical arguments with next_cursor; detected changes reject continuation. expected_tag_name optionally rejects a rename since a previous observation. No writes, callbacks, notes, indexing or navigation.',
    object_schema({**PAGE, 'tag_id': ID, 'scope': SCOPE,
                   'include_items': {'type': 'boolean', 'default': False},
                   'expected_tag_name': {'type': 'string', 'maxLength': 20000},
                   'filters': object_schema({key: FILTERS['properties'][key] for key in TAG_USAGE_FILTER_NAMES})},
                  ['tag_id', 'scope'])))
TOOL_DEFINITIONS[-1]['annotations']['idempotentHint'] = False
METHODS['things_tag_usage'] = 'tag_usage'
TOOL_DEFINITIONS.append(definition(
    'things_create_task_approved',
    'Use only when things_server_info reports approved_creation.enabled=true. Otherwise use things_create_task for preview. Create ONE task after confirmation of the exact request in the trusted local Codex host. Omitted destination is Inbox; no Inbox discovery needed. True + Enter authorizes; False + Enter rejects; Esc cancels. Outer tool permission, chat approval and approval arguments do not authorize. Supported: title, optional notes, existing tags, date-only deadline in Inbox or exact existing project; direct Area title only. This confirmation applies only to the specified creation. Scheduled creation is preview-only. Requires supported form elicitation and activated integration; otherwise fails closed. No persistent write opt-in. Wait on the SAME running exec cell until the final result. Never retry or create a replacement after uncertainty.',
    object_schema({'fields': CREATE_FIELDS,
                   'destination': object_schema({'kind': {'enum': ['builtin', 'project', 'area']}, 'id': ID}, ['kind', 'id'])},
                  ['fields']), writing=True))
METHODS['things_create_task_approved'] = 'create_task_approved'
from .permissions import CAPABILITIES
TOOL_DEFINITIONS.append(definition(
    'things_permissions',
    'Show Things permissions, reduce an active grant, return to read-only, or request scoped session permissions. '
    'A request opens a trusted client form and grants authority only on approval. '
    'Omit minutes for the lifetime of this stdio connection. Use interactive to resume per-operation confirmation.',
    object_schema({'action': {'enum': ['status', 'request', 'restrict', 'read_only', 'interactive']},
                   'capabilities': {'type': 'array', 'minItems': 1, 'uniqueItems': True,
                                    'items': {'enum': list(CAPABILITIES)}},
                   'minutes': {'type': 'integer', 'minimum': 1, 'maximum': 480}}, []), writing=True))
METHODS['things_permissions'] = 'permissions'
TOOL_DEFINITIONS.extend([
    definition('things_delete_task',
               'Preview or delete one exact ordinary task by moving it to Things\' Trash. It stays recoverable in Things '
               'with Put Back until the Trash is emptied; the bridge never empties the Trash. Repeating tasks are refused. '
               'Execution requires approval for delete_tasks and a reviewed Things build. Never retry an uncertain write.',
               object_schema({'id': ID, 'execution': EXECUTION}, ['id']), writing=True),
    definition('things_delete_project',
               'Preview or delete one exact project by moving it, with everything inside it, to Things\' Trash. Preview '
               'reports how many tasks and headings it contains. Recoverable in Things with Put Back until the Trash is '
               'emptied. Projects containing repeating tasks are refused. Execution requires approval for delete_projects. '
               'Never retry an uncertain write.',
               object_schema({'id': ID, 'execution': EXECUTION}, ['id']), writing=True),
])
TOOL_DEFINITIONS.extend([
    definition('things_restore_' + kind,
               'Preview or put back one exact ' + kind + ' from Things\' Trash to where it was, like Put Back in Things. '
               + ('A task inside a project goes back into that project. ' if kind == 'task' else
                  'Its tasks come back with it. ') +
               'Its project, heading, area, start date and Someday come back too; This Evening comes back as Today. '
               'Completed, canceled and repeating items and items with a reminder must be put back in Things. Execution requires approval for restore_' + kind + 's. '
               'Never retry an uncertain write.',
               object_schema({'id': ID, 'execution': EXECUTION}, ['id']), writing=True)
    for kind in ('task', 'project')])
METHODS.update({'things_delete_task': 'delete_task', 'things_delete_project': 'delete_project',
                'things_restore_task': 'restore_task', 'things_restore_project': 'restore_project'})
PROJECT_UPDATE_FIELDS = {**UPDATE_FIELDS, "properties": {
    key: value for key, value in UPDATE_FIELDS["properties"].items() if key not in ("project_id", "destination")}}
PROJECT_UPDATE_FIELDS["properties"]["status"] = {
    "enum": ["open", "completed", "canceled"],
    "description": "Complete or cancel an open project (Things also closes its open tasks), or reopen it (its tasks stay closed)."}
PROJECT_UPDATE_FIELDS["properties"]["area_id"] = {"anyOf": [
    ID | {"description": "Move an open project into this exact area."},
    {"type": "null", "description": "Take an open project out of its area."}]}
PROJECT_UPDATE_FIELDS["properties"]["when"] = {
    "type": "string", "pattern": "^(today|anytime|someday|[0-9]{4}-[0-9]{2}-[0-9]{2})$",
    "description": "Schedule an open project for a local date, or move it to Today, Anytime or Someday."}
TOOL_DEFINITIONS.extend([
    definition('things_update_project',
               'Preview or change one exact project: rename it, replace notes or tags, set or clear its deadline, '
               'schedule it, move it into or out of an area, or complete, cancel or reopen it. Execute one field per call (preview may show several). '
               'Completing or canceling also closes every open task inside, as in Things; preview reports how many. '
               'Projects that repeat or contain repeating tasks are refused. Execution requires approval for '
               'edit_projects, move_projects, complete_projects, cancel_projects or reopen_projects. Never retry an uncertain write.',
               object_schema({'id': ID, 'fields': PROJECT_UPDATE_FIELDS, 'execution': EXECUTION}, ['id', 'fields']),
               writing=True),
    definition('things_get_checklist',
               "Read one task's checklist items (id, title, status) in order from the local Things store. Read-only: "
               'checklists cannot be changed through this bridge. Needs a reviewed Things build.',
               object_schema({'id': ID}, ['id'])),
])
METHODS.update({'things_update_project': 'update_project', 'things_get_checklist': 'get_checklist'})
TOOL_DEFINITIONS.extend([
    definition('things_update_area',
               'Preview or change one exact area: rename it or replace its tags (existing exact tag names; [] clears). '
               'One field per execution. A name already used by another area is refused. Execution requires approval '
               'for edit_areas. Never retry an uncertain write.',
               object_schema({'id': ID, 'fields': object_schema({
                   'title': {'type': 'string', 'minLength': 1, 'maxLength': 500},
                   'tags': FIELDS['properties']['tags']}) | {'minProperties': 1},
                   'execution': EXECUTION}, ['id', 'fields']), writing=True),
    definition('things_update_tag',
               'Preview or change one exact tag: rename it (every item keeps it under the new name; preview reports how '
               'many) or put it under another tag with parent_id. One field per execution. A name another tag already '
               "uses is refused. Things' scripting cannot take a tag out of its parent again. Tags are never deleted. "
               'Execution requires approval for edit_tags. Never retry an uncertain write.',
               object_schema({'id': ID, 'fields': object_schema({
                   'title': {'type': 'string', 'minLength': 1, 'maxLength': 80},
                   'parent_id': ID}) | {'minProperties': 1},
                   'execution': EXECUTION}, ['id', 'fields']), writing=True),
    definition('things_get_headings',
               "Read one project's headings (id, title, status, task counts) in Things' order from the local store. "
               'Read-only. Use a heading id as a creation destination to add a task under it.',
               object_schema({'id': ID}, ['id'])),
])
METHODS.update({'things_update_area': 'update_area', 'things_update_tag': 'update_tag', 'things_get_headings': 'get_headings'})
TOOL_DEFINITIONS.append(definition(
    'things_create_task_under_heading',
    'Preview or create ONE task under an exact heading (from things_get_headings) of an open project. Fields: '
    'title, optional notes, existing tags, date-only deadline, when (a start list or date) and checklist. The heading and its project must be open and not '
    'repeating. Created through a Things link; the result is verified under that heading. Execution requires approval '
    'for create_tasks. Never retry an uncertain write.',
    object_schema({'heading_id': ID, 'fields': TASK_CREATE_FIELDS, 'execution': EXECUTION},
                  ['heading_id', 'fields']), writing=True))
METHODS['things_create_task_under_heading'] = 'create_task_under_heading'
OUTLINE_TASK = object_schema({
    'type': {'const': 'task'}, 'title': {'type': 'string', 'minLength': 1, 'maxLength': 500},
    'notes': {'type': 'string', 'maxLength': 10000}, 'deadline': FIELDS['properties']['deadline'],
    'when': {'type': 'string', 'pattern': TASK_WHEN},
    'tags': FIELDS['properties']['tags'], 'checklist': CHECKLIST}, ['type', 'title'])
OUTLINE_HEADING = object_schema({'type': {'const': 'heading'}, 'title': {'type': 'string', 'minLength': 1, 'maxLength': 500}},
                                ['type', 'title'])
TOOL_DEFINITIONS.append(definition(
    'things_create_project_with_headings',
    'Preview or create ONE new project laid out in order: headings, and tasks under the heading before them '
    '(tasks before the first heading sit at the top of the project). Project: title, optional notes, tags, deadline, '
    'when (today, anytime, someday or a date) and area_id. Tasks: title, optional notes, tags, deadline, checklist and when '
    '(including evening). At most 20 headings and 100 tasks; tags must already exist. An open project with the same exact title '
    'is refused. Created through one Things link, then the project, every heading and every task are checked '
    'by exact ID. Execution requires approval for create_projects. Never retry an uncertain write.',
    object_schema({'fields': object_schema({
        'title': {'type': 'string', 'minLength': 1, 'maxLength': 500}, 'notes': {'type': 'string', 'maxLength': 10000},
        'tags': FIELDS['properties']['tags'], 'deadline': FIELDS['properties']['deadline'],
        'when': {'type': 'string', 'pattern': '^(today|anytime|someday|[0-9]{4}-[0-9]{2}-[0-9]{2})$'}}, ['title']),
        'items': {'type': 'array', 'minItems': 1, 'maxItems': 120, 'items': {'anyOf': [OUTLINE_HEADING, OUTLINE_TASK]}},
        'area_id': ID, 'execution': EXECUTION}, ['fields', 'items']), writing=True))
METHODS['things_create_project_with_headings'] = 'create_project_with_headings'

VALIDATORS = {d["name"]: Draft202012Validator(d["inputSchema"]) for d in TOOL_DEFINITIONS}
# item validation belongs to all-item preflight so failures retain item indices.
BATCH_ENVELOPE = Draft202012Validator(object_schema({
    'tasks': {'type': 'array', 'minItems': 1, 'maxItems': 5}, 'execution': EXECUTION}, ['tasks']))


# the general tools (core_tools.py) sit on top of the ones above.
CORE_NAMES = ('things_find', 'things_get', 'things_change')


def validate_call(name, arguments):
    if name in CORE_NAMES:
        if type(arguments) is not dict:
            raise BridgeError("INVALID_INPUT", "Tool arguments must be an object.")
        from .core_tools import validate
        return validate(name, arguments)
    if name not in METHODS:
        raise BridgeError("UNKNOWN_TOOL", "This tool is not exposed by Things3 Everywhere.")
    if type(arguments) is not dict:
        raise BridgeError("INVALID_INPUT", "Tool arguments must be an object.")
    if name == "things_create_task" and "fields" in arguments:
        v.creation_fields(arguments["fields"], v.destination(arguments.get("destination")), allow_checklist=True)
    elif name == 'things_create_project' and 'fields' in arguments:
        from .project_creation import request_value
        request_value(arguments['fields'], arguments.get('area_id'))
    elif name == 'things_create_tag' and 'fields' in arguments:
        from .tag_creation import request_value
        request_value(arguments['fields'])
    elif name == 'things_create_area' and 'fields' in arguments:
        from .area_creation import request_value
        request_value(arguments['fields'])
    elif name == "things_update_task" and "fields" in arguments:
        v.update_fields(arguments["fields"])
    elif name == "things_update_project" and "fields" in arguments:
        v.project_update_fields(arguments["fields"])
    elif name == "things_create_project_with_headings" and "fields" in arguments and "items" in arguments:
        from .json_creation import outline_request
        outline_request(arguments["fields"], arguments["items"], arguments.get("area_id"))
    elif name == "things_create_task_under_heading" and "fields" in arguments:
        v.creation_fields(arguments["fields"], {"kind": "project", "id": "Heading-project"}, allow_checklist=True)
    elif name == "things_update_area" and "fields" in arguments:
        v.area_update_fields(arguments["fields"])
    elif name == "things_update_tag" and "fields" in arguments:
        v.tag_update_fields(arguments["fields"])
    validator = BATCH_ENVELOPE if name == 'things_create_tasks' else VALIDATORS[name]
    if not validator.is_valid(arguments):
        raise BridgeError("INVALID_INPUT", "Arguments do not match the tool schema; unknown arguments are rejected.")


TRASH_AWARE = {'things_get_task', 'things_update_task', 'things_complete_task', 'things_delete_task',
               'things_delete_project', 'things_update_project', 'things_get_checklist', 'things_get_headings', 'things_get_collection', 'things_prepare_manual_change', 'things_show_item'}


def _in_trash(service, name, arguments, error):
    """Replace a generic refusal with IN_TRASH when the exact item is in Things' Trash."""
    if error.code not in ('ITEM_KIND_UNSUPPORTED', 'NOT_FOUND', 'PROPERTY_UNAVAILABLE') or name not in TRASH_AWARE:
        return error
    target = arguments.get('id') if isinstance(arguments, dict) else None
    if not isinstance(target, str):
        return error
    from .native_observer import trash_error
    transport = getattr(getattr(service, 'adapter', None), 'transport', None)
    return trash_error(target, getattr(transport, 'app_path', None)) or error


def dispatch(service, name, arguments):
    """Return (structured body, is_error) for either MCP or CLI. Never echo exceptions."""
    try:
        validate_call(name, arguments)
        if name in CORE_NAMES:
            from .core_tools import run
            return run(service, name, arguments), False
        body = getattr(service, METHODS[name])(**arguments)
        return body, name == 'things_create_tasks' and body['outcome'] in ('stopped', 'rejected_before_dispatch')
    except BridgeError as error:
        public = _in_trash(service, name, arguments, error).public()
        if name in CORE_NAMES and error.outcome == 'not_attempted':
            # nothing was sent, so correcting the call and trying again is fine.
            public.pop('retry_safe')
        return {"error": public}, True
    except Exception:
        return {"error": unexpected_error().public()}, True

