"""Edits of existing items that Things' scripting cannot do, through its links and the person's token.

Three general operations stand behind `things_change`: change one part of an item (its start, its
checklist or its place), copy an item, and move an item to one end of its list by a step out and back. Each is one dispatch, never retried. The item is then read
back from the local store: the asked part must be right and everything else must be as it was.
"""
from dataclasses import dataclass, field
from datetime import date
import json
from time import sleep
from urllib.parse import quote, urlencode

from . import json_creation as jc, link_token, validation as v
from .errors import BridgeError
from .url_creation import AddAttempt, CallbackAddress

EDIT, COPY, ORDER = 'link_edit', 'link_copy', 'link_order'
TOOLS = (EDIT, COPY, ORDER)
STATUS = {'open': 0, 'canceled': 2, 'completed': 3}
KINDS = {'task': 0, 'project': 1}
COMMANDS = ('update', 'update-project', 'json')
MAX_CHECKLIST = 100
READS, PAUSE = 12, 0.25  # Things saves a moment after it confirms


@dataclass(frozen=True)
class PreparedLink:
    data_json: str = field(repr=False)  # holds the token, like the URL
    callbacks: CallbackAddress = field(repr=False)
    url: str = field(repr=False)


def prepare_link(data, callbacks):
    if data['command'] not in COMMANDS or not isinstance(callbacks, CallbackAddress):
        v.invalid('This link is not one the bridge sends.')
    parameters = {**data['parameters'], **{'x-' + event: callbacks.url(event) for event in ('success', 'error', 'cancel')}}
    return PreparedLink(json.dumps(data), callbacks,
                        f"things:///{data['command']}?" + urlencode(parameters, quote_via=quote, safe=''))


class LinkAttempt(AddAttempt):
    def _validate_prepared(self, prepared):
        if not isinstance(prepared, PreparedLink) or prepare_link(json.loads(prepared.data_json), prepared.callbacks).url != prepared.url:
            v.invalid('Prepared URL differs from the validated request.')

    def _require_support(self):
        pass


class LinkTransport(jc.JSONTransport):
    attempt_class = LinkAttempt
    prepare = staticmethod(prepare_link)


def send(service, command, parameters, capability, check):
    """One link. Returns None once Things confirms it, or the error to raise if it was sent but never confirmed.

    Confirmations travel through the default browser and can get lost, so callers read the item itself:
    only what is stored decides whether the change is done.
    """
    config = getattr(service.adapter, 'callback_config', None)
    transport = LinkTransport(service.policy, receiver_factory=config.receiver if config else None)
    data = {'command': command, 'parameters': {'auth-token': link_token.read(), **parameters}}
    try:
        transport.create(data, capability, check)
    except BridgeError as error:
        if error.verification_code == 'CALLBACK_ID_INVALID':
            return None  # confirmed, only without a single ID
        if error.outcome in ('unknown', 'accepted_unverified'):
            return BridgeError('WRITE_UNCERTAIN', 'Things did not confirm this change, so it may or may not have happened. '
                               'Look at the item before trying again. If this keeps happening, the saved Things token may be wrong.',
                               outcome='unknown')
        raise
    return None


def new_checklist(current, fields):
    """The full checklist after an edit. Plain titles keep the state of the item they name."""
    left = [dict(item) for item in current]

    def entry(value):
        if isinstance(value, str):
            match = next((item for item in left if item['title'] == value), None)
            if match is not None:
                left.remove(match)
            return {'title': value, 'status': match['status'] if match else 'open'}
        return {'title': value['title'], 'status': value.get('status', 'open')}
    if 'checklist' in fields:
        result = [entry(value) for value in fields['checklist'] or ()]
    else:
        result = [dict(item) for item in current]
        for edit in fields.get('edit_checklist', ()):
            found = [item for item in result if item['title'] == edit['item']]
            if len(found) != 1:
                raise BridgeError('CHECKLIST_ITEM_NOT_FOUND' if not found else 'CHECKLIST_ITEM_AMBIGUOUS',
                                  'edit_checklist names ' + ('an item that is not in this checklist. Give its exact title.' if not found else
                                                             'a title that this checklist has more than once. Give the whole list in "checklist".'))
            if edit.get('remove'):
                result = [item for item in result if item is not found[0]]
            else:
                found[0].update({key: edit[key] for key in ('title', 'status') if key in edit})
        left = []
        result += [entry(value) for value in fields.get('add_checklist', ())]
    if len(result) > MAX_CHECKLIST:
        raise BridgeError('INVALID_INPUT', f'A checklist has at most {MAX_CHECKLIST} items.')
    if result:
        v.checklist([item['title'] for item in result])
    return result


