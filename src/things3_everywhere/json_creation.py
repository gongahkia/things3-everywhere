"""Creation through Things' json link: a task with a start (a date, This Evening, Today, Anytime,
Someday) or a checklist, or one project laid out with headings and tasks.

Things' scripting has no headings and no This Evening, but its json link creates both without the
separate Things token. The success callback returns only the top-level item's ID, so everything
below it is checked afterwards against the local store, by that exact ID. One dispatch, never
retried; an unconfirmed result is reported, never repaired.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
import json
import os
from pathlib import Path
from urllib.parse import quote, urlencode

from . import validation as v
from .errors import BridgeError
from .url_creation import AddAttempt, CallbackAddress, ProjectURLTransport

TASK_STARTS = ('today', 'evening', 'anytime', 'someday')
PROJECT_STARTS = ('today', 'anytime', 'someday')
MAX_HEADINGS = 20
MAX_TASKS = 100
DATA_BYTES = 60000
TASK_KEYS = {'title', 'notes', 'tags', 'deadline', 'when', 'checklist'}


def split_start(when):
    """('evening', '18:00') from "evening@18:00"; the time is None without a reminder."""
    base, _, time = when.partition('@')
    return base, time or None


def reminder_value(time):
    """Things' packed reminder time (hour << 26 | minute << 20)."""
    if time is None:
        return None
    hour, minute = map(int, time.split(':'))
    return hour << 26 | minute << 20


def _when(value, allowed, field_name='when'):
    if type(value) is str and '@' in value and 'evening' in allowed:
        return future_start(v.creation_when(value))
    if type(value) is str and value in allowed:
        return value
    return future_start(v.iso_date(value, field_name))


def future_start(when):
    """Things silently files a past start under Today, so a past date is refused before dispatch."""
    when_given = when
    when, time = split_start(when)
    if time and (when in ('today', 'evening') or when == date.today().isoformat()) and time <= datetime.now().strftime('%H:%M'):
        v.invalid('That reminder time has already passed today.')
    if when not in TASK_STARTS and when < date.today().isoformat():
        v.invalid('when is in the past; Things would put it in Today. Use today or a later date.')
    return when_given


def _task_item(value, index):
    if type(value) is not dict or value.get('type') != 'task' or set(value) - TASK_KEYS - {'type'}:
        v.invalid(f'Item {index}: a task is {{"type": "task", "title": ...}} with optional notes, tags, deadline, when and checklist.')
    item = {'type': 'task', 'title': v.text(value.get('title'), 'title', 500, nonempty=True)}
    if 'notes' in value:
        item['notes'] = v.text(value['notes'], 'notes', 10000)
    if 'deadline' in value:
        item['deadline'] = v.iso_date(value['deadline'])
    if 'when' in value:
        item['when'] = _when(value['when'], TASK_STARTS)
    if 'tags' in value:
        item['tags'] = v.fields({'tags': value['tags']})['tags']
    if 'checklist' in value:
        item['checklist'] = v.checklist(value['checklist'])
    return item


def outline_request(fields, items, area_id=None):
    """Validate one project outline: project fields plus an ordered list of headings and tasks."""
    if type(fields) is not dict or 'title' not in fields or set(fields) - {'title', 'notes', 'tags', 'deadline', 'when'}:
        raise BridgeError('UNSUPPORTED_FIELD', 'Project fields are title, notes, tags, deadline and when.')
    project = {'title': v.text(fields['title'], 'title', 500, nonempty=True)}
    if 'notes' in fields:
        project['notes'] = v.text(fields['notes'], 'notes', 10000)
    if 'tags' in fields:
        project['tags'] = v.fields({'tags': fields['tags']})['tags']
    if 'deadline' in fields:
        project['deadline'] = v.iso_date(fields['deadline'])
    if 'when' in fields:
        if fields['when'] == 'evening':
            raise BridgeError('UNSUPPORTED_FIELD', 'This Evening applies to tasks, not projects.')
        project['when'] = _when(fields['when'], PROJECT_STARTS)
    if type(items) is not list or not items:
        v.invalid('items is a non-empty list of headings and tasks, in order.')
    outline, headings, tasks = [], set(), 0
    for index, item in enumerate(items, 1):
        if type(item) is dict and item.get('type') == 'heading':
            if set(item) != {'type', 'title'}:
                v.invalid(f'Item {index}: a heading is {{"type": "heading", "title": ...}}.')
            title = v.text(item['title'], 'title', 500, nonempty=True)
            if title in headings:
                v.invalid(f'Item {index}: heading titles must be unique within the project.')
            headings.add(title)
            outline.append({'type': 'heading', 'title': title})
        else:
            outline.append(_task_item(item, index))
            tasks += 1
    if len(headings) > MAX_HEADINGS or tasks > MAX_TASKS:
        v.invalid(f'An outline has at most {MAX_HEADINGS} headings and {MAX_TASKS} tasks.')
    request = {'project': project, 'items': outline, 'area_id': None if area_id is None else v.task_id(area_id)}
    if len(json.dumps(request, ensure_ascii=True).encode()) > DATA_BYTES:
        v.invalid('The outline is too large for one Things link.')
    return request


