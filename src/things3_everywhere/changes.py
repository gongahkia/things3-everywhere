"""One step format for every supported change, compiled to the verified single-purpose tools.

A step says what to do (create, update, copy, delete, restore, reorder), to which item, with which fields
and where. Nothing here writes to Things: each compiled call goes through `dispatch`, so its
own live checks, permission check and read-back still decide. A later step can name an item
an earlier one creates ("ref": "trip", then "$trip"); only the ID that Things returned and
the bridge verified is ever filled in.
"""

from datetime import date
import hashlib
import json
import re

from . import link_edits, link_token, validation as v
from .errors import BridgeError
from .find import COLUMNS, Library
from .permissions import Permit, SessionPolicy, mutation_capability
from .tools import dispatch, validate_call


ACTIONS = ('create', 'update', 'copy', 'delete', 'restore', 'reorder')
MAX_STEPS = 25
MAX_ITEMS = 100
MAX_DATES = 60
MAX_CALLS = 200
RUN_SECONDS = 600
FIELDS = ('title', 'notes', 'tags', 'deadline', 'when', 'status', 'checklist')
CHECKLIST_EDITS = ('add_checklist', 'edit_checklist')
PARTIAL = ('append_notes', 'add_tags', 'remove_tags', *CHECKLIST_EDITS)
REPEATS = 'it repeats, or is left over from an item that did, so it can only be changed in Things'
THIS_TIME = ' (this copy only; it keeps repeating)'
BLOCKED = {'RECURRENCE_UNSAFE': REPEATS, 'TAG_NAME_EXISTS': 'a tag with that name already exists',
           'DESTINATION_INELIGIBLE': 'the destination must be open, and only a task that is in a project, not under a heading and without '
                                     'a start date can go to the Inbox',
           'TASK_STATE_INELIGIBLE': 'it is not open, or already has that status; reopen it first',
           'PROJECT_STATE_INELIGIBLE': 'it is not open, or already has that status; reopen it first'}
REF = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,39}')
PLACEHOLDER = 'created-by-an-earlier-step'
# blockers that only say "not approved yet"; approval is what applying adds.
PERMISSION_BLOCKERS = frozenset({'READ_ONLY', 'APPROVAL_REQUIRED', 'APPROVAL_UNAVAILABLE', 'PERMISSION_SCOPE',
                                 'PERMISSION_EXPIRED', 'PERMISSION_REVOKED'})


class Call:
    """One dispatch of an existing tool. `later`: it can only be checked live once earlier steps ran."""

    def __init__(self, tool, arguments, later=False, amend=None):
        self.tool, self.arguments, self.later = tool, arguments, later
        self.amend = amend  # partial edit, worked out again from Things' current value just before writing
        self.capability = None


def is_change(steps):
    return isinstance(steps, list) and any(isinstance(step, dict) and 'action' in step for step in steps)


def _slots(arguments):
    """The only places that hold item IDs; a "$name" in a title or note stays plain text."""
    fields = arguments.get('fields') if isinstance(arguments.get('fields'), dict) else {}
    for holder, keys in ((arguments, ('id', 'heading_id', 'area_id', 'place')), (fields, ('project_id', 'area_id', 'parent_id', 'in')),
                         (arguments.get('destination') or {}, ('id',))):
        for key in keys:
            if isinstance(holder.get(key), str) and holder[key].startswith('$'):
                yield holder, key


def filled(arguments, ids):
    """A copy with every reference replaced by the ID from `ids`."""
    arguments = json.loads(json.dumps(arguments))
    for holder, key in _slots(arguments):
        holder[key] = ids(holder[key][1:])
    return arguments


def _day(value):
    """'Thu 24 Dec 2026', with ' at 14:00' for a reminder; a list name as Things writes it."""
    base, _, time = value.partition('@')
    names = {'today': 'Today', 'evening': 'This Evening', 'anytime': 'Anytime', 'someday': 'Someday'}
    if base not in names:
        day = date.fromisoformat(base)
        base = f'{day:%a} {day.day} {day:%b} {day.year}'
    return names.get(base, base) + (f', reminder at {time}' if time else '')


def _iso(value):
    try:
        return v.iso_date(value)
    except BridgeError:
        return None


def _packed(value):
    day = date.fromisoformat(value)
    return day.year << 16 | day.month << 12 | day.day << 7


def _short(text):
    text = ' '.join(str(text).split())
    return text if len(text) <= 60 else text[:59] + '…'


def _details(fields):
    parts = []
    if fields.get('when'):
        base = fields['when'].partition('@')[0]
        parts.append(('in ' if base in ('today', 'evening', 'anytime', 'someday') else 'starts ') + _day(fields['when']))
    if fields.get('deadline'):
        parts.append('deadline ' + _day(fields['deadline']))
    if fields.get('tags'):
        parts.append('tags ' + ', '.join(fields['tags']))
    if fields.get('checklist'):
        parts.append('checklist: ' + ', '.join(map(_short, fields['checklist'])))
    if fields.get('notes'):
        parts.append('with notes')
    return f" ({'; '.join(parts)})" if parts else ''


def _packed_time(time):
    from .json_creation import reminder_value
    return reminder_value(time)


def _clock(record):
    packed = record.get('reminderTime')
    return None if packed is None else f'{packed >> 26:02d}:{packed >> 20 & 63:02d}'


def _reminder_after(record, when, today):
    """The reminder time a new start leaves: a day ahead keeps the old one, anything else drops it."""
    base, _, time = when.partition('@')
    return time or (_clock(record) if base[:1].isdigit() and base > today else None)


MARKS = {'open': '☐ ', 'completed': '☑ ', 'canceled': '☒ '}


def _checklist_words(old, new, edits):
    if 'checklist' in edits:
        if not new:
            return 'clear the checklist'
        kept = [item['title'] for item in new]
        gone = [_short(item['title']) for item in old if item['title'] not in kept]
        return ('replace' if old else 'set') + ' checklist: ' + ', '.join(MARKS[item['status']] + _short(item['title']) for item in new) + (
            f' (takes out {", ".join(gone)})' if gone else '')
    words = []
    for edit in edits.get('edit_checklist', ()):
        name = f'checklist item "{_short(edit["item"])}"'
        if edit.get('remove'):
            words.append('remove ' + name)
            continue
        if 'status' in edit:
            words.append({'open': 'untick ', 'completed': 'tick ', 'canceled': 'cancel '}[edit['status']] + name)
        if 'title' in edit:
            words.append(f'rename {name} to "{_short(edit["title"])}"')
    added = [entry if isinstance(entry, str) else MARKS[entry.get('status', 'open')] + entry['title'] for entry in edits.get('add_checklist', ())]
    if added:
        words.append('add to checklist: ' + ', '.join(map(_short, added)))
    return ', '.join(words)


