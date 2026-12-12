"""Bounded read contracts and process-local pagination, separate from approvals."""

from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
import math
import re
from secrets import token_hex
from threading import RLock
from time import monotonic

from .errors import BridgeError
from . import validation as v

BUILTINS = ('Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday', 'Logbook')
KINDS = ('builtin', 'project', 'area', 'tag')
SCAN_CAP = 500
MAX_BYTES = 2_000_000
NOTES_SEARCH_CAP = 100
NOTE_CHAR_CAP = 20_000
NOTES_SEARCH_BYTES = 512 * 1024
LIFECYCLE = {'completed': 'completion_date', 'canceled': 'cancellation_date'}
DATE_WINDOWS = ('completed_from', 'completed_before', 'canceled_from', 'canceled_before')
SORT_MODES = ('stable_id_asc', 'title_asc', 'title_desc', 'deadline_asc', 'deadline_desc',
              'completed_asc', 'completed_desc', 'canceled_asc', 'canceled_desc')


def sort_value(sort, scope, filters):
    if type(sort) is not str or sort not in SORT_MODES:
        v.invalid('Unsupported task sort mode.')
    primary = sort.rsplit('_', 1)[0]
    if primary in LIFECYCLE and (scope != {'kind': 'builtin', 'id': 'Logbook'}
                                or filters.get('status') != primary):
        v.invalid('Lifecycle sorting requires explicit Logbook scope and matching status.')
    return sort


def sorted_tasks(records, sort):
    # stable sorts keep the ID tie-breaker ascending even for descending values.
    records = sorted(records, key=lambda r: r['id'])
    if sort == 'stable_id_asc':
        return records
    primary, direction = sort.rsplit('_', 1)
    field = LIFECYCLE.get(primary, primary)
    present = [r for r in records if r[field] is not None]
    missing = [r for r in records if r[field] is None]
    return sorted(present, key=lambda r: r[field], reverse=direction == 'desc') + missing


def fail(code, message):
    raise BridgeError(code, message)


def scope_value(scope):
    if type(scope) is not dict or set(scope) != {'kind', 'id'}:
        v.invalid('scope requires exactly kind and id.')
    kind, id = scope['kind'], scope['id']
    if kind == 'builtin':
        if id not in BUILTINS:
            v.invalid('Unsupported built-in scope; Trash is excluded.')
    elif kind in ('project', 'area'):
        v.task_id(id)
    else:
        v.invalid('scope kind must be builtin, project or area.')
    return dict(scope)


def filters_value(filters):
    if type(filters) is not dict or set(filters) - {'title_contains', 'notes_contains', 'status', 'tags_all', 'deadline_from', 'deadline_through', *DATE_WINDOWS, 'project_id', 'direct_area_id'}:
        v.invalid('Unsupported task filters.')
    result = dict(filters)
    if 'title_contains' in result:
        v.text(result['title_contains'], 'title_contains', 500, nonempty=True)
    if 'notes_contains' in result:
        v.text(result['notes_contains'], 'notes_contains', 500, nonempty=True)
    if 'status' in result and result['status'] not in ('open', 'completed', 'canceled'):
        v.invalid('Unsupported status.')
    if 'tags_all' in result:
        tags = result['tags_all']
        if type(tags) is not list or len(tags) > 25:
            v.invalid('tags_all must contain at most 25 distinct names.')
        for tag in tags:
            v.text(tag, 'tag', 80, nonempty=True)
        if len(set(tags)) != len(tags):
            v.invalid('tags_all must contain distinct names.')
        result['tags_all'] = sorted(tags)
    for key in ('deadline_from', 'deadline_through'):
        if key in result:
            v.iso_date(result[key])
    if result.get('deadline_from', '') > result.get('deadline_through', '9999-12-31'):
        v.invalid('Deadline range is reversed.')
    windows = [status for status in LIFECYCLE if any(status + suffix in result for suffix in ('_from', '_before'))]
    if len(windows) > 1:
        v.invalid('Completion and cancellation windows cannot be combined.')
    for status in windows:
        lower, upper = status + '_from', status + '_before'
        if lower not in result or upper not in result:
            v.invalid('Lifecycle windows require both from and before bounds.')
        v.iso_date(result[lower], lower)
        v.iso_date(result[upper], upper)
        if result[lower] >= result[upper]:
            v.invalid('Lifecycle from must be earlier than before.')
        if result.get('status') != status:
            v.invalid('Lifecycle windows require the matching explicit status.')
    for key in ('project_id', 'direct_area_id'):
        if key in result:
            v.task_id(result[key])
    if 'project_id' in result and 'direct_area_id' in result:
        v.invalid('Project and direct-area membership cannot be combined.')
    return result