def _todo(fields):
    attributes = {key: fields[key] for key in ('title', 'notes', 'deadline', 'when') if key in fields}
    if fields.get('when', '').startswith('today@'):
        attributes['when'] = date.today().isoformat() + fields['when'][5:]  # the documented form is a date and a time
    if fields.get('tags'):
        attributes['tags'] = list(fields['tags'])
    if fields.get('checklist'):
        attributes['checklist-items'] = [{'type': 'checklist-item', 'attributes': {'title': title}}
                                         for title in fields['checklist']]
    return attributes


def outline_data(request):
    project = request['project']
    attributes = {key: project[key] for key in ('title', 'notes', 'deadline', 'when') if key in project}
    if project.get('tags'):
        attributes['tags'] = list(project['tags'])
    if request['area_id'] is not None:
        attributes['area-id'] = request['area_id']
    attributes['items'] = [
        {'type': 'heading', 'attributes': {'title': item['title']}} if item['type'] == 'heading' else
        {'type': 'to-do', 'attributes': _todo(item)}
        for item in request['items']]
    return [{'type': 'project', 'attributes': attributes}]


def task_data(fields, destination, heading_id=None):
    attributes = _todo(fields)
    if heading_id is not None:
        attributes['heading-id'] = heading_id
    if destination['kind'] != 'builtin':
        attributes['list-id'] = destination['id']
    return [{'type': 'to-do', 'attributes': attributes}]


@dataclass(frozen=True)
class PreparedJSON:
    data_json: str = field(repr=False)
    callbacks: CallbackAddress = field(repr=False)
    url: str = field(repr=False)


def prepare_json(data, callbacks):
    if not isinstance(callbacks, CallbackAddress):
        v.invalid('Explicit callbacks are required.')
    data_json = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    parameters = {'data': data_json, 'reveal': 'false'}
    for event in ('success', 'error', 'cancel'):
        parameters['x-' + event] = callbacks.url(event)
    return PreparedJSON(data_json, callbacks, 'things:///json?' + urlencode(parameters, quote_via=quote, safe=''))


class JSONAttempt(AddAttempt):
    def _validate_prepared(self, prepared):
        if not isinstance(prepared, PreparedJSON) or prepare_json(json.loads(prepared.data_json), prepared.callbacks).url != prepared.url:
            v.invalid('Prepared URL differs from the validated request.')

    def _require_support(self):
        pass