def _run(service, tool, arguments):
    """One preview or write: through Things' links for what scripting cannot do, else one of the older tools."""
    return link_edits.run(service, tool, arguments) if tool in link_edits.TOOLS else dispatch(service, tool, arguments)


def _words(title):
    return ''.join(c if c.isalnum() else ' ' for c in (title or '').casefold().replace("'", '').replace('\u2019', '')).split()


def _alike(a, b):
    """'same' for one name written differently, 'similar' when all of one (two words or more) is in the other."""
    a, b = _words(a), _words(b)
    if a == b:
        return 'same' if a else None
    small, large = sorted((set(a), set(b)), key=len)
    return 'similar' if len(small) > 1 and small <= large else None


def _fail(index, message, code='INVALID_INPUT'):
    raise BridgeError(code, f'Step {index}: {message}')


def amended(library, id, amend):
    """The full new value for a partial edit, from the item's current one."""
    if 'checklist' in amend:
        return {'checklist': link_edits.new_checklist(library.checklist(id), amend['checklist'])}
    if 'append_notes' in amend:
        old = library.notes([id]).get(id, '')
        return {'notes': old + ('\n' if old and not old.endswith('\n') else '') + amend['append_notes']}
    record = library.record(id)
    old = library.tag_names(record) if record else []
    removed = amend.get('remove_tags', ())
    return {'tags': [t for t in old if t not in removed] + [t for t in amend.get('add_tags', ()) if t not in old]}