def history_value(scope, filters, include_lifecycle_dates=False):
    """Build only validated native selection data, never executable predicates."""
    scope_value(scope)
    filters = filters_value(filters)
    v.boolean(include_lifecycle_dates, 'include_lifecycle_dates')
    historical = include_lifecycle_dates or any(k in filters for k in (*DATE_WINDOWS, 'project_id', 'direct_area_id'))
    if historical and scope != {'kind': 'builtin', 'id': 'Logbook'}:
        v.invalid('Lifecycle dates and historical parent filters require explicit Logbook scope.')
    fields = list(LIFECYCLE.values()) if include_lifecycle_dates else []
    window = None
    for status, field in LIFECYCLE.items():
        if status + '_from' in filters:
            window = dict(status=status, field=field, **{'from': filters[status + '_from'], 'before': filters[status + '_before']})
            if field not in fields:
                fields.append(field)
    return dict(fields=sorted(fields), window=window)


def matches(task, filters):
    return (('title_contains' not in filters or filters['title_contains'] in task['title'])
            and ('status' not in filters or filters['status'] == task['status'])
            and set(filters.get('tags_all', [])) <= set(task['tags'])
            and all(task['deadline'] is not None and (task['deadline'] >= value if key == 'deadline_from'
                    else task['deadline'] <= value) for key, value in filters.items() if key.startswith('deadline_'))
            and all(task.get(field) is not None and filters[status + '_from'] <= task[field] < filters[status + '_before']
                    and task['status'] == status for status, field in LIFECYCLE.items() if status + '_from' in filters)
            and ('project_id' not in filters or task['project_id'] == filters['project_id'])
            and ('direct_area_id' not in filters or (task['project_id'] is None and task['area_id'] == filters['direct_area_id'])))


def native_history_value(scope, value):
    if type(value) is not dict or set(value) != {'fields', 'window'}:
        v.invalid('Invalid internal lifecycle selection.')
    fields, window = value['fields'], value['window']
    if type(fields) is not list or fields not in ([LIFECYCLE['completed']], [LIFECYCLE['canceled']], sorted(LIFECYCLE.values())):
        v.invalid('Invalid internal lifecycle fields.')
    filters = {}
    if window is not None:
        if type(window) is not dict or set(window) != {'status', 'field', 'from', 'before'}:
            v.invalid('Invalid internal lifecycle window.')
        status = window['status']
        if type(status) is not str or status not in LIFECYCLE or window['field'] != LIFECYCLE[status]:
            v.invalid('Invalid internal lifecycle status.')
        filters = {'status': status, status + '_from': window['from'], status + '_before': window['before']}
    checked = history_value(scope, filters, len(fields) == 2 or window is None)
    if window is None:
        # a sort may request exactly one lifecycle property without a date window.
        checked['fields'] = fields
    if checked != value:
        v.invalid('Invalid internal lifecycle selection.')
    return checked