class JSONTransport(ProjectURLTransport):
    """One json-link dispatch with a correlated callback; returns the top-level item's ID."""
    attempt_class = JSONAttempt
    prepare = staticmethod(prepare_json)

    def create(self, data, capability, check, *, execution='execute'):
        """check() re-validates targets just before dispatch; it must raise to stop."""
        self.policy.require(execution)
        attempt = None
        try:
            check()
            with self._receiver() as receiver:
                prepared = self.prepare(data, receiver.address(self.nonce_factory()))
                attempt = self.attempt_class(prepared, self.policy, ttl=60, clock=self.clock)
                receiver.attach(attempt)
                check()
                attempt.dispatch_once(lambda url: self._send_json(prepared, capability, execution, attempt.deadline),
                                      execution=execution)
                result = receiver.wait()
        except BaseException as error:
            known = attempt.result if attempt is not None else None
            if known is not None and known.task_id is not None:
                raise BridgeError('WRITE_UNVERIFIED', 'Creation was acknowledged; recovery inspection is required.',
                                  outcome='accepted_unverified', affected_id=known.task_id,
                                  creation_acknowledged=True, verification_stage='url_callback',
                                  verification_code='CALLBACK_INTERRUPTED') from None
            if attempt is not None and attempt.dispatched:
                raise BridgeError('WRITE_UNCERTAIN', 'The creation outcome is unknown. Do not retry automatically.',
                                  outcome='unknown', verification_stage='url_callback',
                                  verification_code='CALLBACK_INTERRUPTED') from None
            if isinstance(error, BridgeError):
                raise
            raise BridgeError('CALLBACK_UNAVAILABLE', 'Callback startup or pre-dispatch validation failed.') from None
        if result.event == 'success' and result.task_id is not None:
            return v.task_id(result.task_id)
        if result.outcome == 'acknowledged_unverified':
            raise BridgeError('WRITE_UNVERIFIED', 'The success callback did not contain exactly one valid ID.',
                              outcome='accepted_unverified', creation_acknowledged=True,
                              verification_stage='url_callback', verification_code='CALLBACK_ID_INVALID')
        code = {'timeout': 'CALLBACK_TIMEOUT', 'error': 'CALLBACK_ERROR', 'cancel': 'CALLBACK_CANCELED',
                'dispatch_uncertain': 'DISPATCH_UNCERTAIN', 'closed': 'CALLBACK_CLOSED'}.get(result.event, 'CALLBACK_MALFORMED')
        raise BridgeError('WRITE_UNCERTAIN', 'Creation is unconfirmed. Inspect Things before any deliberate retry.',
                          outcome='unknown', verification_stage='url_callback', verification_code=code)

    def _send_json(self, prepared, capability, execution, deadline):
        import subprocess
        self.policy.require(execution)
        if self.prepare(json.loads(prepared.data_json), prepared.callbacks).url != prepared.url:
            v.invalid('Prepared URL differs from the validated request.')
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise BridgeError('WRITE_UNCERTAIN', 'The callback deadline expired before dispatch.', outcome='unknown')
        self.policy.dispatch(capability)
        process = self.run(['/usr/bin/osascript', str(Path(__file__).with_name('open_add_url.applescript'))],
                           input=json.dumps({'url': prepared.url, 'execution': execution}).encode(),
                           capture_output=True, timeout=min(20, remaining), check=False,
                           env={**os.environ, 'THINGS_ALLOW_WRITES': 'true'})
        if process.returncode or process.stdout.strip() != b'dispatched':
            raise BridgeError('WRITE_UNCERTAIN', 'Link dispatch was not confirmed.', outcome='unknown')


# Native checks, all read-only and by exact ID.

def start_ok(row, when, today=None):
    from .native_observer import start_matches, things_date
    today = today or date.today()
    when, time = split_start(when)
    if row['reminderTime'] != reminder_value(time):
        return False
    if when == 'evening':
        return row['start'] == 1 and row['startBucket'] == 1 and things_date(row['startDate']) == today.isoformat()
    return start_matches(row, when, today) and (when in ('anytime', 'someday') or row['startBucket'] == 0)


def checklist_ok(db, task_id, fields):
    """Exactly the requested checklist items, in order and all open; none when none were requested."""
    items = db.checklist(task_id)
    return [item['title'] for item in items] == fields.get('checklist', []) and all(item['status'] == 0 for item in items)


ROW = 'SELECT uuid, type, status, trashed, title, notes, deadline, start, startDate, startBucket, reminderTime, area, project, heading FROM main.TMTask'


def _matches(row, item, kind):
    from .native_observer import things_date
    return (row['type'] == kind and row['status'] == 0 and row['trashed'] == 0 and row['title'] == item['title']
            and (row['notes'] or '') == item.get('notes', '')
            and things_date(row['deadline']) == item.get('deadline')
            and ('when' not in item or start_ok(row, item['when'])))


def tag_ids(db, names):
    """The uuids of existing tags by exact name; Things' link would silently drop an unknown one."""
    by_name = {}
    for uuid, (title, _) in db.tags().items():
        by_name.setdefault(title, []).append(uuid)
    if any(len(by_name.get(name, ())) != 1 for name in names):
        raise BridgeError('TAG_UNAVAILABLE', 'Every tag must already exist, once, with that exact name. Create it first with things_create_tag.')
    return {by_name[name][0] for name in names}


def tags_ok(db, uuid, item):
    """Exactly the requested tags; a request without tags asks for none, so nothing is read."""
    return 'tags' not in item or db.item_tags(uuid) == tag_ids(db, item['tags'])