class Compiler:
    """Checks steps in order against a private copy of the library that each step then changes,
    so a later step's description already counts what the earlier ones did."""

    def __init__(self, library, snapshot):
        self.library, self.snapshot = library, snapshot
        self.refs = set()
        self.touched = set()  # IDs an earlier step changes, so a check against today's state could mislead
        self.new_tags = set()
        self.originals = {}  # copy -> what it was made from
        self.series = None  # inside on_dates: tasks this same step made on other dates

    def item(self, index, target):
        """(type, title, is_new) of an existing ID or an earlier step's reference."""
        if not isinstance(target, str) or not target:
            _fail(index, 'give an item ID, or "$name" for something an earlier step creates.')
        if target.startswith('$'):
            if target[1:] not in self.refs:
                _fail(index, f'no earlier step has "ref": "{target[1:][:40]}".')
        elif self.library.record(v.task_id(target)) is None:
            _fail(index, 'nothing in Things has that ID. Names do not work here; look the item up with things_find.', 'ITEM_NOT_FOUND')
        record = self.library.record(target)
        return record['kind'], record['title'] or '', target.startswith('$')

    def usable(self, index, record, restoring=False):
        if record['kind'] not in ('task', 'project', 'heading'):
            return
        if record['has_rule']:
            copies = [item['uuid'] for item in self.library.items.values() if item['rt1_repeatingTemplate'] == record['uuid']
                      and item['status'] == 0 and not self.library.trashed(item)]
            _fail(index, 'this is a repeating schedule, which can only be changed in Things. ' + (
                f'To complete or change it for this time only, use its open copy: {", ".join(copies[:5])}.' if copies else
                'It has no open copy to complete or change right now.'), 'RECURRENCE_UNSAFE')
        if self.library.hidden(record):
            _fail(index, 'its project is in the Trash; restore the project first.', 'IN_TRASH')
        if self.library.trashed(record) != restoring:
            _fail(index, 'it is not in the Trash.' if restoring else 'it is in the Trash; restore it first.',
                  'INVALID_INPUT' if restoring else 'IN_TRASH')

    def tag_names(self, index, names):
        known = {tag['title'] for tag in self.library.tags.values()}
        for name in names if isinstance(names, list) else ():
            if name not in known:
                near = next((t for t in known if isinstance(name, str) and t.casefold() == name.casefold()), None)
                _fail(index, 'one of these tags does not exist' + (f'; there is "{near}".' if near else
                      '. Create it in an earlier step, or use an existing one.'), 'TAG_NOT_FOUND')

    def not_past(self, index, when):
        if isinstance(when, str):
            from .json_creation import future_start
            try:
                future_start(when)
            except BridgeError as error:
                _fail(index, error.message)

    def set_place(self, record, step):
        place = self.library.record(step['in']) if step['in'] not in (None, 'inbox') else None
        for kind in ('project', 'heading', 'area'):
            record[kind] = place['uuid'] if place is not None and place['kind'] == kind else None
        if record['kind'] == 'tag':
            record['parent'] = place['uuid']
        elif step['in'] == 'inbox':
            record.update(start=0, startDate=None)
        elif record.get('start') == 0:
            record['start'] = 1

    def set_tags(self, id, names):
        self.library.links[id] = {uuid for uuid, tag in self.library.tags.items() if tag['title'] in names}

    def set_content(self, record, fields):
        """Copy new field values onto the private copy, so a later step describes them as the old ones."""
        if isinstance(fields.get('title'), str):
            record['title'] = fields['title']
        if 'notes' in fields:
            record['note_length'] = len(fields['notes'] or '')
        if 'deadline' in fields:
            record['deadline'] = _packed(fields['deadline']) if fields['deadline'] else None
        if fields.get('when'):
            base, _, time = fields['when'].partition('@')
            day = self.library.today if base in ('today', 'evening') else None if base in ('anytime', 'someday') else base
            record.update(startDate=_packed(day) if day else None, startBucket=int(base == 'evening'),
                          start=2 if base == 'someday' or (day and day > self.library.today) else 1, reminderTime=_packed_time(time or None))

    def now_in(self, record):
        """Where an item is, in words: its heading, project or area, else its list."""
        from .assistant import _quote
        parents = self.library.ancestors(record)
        if parents:
            words = f"{parents[0]['kind']} {_quote(parents[0]['title'] or '')}"
            return words + (f" in project {_quote(parents[1]['title'] or '')}" if parents[0]['kind'] == 'heading' and len(parents) > 1 else '')
        return 'Inbox' if record.get('start') == 0 else ''

    def twin(self, kind, title, own=()):
        """A note when something open already has this name, so a repeat is a choice and not an accident."""
        from .assistant import _quote
        similar = ''
        for record in self.library.items.values():
            if record['kind'] != kind or record['status'] != 0 or record['uuid'] in own:
                continue
            alike = _alike(record['title'], title)
            if alike and not self.library.trashed(record) and not self.library.hidden(record):
                where = self.now_in(record)
                where = f' in {where}]' if where else ']'
                if alike == 'same':
                    return f' [an open {kind} with this name already exists{where}'
                similar = similar or f' [there is already an open {kind} {_quote(record["title"])}{where}'
        return similar

    def place(self, index, step):
        """(type, title, is_new) of "in"; ('inbox', ...) or (None, ...) for "inbox" and null."""
        target = step['in']
        if target is None:
            return None, '', False
        if target == 'inbox':
            return 'inbox', 'Inbox', False
        found = self.item(index, target)
        self.usable(index, self.library.record(target))
        return found

    def step(self, index, step, key=None):
        if type(step) is not dict or step.get('action') not in ACTIONS:
            _fail(index, f'"action" is one of {", ".join(ACTIONS)}.')
        action = step['action']
        if action == 'reorder':
            return self.reorder(index, step)
        if 'ids' in step:
            return self.each(index, step)
        if 'dates' in step:
            return self.on_dates(index, step)
        allowed = {'create': {'type', 'fields', 'in', 'ref', 'items'}, 'update': {'id', 'ids', 'fields', 'in'},
                   'copy': {'id', 'ref', 'fields', 'in'}}.get(action, {'id', 'ids'})
        if set(step) - allowed - {'action'}:
            _fail(index, f'{action} takes only {", ".join(sorted(allowed))}.')
        fields = step.get('fields', {})
        options = FIELDS + (PARTIAL if action in ('update', 'copy') else ())
        if type(fields) is not dict or set(fields) - set(options):
            _fail(index, f'fields may hold {", ".join(options)}.', 'UNSUPPORTED_FIELD')
        for name in ('tags', 'add_tags', 'remove_tags'):
            self.tag_names(index, fields.get(name))
        self.not_past(index, fields.get('when'))
        if action == 'create':
            calls, summary = self.create(index, step, dict(fields), key or str(index))
        else:
            kind, title, new = self.item(index, step.get('id'))
            self.usable(index, self.library.record(step['id']), restoring=action == 'restore')
            if action == 'copy':
                calls, summary = self.copy(index, step, dict(fields), kind, title, key or str(index))
            elif action == 'update':
                calls, summary = self.update(index, step, dict(fields), kind, title)
            else:
                if kind not in ('task', 'project'):
                    _fail(index, f'{action} works on tasks and projects; remove areas, tags and headings in Things.',
                          'UNSUPPORTED_OPERATION')
                calls = [Call(f'things_{action}_{kind}', {'id': step['id']})]
                summary = self.removal(action, kind, title, step['id'])
                self.library.record(step['id'])['trashed'] = int(action == 'delete')
            if calls and action != 'copy' and self.library.record(step['id']).get('rt1_repeatingTemplate'):
                summary += THIS_TIME
            for call in calls:
                call.later = call.later or new or step['id'] in self.touched
            if action != 'copy':
                self.touched.add(step['id'])
        names = {str(tag) for key in ('tags', 'add_tags', 'remove_tags') if isinstance(fields.get(key), list) for tag in fields[key]}
        names |= {str(tag) for item in step.get('items', ()) for tag in item.get('tags', ())}
        for call in calls:
            call.later = call.later or bool(names & self.new_tags) or any(True for _ in _slots(call.arguments))
        if action != 'create' and kind == 'tag' and 'title' in fields:
            self.new_tags.add(fields['title'])
        for call in calls:
            arguments = filled(call.arguments, lambda name: PLACEHOLDER)
            linked = call.tool in link_edits.TOOLS
            try:
                (link_edits.validate if linked else validate_call)(call.tool, arguments)
            except BridgeError as error:
                _fail(index, error.message, error.code)
            call.capability = (link_edits.capability if linked else mutation_capability)(call.tool, arguments)
        return [{'step': index, 'summary': summary, 'calls': calls, 'ref': step.get('ref'), 'id': step.get('id')}]

    def on_dates(self, index, step):
        """One separate task per date: the closest thing to a repeating task Things lets others create."""
        dates, fields = step['dates'], step.get('fields')
        if step['action'] != 'create' or step.get('type') != 'task' or 'ref' in step or type(fields) is not dict or 'when' in fields:
            _fail(index, '"dates" is for creating a task, in place of fields.when and without "ref".')
        if not isinstance(dates, list) or not 1 <= len(dates) <= MAX_DATES or not all(isinstance(d, str) for d in dates) or \
                len(set(dates)) != len(dates):
            _fail(index, f'"dates" is 1-{MAX_DATES} different dates.')
        shared = {key: value for key, value in step.items() if key != 'dates'}
        entries, self.series = [], set()
        for number, day in enumerate(dates):
            entries += self.step(index, {**shared, 'fields': {**fields, 'when': day}}, f'{index}-{number}')
        self.series = None
        for entry, day in zip(entries, dates):
            entry['day'] = _day(day)
        return entries

    def each(self, index, step):
        ids = step['ids']
        if 'id' in step or step['action'] in ('create', 'copy') or not isinstance(ids, list) or not 1 <= len(ids) <= MAX_ITEMS:
            _fail(index, f'"ids" is 1-{MAX_ITEMS} IDs in place of "id", for update, delete or restore.')
        shared = {key: value for key, value in step.items() if key != 'ids'}
        return [entry for id in ids for entry in self.step(index, {**shared, 'id': id})]

    # reorder ------------------------------------------------------------------

    def reorder(self, index, step):
        """Put `ids` first in Today, a project or a heading, in that order, by moving as few items as possible."""
        from .assistant import _quote
        ids, place = step.get('ids'), step.get('in')
        if set(step) != {'action', 'ids', 'in'} or not isinstance(ids, list) or not 1 <= len(ids) <= MAX_ITEMS or len(set(map(str, ids))) != len(ids):
            _fail(index, f'reorder takes "ids" (1-{MAX_ITEMS} different items, first one first) and "in": "today", or a project or heading ID.')
        today = place == 'today'
        if not today:
            kind, _, _ = self.item(index, place)
            if kind not in ('project', 'heading'):
                _fail(index, 'only Today, a project or a heading can be put in order.', 'UNSUPPORTED_OPERATION')
            for holder in (self.library.record(place), *self.library.ancestors(self.library.record(place))):
                self.usable(index, holder)
                if holder.get('status'):
                    _fail(index, 'the project is not open.', 'DESTINATION_INELIGIBLE')
        for id in ids:
            self.item(index, id)
            self.usable(index, self.library.record(id))
        now = self.library.order(place)
        names = {record['uuid']: _quote(record['title'] or '') for record in now}
        for id in ids:
            if id not in names:
                record = self.library.record(id)
                evening = today and record.get('startBucket') and 'today' in self.library.lists(record)
                _fail(index, f"{_quote(record['title'] or '')} is " + (
                    'in This Evening, which keeps its own order. Move it to today in an earlier step.' if evening else
                    'not in Today.' if today else 'not an active task directly in that project or heading. Tasks for later always come after the others.'))
        current = [record['uuid'] for record in now]
        wanted = [*ids, *(id for id in current if id not in ids)]
        unsure = any(id.startswith('$') or id in self.touched for id in current)
        if unsure and not today:
            _fail(index, 'an earlier step changes tasks in there. Put them in order in a separate call afterwards.')
        # Things moves an item to the top of Today, or to the end of a project; whatever is already in order at the other end stays.
        ends = wanted[::-1] if today else wanted
        rank = {id: number for number, id in enumerate(current[::-1] if today else current)}
        kept = 1
        while kept < len(ends) and rank[ends[kept - 1]] < rank[ends[kept]]:
            kept += 1
        moved = ids[::-1] if unsure else ends[kept:]
        fixed = [id for id in moved if not today and self.library.record(id)['startDate'] is not None]
        if fixed:
            _fail(index, f'{names[fixed[0]]} has a start date and would have to move, which would also change its place in Today. '
                  'Put it in order in Things.', 'UNSUPPORTED_OPERATION')
        calls = []
        for id in moved:
            for half in ('out', 'back'):
                kind = self.library.record(id)['kind']
                call = Call(link_edits.ORDER, {'id': id, 'kind': kind, 'place': place, 'half': half}, later=unsure)
                call.capability = link_edits.capability(call.tool, call.arguments)
                calls.append(call)
        where = 'Today' if today else self.named_place(place)
        if len(ids) == 1:
            summary = f'Put {names[ids[0]]} first in {where}'
        else:
            summary = f'Put these first in {where}, in this order:' + ''.join(f'\n• {names[id]}' for id in ids)
        if not calls:
            summary += ' [already so]' if len(ids) == 1 else '\n[already so]'
        redated = [names[id] for id in moved if today and self.library.dates(self.library.record(id))['when'] != self.library.today]
        if redated:
            summary += f"{' ' if len(ids) == 1 else chr(10)}(start date becomes today: {', '.join(redated)})"
        for number, id in enumerate(moved, 1):
            record = self.library.record(id)
            if today:
                day = _packed(self.library.today)
                record.update(startDate=day, start=1, todayIndexReferenceDate=day, todayIndex=min(r['todayIndex'] or 0 for r in now) - 1)
            else:
                record['index'] = max(r['index'] or 0 for r in now) + 1
            self.touched.add(id)
        return [{'step': index, 'summary': summary, 'calls': calls, 'ref': None, 'id': None}]

    # create -------------------------------------------------------------------

    def create(self, index, step, fields, key):
        kind = step.get('type')
        if kind == 'heading':
            _fail(index, 'Things can only add headings while creating a project: use "items" on that project.',
                  'UNSUPPORTED_OPERATION')
        if kind not in ('task', 'project', 'area', 'tag'):
            _fail(index, '"type" is task, project, area or tag.')
        if not isinstance(fields.get('title'), str):
            _fail(index, f'a new {kind} needs fields.title.')
        if 'status' in fields:
            _fail(index, 'a new item is always open; complete it in a later step.', 'UNSUPPORTED_FIELD')
        if 'checklist' in fields and kind != 'task':
            _fail(index, 'only tasks have a checklist.', 'UNSUPPORTED_FIELD')
        # creation makes open checklist items; ones that start ticked are a second write.
        ticked, extra_when = None, None
        if isinstance(fields.get('checklist'), list) and any(isinstance(entry, dict) for entry in fields['checklist']):
            ticked = [entry if isinstance(entry, dict) else {'title': entry} for entry in fields['checklist']]
            fields['checklist'] = [entry['title'] for entry in ticked]
            ticked = ticked if any(entry.get('status', 'open') != 'open' for entry in ticked) else None
        if kind == 'project' and isinstance(fields.get('when'), str) and (fields['when'] == 'evening' or '@' in fields['when']):
            extra_when = fields['when']  # creation cannot set these on a project; an edit right after can.
        if 'items' in step and kind != 'project':
            _fail(index, 'only a project takes "items".')
        place, place_title, _ = self.place(index, step) if step.get('in') is not None else (None, '', False)
        where = {'project': ('area',), 'task': ('inbox', 'project', 'area', 'heading'), 'tag': ('tag',)}
        if place is not None and place not in where.get(kind, ()):
            _fail(index, f'a {kind} cannot be created in {place if place == "inbox" else "a " + place}.', 'UNSUPPORTED_OPERATION')
        if kind == 'tag' and any((t['title'] or '').casefold() == fields['title'].casefold() for t in self.library.tags.values()):
            _fail(index, 'a tag with that name already exists.', 'TAG_NAME_EXISTS')
        items = step.get('items', ())
        if any(type(item) is not dict for item in items):
            _fail(index, 'each of "items" is an object with type and title.')
        for item in items:
            self.tag_names(index, item.get('tags'))
            self.not_past(index, item.get('when'))
        target = step.get('in')
        fresh = '$new'
        if kind == 'task':
            if place == 'heading':
                calls = [Call('things_create_task_under_heading', {'heading_id': target, 'fields': fields})]
            else:
                arguments = {'fields': fields}
                if place is not None:
                    arguments['destination'] = ({'kind': 'builtin', 'id': 'Inbox'} if place == 'inbox'
                                                else {'kind': place, 'id': target})
                calls = [Call('things_create_task', arguments)]
        elif kind == 'project' and step.get('items'):
            calls = [Call('things_create_project_with_headings', {
                'fields': {k: fields[k] for k in fields if k != 'when' or not extra_when}, 'items': step['items'], **({'area_id': target} if place else {})})]
        elif kind == 'project':
            # one Things link sets all but these; the rest are separate verified edits of the new project.
            together = ('title',) if place else ('title', 'notes', 'tags', 'deadline')
            calls = [Call('things_create_project', {'fields': {k: fields[k] for k in fields if k in together},
                                                    **({'area_id': target} if place else {})})]
            calls += [Call('things_update_project', {'id': fresh, 'fields': {k: fields[k]}}, later=True)
                      for k in ('notes', 'tags', 'deadline', 'when') if k in fields and k not in together and not (k == 'when' and extra_when)]
        else:
            extra = {'area': ('tags',), 'tag': ()}[kind]
            if set(fields) - {'title', *extra}:
                _fail(index, f'a new {kind} takes only {", ".join(("title", *extra))}.', 'UNSUPPORTED_FIELD')
            calls = [Call('things_create_' + kind, {'fields': {'title': fields['title']}})]
            if fields.get('tags'):
                calls.append(Call('things_update_area', {'id': fresh, 'fields': {'tags': fields['tags']}}, later=True))
            if place == 'tag':
                calls.append(Call('things_update_tag', {'id': fresh, 'fields': {'parent_id': target}}, later=True))
        if ticked:
            calls.append(Call(link_edits.EDIT, {'id': fresh, 'kind': 'task', 'fields': {'checklist': [
                {'title': entry['title'], 'status': entry.get('status', 'open')} for entry in ticked]}}, later=True))
        if extra_when:
            calls.append(Call(link_edits.EDIT, {'id': fresh, 'kind': 'project', 'fields': {'when': extra_when}}, later=True))
        ref = self.named(index, step)
        twin = self.twin(kind, fields['title'], self.series or ()) if kind in ('task', 'project') else ''
        if kind == 'tag':
            self.new_tags.add(fields['title'])
        from .assistant import _count, _quote
        summary = f'Create {kind} {_quote(fields["title"])}'
        if place in ('project', 'area', 'heading', 'tag'):
            summary += f' {"under" if place in ("heading", "tag") else "in"} {place} {_quote(place_title)}'
            project = self.library.ancestors(self.library.record(target))[:1] if place == 'heading' else ()
            summary += f' in project {_quote(project[0]["title"] or "")}' if project else ''
        elif kind == 'task':
            summary += ', not in a project or area' if fields.get('when') else ' in Inbox'
        if items:
            headings = sum(i.get('type') == 'heading' for i in items)
            counts = [_count(n, noun) for n, noun in ((headings, 'heading'), (len(items) - headings, 'task')) if n]
            summary += ' with ' + ' and '.join(counts)
        # malformed fields are refused by validation just after this, whatever the wording.
        try:
            summary += _details({**fields, 'checklist': [MARKS[entry.get('status', 'open')] + entry['title'] for entry in ticked]} if ticked else fields)
            groups = [['', []]]
            for item in items:
                if item.get('type') == 'heading':
                    groups.append([_short(item.get('title')) + ': ', []])
                else:
                    groups[-1][1].append(_short(item.get('title')) + _details(item))
            summary += ''.join(f'\n• {heading}{"; ".join(tasks) or "(no tasks)"}' for heading, tasks in groups if heading or tasks)
            self.remember(f'${ref}' if ref else f'${key}', kind, step, fields)
        except (TypeError, AttributeError, ValueError):
            pass
        if self.series is not None:
            self.series.add(f'${key}')
        if kind == 'task' and str(fields.get('when', ''))[:1].isdigit() and place in ('project', 'heading') and any(
                p['kind'] == 'project' and p['start'] == 2 for p in (self.library.record(target), *self.library.ancestors(self.library.record(target)))):
            twin += ' [this project is not active yet: it is in Someday or Upcoming]'
        return calls, summary + twin

    def named(self, index, step):
        ref = step.get('ref')
        if ref is not None:
            if not isinstance(ref, str) or not REF.fullmatch(ref) or ref in self.refs or ref == 'new':
                _fail(index, '"ref" is a new short name: letters, digits, "-" or "_", starting with a letter, not "new".')
            self.refs.add(ref)
        return ref

    def copy(self, index, step, fields, kind, title, key):
        """Things' own duplicate, then the usual update of the copy."""
        from .assistant import _count, _quote
        library, source = self.library, self.library.record(step['id'])
        if kind not in ('task', 'project'):
            _fail(index, 'only tasks and projects can be copied.', 'UNSUPPORTED_OPERATION')
        inside = library.contents(source) if kind == 'project' else []
        if library.has(source, 'repeats') or any(library.has(record, 'repeats') for record in inside):
            _fail(index, 'Things does not copy repeating items this way; duplicate it in Things.', 'RECURRENCE_UNSAFE')
        ref = self.named(index, step)
        id = f'${ref or key}'
        self.originals[id] = source['uuid']
        copies = {source['uuid']: id, **{record['uuid']: f'{id}.{n}' for n, record in enumerate(inside)}}
        for old, new in copies.items():
            record = library.items[old]
            library.items[new] = {**record, 'uuid': new, **{k: copies.get(record[k], record[k]) for k in ('project', 'heading')}}
            library.links[new] = set(library.links.get(old, ()))
        if kind == 'task':
            library.planned_checklists[id] = [dict(item) for item in library.checklist(step['id'])]
        kinds = [record['kind'] for record in inside]
        where = self.now_in(source)
        summary = f'Copy {kind} {_quote(title)}' + (f' in {where}' if where else '')
        if kinds:
            done = sum(record['kind'] == 'task' and record['status'] != 0 for record in inside)
            summary += (f', with {_count(kinds.count("task"), "task")}' + (f' ({done} already closed)' if done else '')
                        + f' and {_count(kinds.count("heading"), "heading")} inside')
        calls = [Call(link_edits.COPY, {'id': step['id'], 'kind': kind})]
        if fields or 'in' in step:
            more, text = self.update(index, {'id': id, **({'in': step['in']} if 'in' in step else {})}, fields, kind, title)
            for call in more:
                call.arguments['id'], call.later = '$new', True
            prefix = f'Update {kind} {_quote(title)}: '
            if more:
                summary += '; then on the copy: ' + (text[len(prefix):] if text.startswith(prefix) else text[:1].lower() + text[1:])
            calls += more
        return calls, summary

    def remember(self, id, kind, step, fields):
        """Add the new item to the private copy, so later steps see it."""
        blank = {**dict.fromkeys(COLUMNS), 'uuid': id, 'kind': kind, 'title': fields['title'], 'index': 0, 'status': 0,
                 'trashed': 0, 'start': 1, 'has_rule': 0, 'note_length': 0, 'parent': None}
        library = self.library
        if kind in ('area', 'tag'):
            record = {key: blank[key] for key in ('uuid', 'kind', 'title', 'index', *(('parent',) if kind == 'tag' else ()))}
            (library.areas if kind == 'area' else library.tags)[id] = record
        else:
            record = library.items[id] = blank
        if step.get('in') is not None:
            self.set_place(record, step)
        if kind in ('task', 'project'):
            if kind == 'task' and step.get('in') in (None, 'inbox') and not fields.get('when'):
                record['start'] = 0
            self.set_content(record, fields)
            library.planned_checklists[id] = link_edits.new_checklist([], {'checklist': fields.get('checklist')})
        if isinstance(fields.get('tags'), list) and kind != 'tag':
            self.set_tags(id, fields['tags'])
        for number, item in enumerate(step.get('items', ())):
            child = f'{id}.{number}'
            library.items[child] = {**blank, 'uuid': child, 'kind': item.get('type') if item.get('type') == 'heading' else 'task',
                                    'title': item.get('title'), 'project': id}

    # change -------------------------------------------------------------------

    def update(self, index, step, fields, kind, title):
        from .assistant import _count, _quote
        if not fields and 'in' not in step:
            _fail(index, 'an update needs fields or "in".')
        edits = {key: fields.pop(key) for key in ('checklist', *CHECKLIST_EDITS) if key in fields}
        if edits and kind != 'task':
            _fail(index, 'only tasks have a checklist.', 'UNSUPPORTED_FIELD')
        if 'checklist' in edits and len(edits) > 1:
            _fail(index, 'either give the whole checklist, or edit and add to it, not both.')
        if kind == 'heading':
            _fail(index, 'headings can only be changed in Things.', 'UNSUPPORTED_OPERATION')
        id, tool = step['id'], 'things_update_' + kind
        changes, moved, same = [], None, []
        # each field is its own verified write: reopen first, move before scheduling, close last.
        if 'in' in step:
            place, place_title, _ = self.place(index, step)
            now = self.library.record(id)
            if place is None and now.get('area') is None:
                _fail(index, 'it is in a project, not directly in an area; use "in": "inbox" to take a task out of its project.'
                      if now.get('project') or now.get('heading') else 'it is not in an area.')
            moves = {('task', 'project'): {'project_id': step['in']}, ('task', 'area'): {'area_id': step['in']},
                     ('task', 'inbox'): {'destination': {'kind': 'builtin', 'id': 'Inbox'}}, ('task', None): {'area_id': None},
                     ('project', 'area'): {'area_id': step['in']}, ('project', None): {'area_id': None},
                     ('tag', 'tag'): {'parent_id': step['in']}}
            if kind == 'task' and place in ('project', 'area', 'heading') and (
                    place == 'heading' or now.get('heading') or now.get('reminderTime') is not None
                    or (place == 'area' and now.get('project'))):
                moves[(kind, place)] = {'in': step['in']}  # a move only Things' links make; they keep the date and reminder.
            moved = moves.get((kind, place))
            if moved is None:
                _fail(index, f'Things cannot move a {kind} ' + ('out of its parent this way.' if place is None else
                      f'to {"the Inbox" if place == "inbox" else "a " + place} through this bridge.'), 'UNSUPPORTED_OPERATION')
            here = self.now_in(now)
            there = 'its area' if place is None else 'Inbox' if place == 'inbox' else self.named_place(step['in'])
            parents = self.library.ancestors(now)
            if (here == 'Inbox') if place == 'inbox' else bool(place and parents and parents[0]['uuid'] == step['in']):
                moved = None
                same.append(f'in {here}')
            else:
                changes.append((f'take out of {here}' if place is None else
                                f'move from {here} to {there}' if here else f'move to {there}'))
        if 'when' in fields and fields['when'] is None:
            fields['when'] = 'anytime'
        status = fields.pop('status', None)
        partial = {key: fields.pop(key) for key in PARTIAL if key in fields}
        if ('append_notes' in partial and 'notes' in fields) or ('tags' in fields and set(partial) & {'add_tags', 'remove_tags'}):
            _fail(index, 'either replace notes or tags, or add to them, not both.')
        if partial and (kind == 'tag' or (kind == 'area' and 'append_notes' in partial)):
            _fail(index, f'a {kind} does not take that field.' if kind == 'tag' else 'an area has no notes.', 'UNSUPPORTED_FIELD')
        if status is not None and kind not in ('task', 'project'):
            _fail(index, f'a {kind} has no status.', 'UNSUPPORTED_FIELD')
        now, known = self.library.record(id), not id.startswith('$')
        dates, old_tags = self.library.dates(now), self.library.tag_names(now)
        words = []  # what each field changes, in the order the writes happen
        for key in ('title', 'notes', 'tags', 'deadline', 'when'):
            if key not in fields:
                continue
            value, was = fields[key], None
            if key == 'title':
                if value == now['title']:
                    was = 'named that'
                used = self.snapshot.tag_usage(id) if kind == 'tag' and known else None
                text = f'rename to {_quote(value)}' + (
                    f' (on {_count(used["tasks"], "task")} and {_count(used["projects"], "project")})' if used else '')
                text += self.twin(kind, value, {id, self.originals.get(id)}) if kind in ('task', 'project') else ''
            elif key == 'notes':
                had = bool(now.get('note_length'))
                was = 'without notes' if not value and not had else None
                text = 'clear notes' if not value else ('replace notes with ' if had else 'set notes to ') + _quote(value)
            elif key == 'tags':
                was = ('tagged ' + ', '.join(old_tags) if old_tags else 'untagged') if set(value or ()) == set(old_tags) else None
                text = 'set tags to ' + (', '.join(map(str, value)) if value else 'none') + (
                    f' (was {", ".join(old_tags)})' if old_tags else '')
            elif key == 'deadline':
                old = dates.get('deadline')
                was = (f'due {_day(old)}' if old else 'without a deadline') if value == old else None
                text = f'clear deadline (was {_day(old)})' if not value and old else f'move deadline from {_day(old)} to ' \
                    f'{self.day(value)}' if old else f'set deadline {self.day(value)}'
            else:
                was, text = self.start_words(now, value)
                due = _iso(fields['deadline']) if 'deadline' in fields else dates.get('deadline')
                if not was and due and _iso(value) and value > due:
                    text += f' (after its deadline, {_day(due)})'
            if was:
                same.append(was)
                del fields[key]
            else:
                words.append(text)
        if 'append_notes' in partial:
            words.append('add to notes: ' + _quote(partial['append_notes']))
        for key, verb, kept in (('add_tags', 'add tags ', True), ('remove_tags', 'take off tags ', False)):
            if key in partial:
                todo = [tag for tag in partial[key] if (tag in old_tags) != kept]
                done = [tag for tag in partial[key] if tag not in todo]
                if done:
                    same.append(('tagged ' if kept else 'without ') + ', '.join(done))
                if todo:
                    words.append(verb + ', '.join(todo))
                else:
                    del partial[key]
        if edits:
            old_list = self.library.checklist(id)
            try:
                new_list = link_edits.new_checklist(old_list, edits)
            except BridgeError as error:
                _fail(index, error.message, error.code)
            if new_list == old_list:
                same.append('with that checklist' if new_list else 'without a checklist')
                edits = {}
            else:
                words.append(_checklist_words(old_list, new_list, edits))
                self.library.planned_checklists[id] = new_list
        if status is not None and now.get('status') == {'open': 0, 'canceled': 2}.get(status, 3):
            same.append(status)
            status = None
        changes += words
        amends = [{'append_notes': partial['append_notes']}] if 'append_notes' in partial else []
        amends += [{k: partial[k] for k in ('add_tags', 'remove_tags') if k in partial}] if set(partial) - {'append_notes'} else []
        # what is already so is said, and not written again.
        parts = [{'status': 'open'}] if status == 'open' else []
        parts += [moved] if moved else []
        parts += [{key: fields[key]} for key in ('title', 'notes', 'tags', 'deadline', 'when') if key in fields]
        linked = {'in'}
        if isinstance(fields.get('when'), str) and kind in ('task', 'project') and (
                fields['when'] == 'evening' or '@' in fields['when'] or now['reminderTime'] is not None):
            linked.add('when')
        calls = [Call(link_edits.EDIT, {'id': id, 'kind': kind, 'fields': part}) if set(part) & linked else
                 Call(tool, {'id': id, 'fields': part}) for part in parts]
        calls += [Call(tool, {'id': id, 'fields': amended(self.library, id, amend)}, amend=amend) for amend in amends]
        if edits:
            calls.append(Call(link_edits.EDIT, {'id': id, 'kind': kind, 'fields': {'checklist': new_list}}, amend={'checklist': edits}))
        if status not in (None, 'open'):
            calls.append(Call('things_complete_task', {'id': id}) if (kind, status) == ('task', 'completed')
                         else Call(tool, {'id': id, 'fields': {'status': status}}))
        for call in calls[1:]:
            call.later = True
        if 'in' in step and not moved:
            step = {key: value for key, value in step.items() if key != 'in'}
        self.simulate(id, kind, step, fields, partial)
        already = f' [already {", ".join(same)}]' if same else ''
        if not calls:
            return calls, f'No change to {kind} {_quote(title)}{already}'
        if status is not None:
            verb = {'open': 'reopen', 'completed': 'complete', 'canceled': 'cancel'}.get(status, 'set status')
            closing = [r for r in self.library.contents(self.library.record(id)) if r['kind'] == 'task' and r['status'] == 0
                       ] if kind == 'project' and status != 'open' else []
            count = len(closing)
            for record in (self.library.record(id), *closing):
                record['status'] = {'open': 0, 'canceled': 2}.get(status, 3)
            changes.insert(0 if status == 'open' else len(changes),
                           verb + (f' with its {_count(count, "open task")}' if count else ''))
        if len(changes) == 1 and status is not None:
            return calls, f'{changes[0].split(" ")[0].capitalize()} {kind} {_quote(title)}{changes[0][len(verb):]}{already}'
        return calls, f'Update {kind} {_quote(title)}: ' + ', '.join(changes) + already

    def named_place(self, target):
        from .assistant import _quote
        record = self.library.record(target)
        project = self.library.ancestors(record)[:1] if record['kind'] == 'heading' else ()
        return f"{record['kind']} {_quote(record['title'] or '')}" + (f" in project {_quote(project[0]['title'] or '')}" if project else '')

    @staticmethod
    def day(value):
        return _day(value) if _iso(value) else str(value)  # a malformed date is refused by validation next.

    def start_words(self, now, value):
        """(already so, what changes) for a new start date or list."""
        old = self.library.dates(now)['when'] if 'status' in now else None
        lists = self.library.lists({**now, 'status': 0}) if 'status' in now else ()
        name = next((n for n in lists if n != 'upcoming'), '')
        current = _day(old) if old else name.capitalize()
        base = value.partition('@')[0] if isinstance(value, str) else value
        if 'status' not in now or not (base in ('today', 'evening', 'anytime', 'someday') or _iso(base)):
            return None, f'schedule for {value}'  # refused by validation next
        had, then = _clock(now), _reminder_after(now, value, self.library.today)
        in_today = old == self.library.today and now['start'] == 1
        so = {'today': in_today and not now['startBucket'], 'evening': in_today and bool(now['startBucket']),
              'anytime': now['start'] == 1 and not old, 'someday': now['start'] == 2 and not old}.get(base, base == old)
        listed = base in ('today', 'evening', 'anytime', 'someday')
        if so and had == then:
            return ('in ' if listed else 'scheduled for ') + _day(base) + (f' with a reminder at {then}' if then else ''), ''
        if had and '@' not in value:
            note = f', keeping its {had} reminder' if then else f', dropping its {had} reminder'
        else:
            note = f' (its reminder was at {had})' if had and had != then else ''
        was = f' (was {current})' if current and not so else ''
        return None, ('move to ' if listed else 'schedule for ') + _day(value) + was + note

    def simulate(self, id, kind, step, fields, partial):
        record = self.library.record(id)
        if 'in' in step:
            self.set_place(record, step)
        if kind in ('task', 'project'):
            self.set_content(record, fields)
            record['note_length'] += len(partial.get('append_notes', ''))
        elif isinstance(fields.get('title'), str):
            record['title'] = fields['title']
        if kind != 'tag' and ('tags' in fields or set(partial) & {'add_tags', 'remove_tags'}):
            self.set_tags(id, fields['tags'] if 'tags' in fields else amended(self.library, id, partial if 'append_notes' not in partial else
                          {k: partial[k] for k in partial if k != 'append_notes'})['tags'])

    def removal(self, action, kind, title, id):
        from .assistant import _count, _quote
        if action == 'restore':
            return f'Put back {kind} {_quote(title)} from Trash'
        inside = ''
        if kind == 'project':
            kinds = [r['kind'] for r in self.library.contents(self.library.record(id))]
            inside = (f', with {_count(kinds.count("task"), "task")} and {_count(kinds.count("heading"), "heading")} inside'
                      if kinds else ', empty')
        where = self.now_in(self.library.record(id))
        return f"Delete {kind} {_quote(title)}{f' in {where}' if where else ''}{inside} (moves to Things' Trash)"