def validate(tool, arguments):
    """Shape checks before anything is read; the same rules as when creating."""
    v.task_id(arguments['id'])
    if tool == EDIT and 'when' in arguments['fields']:
        v.creation_when(arguments['fields']['when'])


def capability(tool, arguments):
    if tool == COPY:
        return 'create_projects' if arguments['kind'] == 'project' else 'create_tasks'
    project = arguments['kind'] == 'project'
    part = 'when' if tool == ORDER else next(iter(arguments['fields']))
    return {'when': 'edit_projects' if project else 'schedule_tasks', 'checklist': 'edit_tasks', 'in': 'move_tasks'}[part]


def _reminder(row, when):
    """A new day keeps an old reminder only when it lies ahead; every list drops it."""
    base, time = jc.split_start(when)
    if time is None and base not in jc.TASK_STARTS and base > date.today().isoformat():
        return row['reminderTime']
    return jc.reminder_value(time)


def _start(row, when):
    """The stored start fields Things should have afterwards."""
    from .find import packed_date
    base, _ = jc.split_start(when)
    today = date.today().isoformat()
    day = {'today': today, 'evening': today, 'anytime': None, 'someday': None}.get(base, base)
    return {'start': 2 if base == 'someday' or (day and day > today) else 1, 'startDate': packed_date(day) if day else None,
            'startBucket': int(base == 'evening'), 'reminderTime': _reminder(row, when)}


def _state(db, id):
    row = db.db.execute(jc.ROW + ' WHERE uuid = ?', (id,)).fetchone()
    if row is None:
        raise BridgeError('NOT_FOUND', 'No task or project exists with that stable ID.')
    marks = db.task(id)
    if row['trashed'] or db.trash_state(id)[0] != 'not_trashed':
        raise BridgeError('IN_TRASH', 'This item is in the Trash, or its project is.')
    if row['type'] not in KINDS.values():
        raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Only tasks and projects can be changed this way.')
    if not db.changeable(marks):
        raise BridgeError('RECURRENCE_UNSAFE', 'This is a repeating schedule, or was left by one that was stopped. Change it in Things.')
    state = {**dict(row), 'notes': row['notes'] or '', 'tags': sorted(db.item_tags(id)), 'checklist': [],
             'schedule': db.schedule(marks)}
    if row['type'] == 0:
        state['checklist'] = [(item['title'], item['status']) for item in db.checklist(id)]
    return state


def _place(db, target):
    """The stored place fields for a project, area or heading that can take a task."""
    if db.area(target) is not None:
        return {'project': None, 'heading': None, 'area': target}
    row = db.task(target)
    if row is None:
        raise BridgeError('NOT_FOUND', 'No project, area or heading exists with that stable ID.')
    project = row['project'] if row['type'] == 2 else target
    holder = db.task(project) if project is not None else None
    if (row['type'] not in (1, 2) or row['status'] != 0 or holder is None or holder['status'] != 0
            or db.trash_state(target)[0] != 'not_trashed' or not db.ordinary_markers(holder)):
        raise BridgeError('DESTINATION_INELIGIBLE', 'The destination must be open, outside the Trash and not repeating.')
    if row['type'] == 2:
        return {'project': None, 'heading': target, 'area': None, 'of': project}
    return {'project': target, 'heading': None, 'area': None}