def checked_rows(response, category, lifecycle_fields=(), *, include_activation_date=False):
    """Validate the entire bounded scan before returning any partial records."""
    try:
        rows = response['rows']
        if type(rows) is not list:
            raise ValueError()
        if len(rows) > SCAN_CAP:
            fail('SNAPSHOT_LIMIT', 'Scope exceeds the 500-candidate limit; no partial results returned.')
        records = []
        for row in rows:
            if type(row) is not list or len(row) != (((9 if lifecycle_fields else 8) + int(include_activation_date)) if category == 'task' else 6):
                raise ValueError()
            if category == 'task':
                id, title, status, tags, deadline, project, area, modified = row[:8]
                v.task_id(id)
                v.text(title, 'title', 20000)
                if status not in ('open', 'completed', 'canceled') or type(tags) is not list:
                    raise ValueError()
                for tag in tags:
                    v.text(tag, 'tag', 20000)
                if deadline is not None:
                    v.iso_date(deadline)
                for parent in (project, area):
                    if parent is not None:
                        v.task_id(parent)
                if modified is not None and (type(modified) not in (int, float) or not math.isfinite(modified)):
                    raise ValueError()
                records.append(dict(kind='task', id=id, title=title, status=status, tags=sorted(set(tags)),
                                    deadline=deadline, project_id=project, area_id=area, modification_stamp=modified))
                if include_activation_date:
                    from .scheduling import activation_value
                    records[-1].update(activation_value(row[-1]))
                if lifecycle_fields:
                    observed = row[8]
                    if type(observed) is not dict or set(observed) != set(lifecycle_fields):
                        raise ValueError()
                    availability = {field: 'not_requested' for field in LIFECYCLE.values()}
                    for field, value in observed.items():
                        if value is not None:
                            if type(value) is not str or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}', value):
                                raise ValueError()
                            datetime.fromisoformat(value)
                        if LIFECYCLE.get(status) == field:
                            records[-1][field] = value[:10] if value is not None else None
                            availability[field] = 'available' if value is not None else 'missing'
                        else:
                            availability[field] = 'not_applicable'
                    records[-1]['field_availability'] = availability
                    records[-1]['_lifecycle_observation'] = observed
            else:
                kind, id, name, parent, status, builtin = row
                if kind != category:
                    raise ValueError()
                v.task_id(id)
                v.text(name, 'name', 20000)
                if parent is not None:
                    v.task_id(parent)
                if kind == 'project':
                    if status not in ('open', 'completed', 'canceled') or builtin is not None:
                        raise ValueError()
                elif status is not None:
                    raise ValueError()
                if kind == 'builtin':
                    if builtin not in BUILTINS or parent is not None:
                        raise ValueError()
                elif builtin is not None:
                    raise ValueError()
                if kind == 'area' and parent is not None:
                    raise ValueError()
                record = dict(kind=kind, id=id, name=name)
                if kind == 'project':
                    record.update(area_id=parent, status=status, membership='application_projects')
                elif kind == 'tag':
                    record['parent_tag_id'] = parent
                elif kind == 'builtin':
                    record['scope'] = dict(kind='builtin', id=builtin)
                    record['creation_destination'] = dict(kind='builtin', id='Inbox') if builtin == 'Inbox' else None
                records.append(record)
        if len({r['id'] for r in records}) != len(records):
            fail('IDENTITY_CONFLICT', 'The collection returned duplicate stable IDs.')
        if category == 'tag':
            from .tag_creation import validate_hierarchy
            validate_hierarchy(records)
        records.sort(key=lambda r: r['id'])
        if len(json.dumps(records, ensure_ascii=True).encode()) > MAX_BYTES:
            fail('SNAPSHOT_LIMIT', 'Summary scan exceeds the two-megabyte limit; select a smaller scope.')
        return records
    except (KeyError, TypeError, ValueError, BridgeError) as error:
        if isinstance(error, BridgeError) and error.code in ('IDENTITY_CONFLICT', 'SNAPSHOT_LIMIT', 'TAG_HIERARCHY_INVALID'):
            raise
        fail('INVALID_RESPONSE', 'Things returned invalid workspace records; no partial results returned.')