def prepare(service, steps):
    """Compile every step and check it against live Things. Reads only."""
    if type(steps) is not list or not 1 <= len(steps) <= MAX_STEPS:
        raise BridgeError('INVALID_INPUT', f'"steps" is a list of 1-{MAX_STEPS} steps.')
    with service._native().snapshot() as snapshot:
        compiler = Compiler(Library(snapshot), snapshot)
        prepared = [entry for index, step in enumerate(steps, 1) for entry in compiler.step(index, step)]
    if len(prepared) > MAX_ITEMS:
        raise BridgeError('INVALID_INPUT', f'These steps change more than {MAX_ITEMS} items. Split them.')
    if sum(len(step['calls']) for step in prepared) > MAX_CALLS:
        raise BridgeError('INVALID_INPUT', f'These steps need more than {MAX_CALLS} separate writes. Split them.')
    if any(call.tool in link_edits.TOOLS for step in prepared for call in step['calls']) and not link_token.saved():
        needs = next(step for step in prepared if any(call.tool in link_edits.TOOLS for call in step['calls']))
        raise BridgeError('TOKEN_MISSING', f"Step {needs['step']}: Things allows this change only with its link token. The person can add it "
                          'once, by running "things3-everywhere token set" in their own terminal. Never ask them to tell you the token.')
    for step in prepared:
        step['checked'] = 'now'
        for call in step['calls']:
            if call.later:
                step['checked'] = 'when_it_runs' if len(step['calls']) == 1 or step['calls'][0].later else 'partly_now'
                continue
            if call.arguments.get('half') == 'back':
                continue  # it only undoes the half just checked
            preview, failed = _run(service, call.tool, {**call.arguments, 'execution': 'preview'})
            if failed and preview.get('error', {}).get('code') == 'TIMEOUT':
                # a preview only reads, so asking a busy Things once more is safe; writes are never retried.
                preview, failed = _run(service, call.tool, {**call.arguments, 'execution': 'preview'})
            if failed:
                error = preview.get('error', {})
                raise BridgeError(error.get('code', 'PLAN_INVALID'), f"Step {step['step']}: {error.get('message', 'preview failed')}")
            blockers = sorted(set(preview.get('execution_blockers', [])) - PERMISSION_BLOCKERS)
            if blockers:
                reasons = '; '.join(BLOCKED.get(code, code) for code in blockers)
                raise BridgeError('PLAN_BLOCKED', f"Step {step['step']} ({step['summary']}) cannot be done: {reasons}.")
    return prepared