def check_outline_targets(db, request):
    """Before dispatch: tags and area exist and no open project already has this exact title."""
    tagged = [item['tags'] for item in (request['project'], *request['items']) if item.get('tags')]
    if tagged:
        tag_ids(db, {name for tags in tagged for name in tags})
    if request['area_id'] is not None and db.area(request['area_id']) is None:
        raise BridgeError('NOT_FOUND', 'No area exists with that stable ID.')
    clash = db.db.execute('SELECT COUNT(*) FROM main.TMTask WHERE type = 1 AND trashed = 0 AND status = 0 AND title = ?',
                          (request['project']['title'],)).fetchone()[0]
    if clash:
        raise BridgeError('PROJECT_NAME_EXISTS', 'An open project already has this exact title.')


def verify_outline(db, project_id, request):
    """The project, its headings in order, and the tasks under each, exactly and nothing more."""
    project = db.db.execute(ROW + ' WHERE uuid = ?', (project_id,)).fetchone()
    if project is None or not _matches(project, request['project'], 1) or not tags_ok(db, project_id, request['project']) or project['area'] != request['area_id'] or project['project'] is not None:
        return False
    headings = db.db.execute(ROW + ' WHERE type = 2 AND project = ? AND trashed = 0 ORDER BY "index", uuid', (project_id,)).fetchall()
    tasks = db.db.execute(ROW + ' WHERE type = 0 AND trashed = 0 AND (project = ? OR heading IN '
                          '(SELECT uuid FROM main.TMTask WHERE type = 2 AND project = ?)) ORDER BY "index", uuid',
                          (project_id, project_id)).fetchall()
    expected_groups, current = {None: []}, None
    for item in request['items']:
        if item['type'] == 'heading':
            current = item['title']
            expected_groups[current] = []
        else:
            expected_groups[current].append(item)
    if [h['title'] for h in headings] != [t for t in expected_groups if t is not None]:
        return False
    if any(h['status'] != 0 for h in headings):
        return False
    by_heading = {h['uuid']: h['title'] for h in headings}
    actual_groups = {title: [] for title in expected_groups}
    for row in tasks:
        if row['heading'] is None:
            if row['project'] != project_id:
                return False
            actual_groups[None].append(row)
        elif row['heading'] in by_heading:
            actual_groups[by_heading[row['heading']]].append(row)
        else:
            return False
    for title, expected in expected_groups.items():
        if not _same_tasks(db, actual_groups[title], expected):
            return False
    return True


def _same_tasks(db, actual, expected):
    """Things lists scheduled and Someday tasks apart from the rest, numbered separately, so only
    the other tasks have a comparable order; the later ones must each be there exactly once."""
    def same(row, item):
        return _matches(row, item, 0) and checklist_ok(db, row['uuid'], item) and tags_ok(db, row['uuid'], item)

    def is_later(item):
        when = item.get('when') and split_start(item['when'])[0]
        return when == 'someday' or (when is not None and when not in TASK_STARTS and when > date.today().isoformat())
    current, wanted = [row for row in actual if row['start'] != 2], [item for item in expected if not is_later(item)]
    if len(current) != len(wanted) or not all(same(row, item) for row, item in zip(current, wanted)):
        return False
    later = [row for row in actual if row['start'] == 2]
    for item in filter(is_later, expected):
        match = next((row for row in later if same(row, item)), None)
        if match is None:
            return False
        later.remove(match)
    return not later


def verify_started_task(db, task_id, fields, destination, heading_id=None):
    row = db.db.execute(ROW + ' WHERE uuid = ?', (task_id,)).fetchone()
    if row is None or row['type'] != 0 or row['trashed'] != 0 or row['heading'] != heading_id or not checklist_ok(db, task_id, fields):
        return False
    kind = destination['kind']
    if 'when' in fields:
        if not start_ok(row, fields['when']):
            return False
    elif row['startDate'] is not None or (kind == 'builtin' and row['start'] != 0):
        return False
    if heading_id is not None:
        # Things links such a task to its heading only; the heading holds the project.
        return kind == 'project' and row['project'] in (None, destination['id']) and row['area'] is None
    return ((kind == 'builtin' and row['project'] is None and row['area'] is None)
            or (kind == 'project' and row['project'] == destination['id'])
            or (kind == 'area' and row['area'] == destination['id'] and row['project'] is None))