def _expected(db, before, fields):
    """(stored state afterwards, the link attributes that ask for it)."""
    after = dict(before)
    if 'when' in fields:
        jc.future_start(fields['when'])
        after.update(_start(before, fields['when']))
        when = fields['when']
        return after, {'when': date.today().isoformat() + when[5:] if when.startswith('today@') else when}
    if 'checklist' in fields:
        items = [(item['title'], STATUS[item['status']]) for item in fields['checklist']]
        after['checklist'] = items
        extends = bool(before['checklist']) and items[:len(before['checklist'])] == before['checklist']
        sent = items[len(before['checklist']):] if extends else items
        return after, {'append-checklist-items' if extends else 'checklist-items': [
            {'type': 'checklist-item', 'attributes': {'title': title, 'completed': status == 3, 'canceled': status == 2}}
            for title, status in sent]}
    place = _place(db, fields['in'])
    project = place.pop('of', None)
    after.update(place)
    if after['start'] == 0:
        after['start'] = 1
    return after, {'list-id': project, 'heading-id': fields['in']} if project else {'list-id': fields['in']}


def _settled(observer, done):
    """done(db) once it is true, reading a few times; None if it never is."""
    for attempt in range(READS):
        with observer.snapshot() as db:
            found = done(db)
        if found:
            return found
        if attempt < READS - 1:
            sleep(PAUSE)
    return None


def edit(service, id, kind, fields, execution):
    observer = service._native()

    def look():
        with observer.snapshot() as db:
            before = _state(db, id)
            if before['type'] != KINDS[kind]:
                raise BridgeError('ITEM_KIND_UNSUPPORTED', 'The item is no longer of that type.')
            if before['status'] != 0 and 'checklist' not in fields:
                raise BridgeError('TASK_STATE_INELIGIBLE', 'The item is not open. Reopen it first.')
            return before, *_expected(db, before, fields)
    before, after, attributes = look()
    if execution != 'execute':
        return {'outcome': 'preview', 'execution_blockers': []}
    service.policy.require(execution)
    if after != before:
        def check():
            if look()[0] != before:
                raise BridgeError('TASK_STATE_CHANGED', 'The item changed in Things just now. Read it again.')
        data = [{'type': 'project' if kind == 'project' else 'to-do', 'operation': 'update', 'id': id, 'attributes': attributes}]
        unconfirmed = send(service, 'json', {'data': json.dumps(data, ensure_ascii=False)}, capability(EDIT, {'fields': fields, 'kind': kind}), check)

        def same(db):
            now = _state(db, id)
            # Things may also store the project next to the heading.
            if now['heading'] is not None and now['heading'] == after['heading']:
                now['project'] = after['project']
            return now == after
        if not _settled(observer, same):
            raise unconfirmed or BridgeError('WRITE_UNVERIFIED', 'Things accepted the change, but the item does not look exactly as asked. '
                              'Look at it before trying again.', outcome='accepted_unverified', affected_id=id)
    return {'outcome': 'verified', 'id': id}


def order(service, id, kind, place, half, execution):
    """Half of a move to one end of a list. Things offers no way to set a position, but an item that comes
    back from This Evening is first in Today, and a task that comes back from Someday is last in its project.
    """
    from .find import Library
    observer, today, out = service._native(), place == 'today', half == 'out'

    def look():
        with observer.snapshot() as db:
            before = _state(db, id)
            if out:
                ready = id in [r['uuid'] for r in Library(db).order(place)] and (today or before['startDate'] is None)
            else:
                ready = before['status'] == 0 and (before['startBucket'] == 1 if today else before['start'] == 2 and before['startDate'] is None)
        if before['type'] != KINDS[kind] or not ready:
            raise BridgeError('TASK_STATE_CHANGED', 'The item is no longer where it was in this list. Read the list again.')
        return before
    before = look()
    if execution != 'execute':
        return {'outcome': 'preview', 'execution_blockers': []}
    service.policy.require(execution)
    packed = before['reminderTime']
    clock = '' if packed is None or not today else f'@{packed >> 26:02d}:{packed >> 20 & 63:02d}'
    when = (('evening' if out else 'today') if today else ('someday' if out else 'anytime')) + clock
    after = {**before, **_start(before, when)}

    def check():
        if look() != before:
            raise BridgeError('TASK_STATE_CHANGED', 'The item changed in Things just now. Read it again.')

    def landed(db):
        if _state(db, id) != after:
            return False
        if out:
            return True
        found = Library(db).order(place)
        return bool(found) and found[0 if today else -1]['uuid'] == id
    data = [{'type': 'project' if kind == 'project' else 'to-do', 'operation': 'update', 'id': id,
             'attributes': {'when': date.today().isoformat() + clock if when.startswith('today@') else when}}]
    unconfirmed = send(service, 'json', {'data': json.dumps(data)}, capability(ORDER, {'kind': kind}), check)
    if not _settled(observer, landed):
        raise unconfirmed or BridgeError('WRITE_UNVERIFIED', 'Things accepted the move, but the item is not where it should be. '
                                         'Look at the list before trying again.', outcome='accepted_unverified', affected_id=id)
    return {'outcome': 'verified', 'id': id}