def to_approve(prepared):
    """(summaries, kinds) of the steps that write something; the rest are already as asked."""
    writing = [step for step in described(prepared) if step['calls']]
    return [step['summary'] for step in writing], [step['calls'][0].capability for step in writing]


def described(prepared):
    """The steps as a person reads them: one task on many dates is one line that lists every date."""
    lines = []
    for entry in prepared:
        if entry.get('day') and lines and lines[-1].get('days') and lines[-1]['step'] == entry['step']:
            lines[-1]['days'].append(entry['day'])
        else:
            lines.append({**entry, 'days': [entry['day']] if entry.get('day') else None})
    for line in lines:
        if line['days'] and len(line['days']) > 1:
            line['summary'] = line['summary'].replace('Create task', f"Create {len(line['days'])} separate tasks", 1).replace(
                f"starts {line['days'][0]}", 'one on each date below', 1) + '\n• ' + '\n• '.join(line['days'])
    return lines


def capabilities(prepared):
    return sorted({call.capability for step in prepared for call in step['calls']})


def public_preview(prepared):
    return {'outcome': 'preview', 'mutated': False,
            'changes': [{'step': step['step'], 'change': step['summary'], 'checked': step['checked']} for step in described(prepared)],
            'capabilities': capabilities(prepared)}