class WorkspaceReads:
    TTL = 300
    CAPACITY = 8

    def __init__(self, adapter, *, clock=monotonic):
        self.adapter, self.clock = adapter, clock
        self.namespace = token_hex(16)
        self._cursors = {}
        self._lock = RLock()

    def discard_cursor(self, cursor):
        """Release one unused continuation owned by an in-process caller."""
        with self._lock:
            self._cursors.pop(cursor, None)

    def collections(self, kind, page_size=25, cursor=None, include_open_counts=False):
        if kind not in KINDS:
            v.invalid('kind must be builtin, project, area or tag.')
        v.boolean(include_open_counts, 'include_open_counts')
        if include_open_counts and kind != 'project':
            v.invalid('include_open_counts requires kind=project.')
        request = {'operation': 'collections', 'kind': kind, 'page_size': v.limit(page_size)}
        if include_open_counts:
            request['include_open_counts'] = True
        return self._page(request, cursor)

    def tasks(self, scope, filters=None, page_size=25, include_notes=False, cursor=None, include_lifecycle_dates=False,
              sort='stable_id_asc', include_activation_date=False):
        request = dict(operation='tasks', scope=scope_value(scope), filters=filters_value({} if filters is None else filters),
                       page_size=v.limit(page_size), include_notes=v.boolean(include_notes, 'include_notes'))
        v.boolean(include_activation_date, 'include_activation_date')
        if include_activation_date:
            request['include_activation_date'] = True
        history = history_value(request['scope'], request['filters'], include_lifecycle_dates)
        request['sort'] = sort_value(sort, request['scope'], request['filters'])
        primary = sort.rsplit('_', 1)[0]
        if primary in LIFECYCLE:
            request['lifecycle_output_fields'] = history['fields'][:]
            history['fields'] = sorted(set(history['fields']) | {LIFECYCLE[primary]})
        if history['fields']:
            request['history'] = history
        if 'notes_contains' in request['filters']:
            request['notes_search_limits'] = dict(candidates=NOTES_SEARCH_CAP, characters=NOTE_CHAR_CAP,
                                                utf8_bytes=NOTES_SEARCH_BYTES)
        return self._page(request, cursor)

    def _search_notes(self, request, candidates):
        limits = request['notes_search_limits']
        if len(candidates) > limits['candidates']:
            fail('NOTES_SEARCH_LIMIT', 'Too many task notes to search. Narrow the project, status, title or deadline filters.')
        ids = [r['id'] for r in candidates]
        notes = self.adapter.workspace_notes(request['scope'], ids, byte_limit=limits['utf8_bytes']) if ids else {}
        if type(notes) is not dict or set(notes) != set(ids):
            fail('COLLECTION_CHANGED', 'Search candidates changed while reading notes; begin a fresh query.')
        total_bytes = 0
        for value in notes.values():
            if isinstance(value, str) and len(value) > limits['characters']:
                fail('PROPERTY_LIMIT', 'A task note exceeds the search character limit. Narrow the scope or summary filters.')
            try:
                v.text(value, 'notes', limits['characters'])
            except BridgeError:
                fail('INVALID_RESPONSE', 'Things returned invalid search notes; no partial results returned.')
            total_bytes += len(value.encode('utf-8'))
        if total_bytes > limits['utf8_bytes']:
            fail('NOTES_SEARCH_LIMIT', 'Task notes exceed the search text budget. Narrow the project, status, title or deadline filters.')
        return notes, total_bytes

    def tag_usage(self, tag_id, scope, include_items=False, filters=None, page_size=25, cursor=None, expected_tag_name=None):
        from .tag_usage import FILTER_NAMES
        filters = {} if filters is None else filters
        if type(filters) is not dict or set(filters) - set(FILTER_NAMES):
            v.invalid('Tag usage supports status, deadline and explicit Logbook history filters only; notes are never read.')
        request = dict(operation='tag_usage', tag_id=v.task_id(tag_id), scope=scope_value(scope),
                       include_items=v.boolean(include_items, 'include_items'), filters=filters_value(filters),
                       page_size=v.limit(page_size), include_notes=False, sort='stable_id_asc')
        if cursor is not None and not include_items:
            v.invalid('A tag usage cursor requires include_items=true.')
        if expected_tag_name is not None:
            request['expected_tag_name'] = v.text(expected_tag_name, 'expected_tag_name', 20000)
        history = history_value(request['scope'], request['filters'])
        if history['fields']:
            request['history'] = history
        return self._page(request, cursor)

    def _page(self, request, cursor):
        with self._lock:
            now = self.clock()
            self._cursors = {k: s for k, s in self._cursors.items() if now < s['expires']}
            state = None
            if cursor is not None:
                if not isinstance(cursor, str) or not re.fullmatch(r'p1\.[0-9a-f]{32}\.[0-9a-f]{48}', cursor):
                    fail('CURSOR_INVALID', 'Malformed pagination cursor.')
                if cursor.split('.')[1] != self.namespace:
                    fail('CURSOR_INSTANCE_MISMATCH', 'Cursor belongs to another process; begin a new query.')
                state = self._cursors.get(cursor)
                if state is None:
                    fail('CURSOR_UNAVAILABLE', 'Cursor expired or is unavailable; begin a new query.')
                if state['request'] != request:
                    fail('CURSOR_INCOMPATIBLE', 'Repeat the original scope, filters, sort, projection and page size.')
            usage = request['operation'] == 'tag_usage'
            task_operation = request['operation'] in ('tasks', 'tag_usage')
            tag_evidence = None
            if usage:
                try:
                    tag_evidence = self.adapter.inspect_tag_usage(request['tag_id'])
                    if ('expected_tag_name' in request
                            and request['expected_tag_name'] != tag_evidence['tag']['name']):
                        fail('TAG_CHANGED', 'The selected tag name differs from the expected observation; no usage count returned.')
                    scan_request = dict(operation='tasks', scope=request['scope'], filters=request['filters'])
                    if 'history' in request:
                        scan_request['history'] = request['history']
                    rows = self.adapter.workspace_scan(scan_request)
                    if self.adapter.workspace_scan(scan_request) != rows:
                        fail('COLLECTION_CHANGED', 'Scope changed during tag usage reads; no partial counts returned.')
                    if self.adapter.inspect_tag_usage(request['tag_id']) != tag_evidence:
                        fail('COLLECTION_CHANGED', 'Tag identity, name or hierarchy changed during usage reads; begin again.')
                except BaseException:
                    if cursor:
                        self._cursors.pop(cursor, None)
                    raise
            else:
                rows = self.adapter.workspace_scan(request)
            evidence = {'rows': rows, 'tag': tag_evidence} if usage else rows
            summary_digest = sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()).hexdigest()
            if state and state.get('summary_digest', state['digest']) != summary_digest:
                del self._cursors[cursor]
                fail('COLLECTION_CHANGED', 'Scope changed between pages; discard prior pages and begin again.')
            expires = state['expires'] if state else now + self.TTL
            if self.clock() >= expires:
                fail('CURSOR_UNAVAILABLE', 'The pagination time limit elapsed; begin a new query.')
            matching = [r for r in rows if matches(r, request['filters'])] if task_operation else rows
            observed_tag_matches = None
            if usage:
                name = tag_evidence['tag']['name']
                observed_tag_matches = sum(name in r['tags'] for r in rows)
                matching = [r for r in matching if name in r['tags']]
            digest = summary_digest
            search_notes = None
            search_metadata = None
            if 'notes_search_limits' in request:
                try:
                    search_notes, byte_count = self._search_notes(request, matching)
                    # include nonmatching candidates: note-only edits can change membership.
                    note_digest = sha256(json.dumps(search_notes, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
                    digest = sha256((summary_digest + note_digest).encode()).hexdigest()
                    if state and state['digest'] != digest:
                        fail('COLLECTION_CHANGED', 'Candidate notes changed between pages; discard prior pages and begin again.')
                    if search_notes and self.adapter.workspace_scan(request) != rows:
                        fail('COLLECTION_CHANGED', 'Scope changed while searching notes; begin a fresh query.')
                except BaseException:
                    if cursor:
                        self._cursors.pop(cursor, None)
                    raise
                search_metadata = dict(summary_candidates=len(matching), searched_count=len(search_notes),
                                       utf8_bytes=byte_count, complete=True, limits=dict(request['notes_search_limits']))
                matching = [r for r in matching if request['filters']['notes_contains'] in search_notes[r['id']]]
            if task_operation:
                matching = sorted_tasks(matching, request['sort'])
            offset = state['offset'] if state else 0
            page = deepcopy(matching[offset:offset + request['page_size']])
            if usage and not request['include_items']:
                page = []
            if request.get('include_notes') and page:
                notes = ({r['id']: search_notes[r['id']] for r in page} if search_notes is not None else
                         self.adapter.workspace_notes(request['scope'], [r['id'] for r in page]))
                if set(notes) != {r['id'] for r in page}:
                    fail('COLLECTION_CHANGED', 'Page membership changed while fetching notes; begin again.')
                for record in page:
                    record['notes'] = notes[record['id']]
                if search_notes is None and self.adapter.workspace_scan(request) != rows:
                    if cursor:
                        self._cursors.pop(cursor, None)
                    fail('COLLECTION_CHANGED', 'Scope changed while fetching notes; begin again.')
            if self.clock() >= expires:
                if cursor:
                    self._cursors.pop(cursor, None)
                fail('CURSOR_UNAVAILABLE', 'Pagination expired during page reads; begin again.')
            for record in page:
                record.pop('modification_stamp', None)
                record.pop('_lifecycle_observation', None)
                record.pop('_count_digest', None)
                record.pop('_count_candidates', None)
                if 'lifecycle_output_fields' in request:
                    public_fields = request['lifecycle_output_fields']
                    for field in LIFECYCLE.values():
                        if field not in public_fields:
                            record.pop(field, None)
                            record['field_availability'][field] = 'not_requested'
                    if not public_fields:
                        record.pop('field_availability', None)
            next_offset = offset + len(page)
            has_more = next_offset < len(matching) and (not usage or request['include_items'])
            next_cursor = None
            if has_more:
                if state:
                    del self._cursors[cursor]
                elif len(self._cursors) >= self.CAPACITY:
                    fail('CURSOR_LIMIT', 'Eight pagination walks are active; finish one or wait five minutes.')
                next_cursor = 'p1.' + self.namespace + '.' + token_hex(24)
                self._cursors[next_cursor] = dict(request=deepcopy(request), digest=digest, offset=next_offset, expires=expires)
                if search_notes is not None:
                    self._cursors[next_cursor]['summary_digest'] = summary_digest
            elif cursor:
                del self._cursors[cursor]
            key = 'tasks' if request['operation'] == 'tasks' else 'collections'
            result = {key: page, 'count': len(page), 'page_size': request['page_size'], 'has_more': has_more,
                    'next_cursor': next_cursor, 'matched_count': len(matching), 'scanned_count': len(rows),
                    'scan_cap': SCAN_CAP, 'truncated': False,
                    'ordering': ('stable_id_ascending' if request.get('sort', 'stable_id_asc') == 'stable_id_asc'
                                 else request['sort']),
                    'consistency': 'bounded_rescan_non_atomic', 'cursor_ttl_seconds': self.TTL,
                    'notes_state': 'requested' if request.get('include_notes') else 'not_requested',
                    'limitations': ['No atomic snapshot; transient edits and edits after the last scan may escape detection. Unfetched notes changes rely on a present modification date.',
                                    'Area scope includes direct tasks only; project children require project scope.',
                                    'Tags are the AppleScript tags collection; no inherited-tag expansion.',
                                    'Authoritative UI Start/When, reminders, headings, checklists and recurrence are unsupported; optional activation_date is only an observed AppleScript property.']}
            if search_metadata is not None:
                result['notes_search'] = search_metadata
                result['limitations'][0] = 'Non-atomic scoped read; candidate note digests are revalidated on continuation. Transient edits or edits after the final read can escape detection.'
            if request.get('include_open_counts'):
                result.update(scope={'kind': 'project', 'membership': 'application_projects'},
                              notes_state='not_accessed',
                              open_counts={'complete': True, 'coverage': 'all_discovered_application_projects',
                                           'candidate_tasks': sum(r['_count_candidates'] for r in rows),
                                           'candidate_cap': SCAN_CAP, 'project_cap': SCAN_CAP,
                                           'semantics': 'active_ordinary_tasks_status_open',
                                           'logged_only_children_included': False},
                              mutated=False, ui_action_attempted=False)
                result['limitations'] = [
                    'Non-atomic bounded observations; transient edits and edits after final checks may escape detection.',
                    'Counts exclude project wrappers and children absent from application to-dos. No logged-only projects, notes, task titles or tags are read.'
                ]
            if request.get('scope') == {'kind': 'builtin', 'id': 'Logbook'} and ('history' in request or any(k in request['filters'] for k in ('project_id', 'direct_area_id'))):
                native_window = request.get('history', {}).get('window') is not None
                native_project = 'project_id' in request['filters']
                cap_stage = 'before_filters'
                if native_window and native_project:
                    cap_stage = 'after_native_date_window_and_project_before_other_filters'
                elif native_window:
                    cap_stage = 'after_native_date_window_before_other_filters'
                elif native_project:
                    cap_stage = 'after_native_project_before_other_filters'
                result['history'] = dict(coverage='logbook_only', unlogged_completed_included=False,
                                         date_precision='local_calendar_date', timezone='system_local',
                                         native_date_window=native_window,
                                         candidate_cap_stage=cap_stage,
                                         parent_semantics='observed_current_relationships_not_original_assignment')
                result['limitations'].append('Logbook only; completed items awaiting logging are excluded. Missing parents do not establish original assignment. Lifecycle properties require matching status; dates may be edited in Things.')
            if usage:
                result.pop('collections')
                result.update(tag=deepcopy(tag_evidence['tag']), scope=dict(request['scope']), filters=dict(request['filters']),
                              observations=dict(candidate_tasks=len(rows), observed_tag_matches=observed_tag_matches,
                                                matching_tasks=len(matching), returned_items=len(page),
                                                matching_by_status={status: sum(r['status'] == status for r in matching)
                                                                    for status in ('open', 'completed', 'canceled')}),
                              coverage=dict(scope_complete=True, candidate_scan_complete=True, global_complete=False,
                                            selection='native_date_window' if request.get('history', {}).get('window') else 'entire_supported_scope',
                                            area_tasks='direct_only', logbook='logged_only', builtin_views='may_overlap'),
                              limits=dict(candidate_tasks=SCAN_CAP, summary_bytes=MAX_BYTES, response_bytes=MAX_BYTES,
                                          page_size_max=v.MAX_RESULTS),
                              tag_semantics='observed_native_tag_set', provenance='direct_inherited_unestablished',
                              hierarchy='observed_parent_no_match_expansion', notes_state='not_accessed',
                              mutated=False, ui_action_attempted=False)
                result['limitations'] = [
                    'Sequential bounded reads, not an atomic snapshot; transient edits and edits after the final read may escape detection.',
                    'Observed task tag-name equality only; direct/inherited provenance and UI-filter equivalence are unestablished.',
                    'Tag hierarchy does not expand matches. Project and Area container tags are not task matches.',
                    'Area scope includes direct tasks only, excluding assigned-project children. Builtin views may overlap; counts cannot be added as global totals.',
                    'Logbook excludes completed items awaiting logging; parent IDs are current observations, not original assignments.'
                ]
                if request['include_items']:
                    result['items'] = [{key: r[key] for key in ('id', 'status')} for r in page]
                if len(json.dumps(result, ensure_ascii=True, allow_nan=False).encode()) > MAX_BYTES:
                    if next_cursor:
                        self._cursors.pop(next_cursor, None)
                    fail('SNAPSHOT_LIMIT', 'Tag usage response exceeds the bounded summary budget; no partial counts returned.')
            return result