def _picture(db, id):
    """Everything a copy must share with its original: place, content and all it holds, without IDs."""
    def one(row):
        content = {key: row[key] for key in ('type', 'status', 'title', 'deadline', 'start', 'startDate', 'startBucket', 'reminderTime')}
        checklist = [(item['title'], item['status']) for item in db.checklist(row['uuid'])] if row['type'] == 0 else []
        return json.dumps([content, row['notes'] or '', sorted(db.item_tags(row['uuid'])), checklist], sort_keys=True)
    top = db.db.execute(jc.ROW + ' WHERE uuid = ?', (id,)).fetchone()
    if top is None or top['trashed']:
        return None
    inside = []
    if top['type'] == 1:
        rows = db.db.execute(jc.ROW + ' WHERE trashed = 0 AND (project = ? OR heading IN (SELECT uuid FROM main.TMTask '
                             'WHERE type = 2 AND project = ?))', (id, id)).fetchall()
        headings = {row['uuid']: row['title'] for row in rows if row['type'] == 2}
        inside = sorted((headings.get(row['heading']) or '', one(row)) for row in rows)
    return one(top), top['area'], top['project'], top['heading'], inside


def copy(service, id, kind, execution):
    observer = service._native()

    def look(db):
        state = _state(db, id)
        if state['type'] != KINDS[kind]:
            raise BridgeError('ITEM_KIND_UNSUPPORTED', 'The item is no longer of that type.')
        if state['schedule'] is not None:
            raise BridgeError('RECURRENCE_UNSAFE', 'Things does not copy repeating tasks this way. Copy it in Things.')
        if kind == 'project' and db.project_contents(id)['repeating']:
            raise BridgeError('RECURRENCE_UNSAFE', 'This project contains repeating tasks, which Things does not copy. Copy it in Things.')
        return _picture(db, id)

    def known(db):
        return {row['uuid'] for row in db.db.execute('SELECT uuid FROM main.TMTask WHERE type = ?', (KINDS[kind],))}
    with observer.snapshot() as db:
        picture, before = look(db), known(db)
    if execution != 'execute':
        return {'outcome': 'preview', 'execution_blockers': []}
    service.policy.require(execution)

    def check():
        with observer.snapshot() as db:
            if look(db) != picture:
                raise BridgeError('TASK_STATE_CHANGED', 'The item changed in Things just now. Read it again.')
    unconfirmed = send(service, 'update-project' if kind == 'project' else 'update', {'id': id, 'duplicate': 'true'},
                       capability(COPY, {'kind': kind}), check)
    found = _settled(observer, lambda db: [new for new in known(db) - before if _picture(db, new) == picture])
    if not found or len(found) != 1:
        raise unconfirmed or BridgeError('WRITE_UNVERIFIED', 'Things accepted the copy, but one exact copy could not be found. '
                          'Look in Things before trying again.', outcome='accepted_unverified')
    return {'outcome': 'verified', 'id': found[0]}


def run(service, tool, arguments):
    """The same (body, failed) as the other tools give."""
    from .errors import unexpected_error
    try:
        validate(tool, arguments)
        with service._writes:
            return {EDIT: edit, COPY: copy, ORDER: order}[tool](service, **arguments), False
    except BridgeError as error:
        return {'error': error.public()}, True
    except Exception:
        return {'error': unexpected_error().public()}, True