def execute(service, prepared, permit_for):
    """Run in order; stop at the first call that is not confirmed. Never retries."""
    ids, results, stopped = {}, [], False
    for step in prepared:
        entry = {'step': step['step'], 'change': step['summary']}
        results.append(entry)
        if stopped:
            entry['outcome'] = 'not_attempted'
            continue
        if not step['calls']:
            entry.update(outcome='unchanged', **({'id': step['id']} if step['id'] else {}))
            continue
        done, new = 0, None
        for call in step['calls']:
            try:
                arguments = filled(call.arguments, lambda name: new if name == 'new' else ids[name])
                if call.amend:
                    with service._native().snapshot() as snapshot:
                        arguments['fields'] = amended(Library(snapshot), arguments['id'], call.amend)
                with service.policy.use(permit_for(call.capability)):
                    body, failed = _run(service, call.tool, {**arguments, 'execution': 'execute'})
            except BridgeError as error:
                body, failed = {'error': error.public()}, True
            if not failed and body.get('outcome') != 'verified':
                body, failed = {'error': BridgeError('WRITE_UNVERIFIED', 'Things did not confirm this change. Inspect it '
                                                     'before any retry.', outcome='accepted_unverified').public()}, True
            if failed:
                # say which part of a several-field step already happened.
                entry.update(outcome='failed', error=body.get('error', {}), writes_done=done, writes_planned=len(step['calls']))
                stopped = True
                if call.arguments.get('half'):
                    away = 'This Evening' if call.arguments['place'] == 'today' else 'Someday'
                    entry.update(id=call.arguments['id'], note=f'The order is only partly done, and this item may have been left in {away}. '
                                 'Look at it with things_get and tell the person.')
                break
            done += 1
            if new is None and (call.tool.startswith('things_create_') or call.tool == link_edits.COPY):
                new = body.get('id')
        if new is not None:
            entry['id'] = new
        elif not stopped and step['id'] and 'id' in step['calls'][0].arguments:
            entry['id'] = arguments['id']
        if not stopped:
            entry['outcome'] = 'verified'
            if step['ref']:
                if new is None:
                    entry.update(outcome='failed', error=BridgeError('INVALID_RESPONSE', 'Things returned no ID for the new item.').public())
                    stopped = True
                else:
                    ids[step['ref']] = new
    return {'outcome': 'stopped' if stopped else 'completed', 'results': results,
            **({'note': 'Stopped at the first problem; earlier steps stay done. Check Things before trying the rest again.'}
               if stopped else {})}


def digest(steps):
    return hashlib.sha256(json.dumps({'tool': 'things_change', 'steps': steps}, sort_keys=True,
                                     ensure_ascii=True).encode('ascii')).hexdigest()


async def run_mcp(service, context, arguments):
    """Check, ask once for the whole list, then apply it on this MCP connection."""
    from functools import partial
    import anyio
    from .approved_creation import TTL
    from .permission_tools import _client, _local, confirm, touch_id
    policy, steps = service.policy, arguments['steps']
    generation = policy.generation
    prepared = await anyio.to_thread.run_sync(partial(prepare, service, steps))
    plans = [policy.plan(capability, 1) for capability in capabilities(prepared)]
    session_ends = min((permit.expires for permit, _ in plans if permit.expires is not None), default=None)
    if any(needs for _, needs in plans):
        summaries, kinds = to_approve(prepared)
        gate, asked = _local(service), policy.clock()
        if gate is not None:
            await touch_id(service, gate.approvals.approve_changes, digest(steps), summaries, kinds, _client(context))
        else:
            await confirm(service, context, 'Make these changes in Things, in this order?\n' +
                          '\n'.join(f'{i}. {line}' for i, line in enumerate(summaries, 1)) + '\n' +
                          json.dumps({'steps': steps}, indent=2, ensure_ascii=True))
            if policy.clock() >= asked + TTL:
                raise BridgeError('APPROVAL_EXPIRED', 'The confirmation expired.')
    ends = policy.clock() + RUN_SECONDS
    if session_ends is not None:
        ends = min(ends, session_ends)

    def permit_for(capability):
        # pinned to the generation that was approved: revoking permissions stops the rest.
        return Permit(policy, generation, capability, ends, 1)
    result = await anyio.to_thread.run_sync(partial(execute, service, prepared, permit_for))
    return result, result['outcome'] == 'stopped'


def change(service, steps, apply=False):
    """The service method behind `things_change`; applying needs one of the approval routes."""
    if apply is not False:
        raise BridgeError('APPROVAL_REQUIRED' if isinstance(service.policy, SessionPolicy) else 'READ_ONLY',
                          'Changes need approval: apply them over MCP, with the plan and apply commands, or in a shared folder.')
    return public_preview(prepare(service, steps))
