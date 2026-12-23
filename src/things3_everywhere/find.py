"""General reads over tasks, projects, headings, areas and tags, from one read-only snapshot.

`find` combines any filters and returns short rows; `get` returns full details of exact IDs.
List membership follows what Things' own lists returned when compared on a reviewed build.
The rule that an item due today appears in Today follows Things' documented behaviour.
"""

from datetime import date, datetime
import json
import plistlib

from . import validation as v
from .errors import BridgeError
from .native_observer import CHECKLIST_STATUS, _unavailable, things_date


TYPES = ('task', 'project', 'heading', 'area', 'tag')
LISTS = ('inbox', 'today', 'anytime', 'upcoming', 'someday', 'logbook', 'trash')
STATUSES = ('open', 'completed', 'canceled')
PROPERTIES = ('notes', 'tags', 'deadline', 'when', 'checklist', 'parent', 'reminder', 'open_tasks', 'repeats')
GROUPS = ('type', 'list', 'status', 'area', 'project', 'heading', 'tag') + ('deadline', 'when', 'completed', 'created', 'modified', 'last_activity')
DATES = ('deadline', 'when', 'completed', 'created', 'modified', 'last_activity')
SORTS = ('position', 'title') + DATES
KIND = {0: 'task', 1: 'project', 2: 'heading'}
MAX_ROWS = 100_000
MAX_LIMIT = 200
MAX_IDS = 25
CONTENTS = 100
MAX_GROUPS = 400
CLOSED = 50
RESULT_BYTES = 512 * 1024
COLUMNS = {'uuid': 'TEXT', 'leavesTombstone': 'INTEGER', 'type': 'INTEGER', 'status': 'INTEGER', 'trashed': 'INTEGER', 'title': 'TEXT',
           'notes': 'TEXT', 'start': 'INTEGER', 'startDate': 'INTEGER', 'startBucket': 'INTEGER',
           'todayIndex': 'INTEGER', 'todayIndexReferenceDate': 'INTEGER',
           'reminderTime': 'INTEGER', 'deadline': 'INTEGER', 'deadlineSuppressionDate': 'INTEGER',
           'creationDate': 'REAL', 'userModificationDate': 'REAL', 'stopDate': 'REAL', 'index': 'INTEGER',
           'project': 'TEXT', 'heading': 'TEXT', 'area': 'TEXT', 'checklistItemsCount': 'INTEGER',
           'openChecklistItemsCount': 'INTEGER', 'rt1_repeatingTemplate': 'TEXT', 'rt1_recurrenceRule': 'BLOB',
           'rt1_nextInstanceStartDate': 'INTEGER', 'rt1_instanceCreationPaused': 'INTEGER'}
# calendar units in a repeat rule, as confirmed against the dates of past copies.
UNITS = {16: 'day', 256: 'week', 8: 'month', 4: 'year'}
TABLES = {'TMTask': COLUMNS, 'TMArea': {'uuid': 'TEXT', 'title': 'TEXT', 'index': 'INTEGER'},
          'TMTag': {'uuid': 'TEXT', 'title': 'TEXT', 'parent': 'TEXT', 'index': 'INTEGER'},
          'TMTaskTag': {'tasks': 'TEXT', 'tags': 'TEXT'}, 'TMAreaTag': {'areas': 'TEXT', 'tags': 'TEXT'}}


def _day(stamp):
    return None if not stamp else datetime.fromtimestamp(stamp).date().isoformat()


def _interval(rule):
    """'every 2 weeks' for a rule this bridge can read with certainty, else True."""
    try:
        rule = plistlib.loads(bytes(rule))
        unit, every = UNITS.get(rule['fu']), rule['fa']
        if rule['rrv'] == 4 and rule['tp'] == 0 and unit and type(every) is int and every > 0:
            return f'every {unit}' if every == 1 else f'every {every} {unit}s'
    except Exception:
        pass
    return True


def packed_date(value):
    """A YYYY-MM-DD day the way Things stores it."""
    day = date.fromisoformat(value)
    return day.year << 16 | day.month << 12 | day.day << 7


class Library:
    """Every item's short facts from one snapshot, with parents and tags resolved."""

    def __init__(self, snapshot, today=None):
        self.db = snapshot.db
        self.today = (today or date.today()).isoformat()
        for table, columns in TABLES.items():
            found = {row['name']: row['type'] for row in self.db.execute(f"PRAGMA main.table_info('{table}')")}
            if any(found.get(name) != kind for name, kind in columns.items()):
                raise _unavailable()
        names = ', '.join(f'"{name}"' for name in COLUMNS if name not in ('notes', 'rt1_recurrenceRule'))
        rows = self.db.execute(f"""SELECT {names}, rt1_recurrenceRule IS NOT NULL AS has_rule,
                                          LENGTH(COALESCE(notes, '')) AS note_length
                                   FROM main.TMTask WHERE type IN (0, 1, 2) LIMIT {MAX_ROWS + 1}""").fetchall()
        if len(rows) > MAX_ROWS:
            raise BridgeError('SNAPSHOT_LIMIT', f'This Things library has more than {MAX_ROWS} items.')
        self.items = {row['uuid']: {**dict(row), 'kind': KIND[row['type']]} for row in rows}
        self.areas = {row['uuid']: {**dict(row), 'kind': 'area'}
                      for row in self.db.execute('SELECT uuid, title, "index" FROM main.TMArea')}
        self.tags = {row['uuid']: {**dict(row), 'kind': 'tag'}
                     for row in self.db.execute('SELECT uuid, title, parent, "index" FROM main.TMTag')}
        self.rules = {row['uuid']: _interval(row['rule']) for row in self.db.execute(
            'SELECT uuid, rt1_recurrenceRule AS rule FROM main.TMTask WHERE rt1_recurrenceRule IS NOT NULL')}
        self.links, self._open, self._active = {}, None, None
        self.planned_checklists = {}
        for table, column in (('TMTaskTag', 'tasks'), ('TMAreaTag', 'areas')):
            for row in self.db.execute(f'SELECT {column} AS item, tags FROM main.{table}'):
                if row['tags'] in self.tags:
                    self.links.setdefault(row['item'], set()).add(row['tags'])

    def open_tasks(self, project):
        if self._open is None:
            self._open = {}
            for item in self.items.values():
                if item['kind'] == 'task' and item['status'] == 0 and not self.trashed(item) and not item['has_rule']:
                    for parent in self.ancestors(item):
                        self._open[parent['uuid']] = self._open.get(parent['uuid'], 0) + 1
        return self._open.get(project['uuid'], 0)

    def last_activity(self, record):
        """Latest creation, edit or completion of the item or anything inside it."""
        if self._active is None:
            self._active = {}
            for item in self.items.values():
                if self.trashed(item):
                    continue
                latest = max(item[key] or 0 for key in ('creationDate', 'userModificationDate', 'stopDate'))
                for holder in (item, *self.ancestors(item)):
                    self._active[holder['uuid']] = max(self._active.get(holder['uuid'], 0), latest)
        return _day(self._active.get(record['uuid']))

    def next_date(self, record):
        """When a repeating item next appears, if Things has one planned."""
        return things_date(record['rt1_nextInstanceStartDate']) if record['has_rule'] and not record['rt1_instanceCreationPaused'] else None

    def record(self, id):
        return self.items.get(id) or self.areas.get(id) or self.tags.get(id)

    def everything(self):
        yield from self.items.values()
        yield from self.areas.values()
        yield from self.tags.values()

    def ancestors(self, record):
        """The item's containers, nearest first: heading, project, area; or parent tags."""
        chain, seen = [], {record['uuid']}
        while record is not None:
            parent = (self.items.get(record.get('heading')) or self.items.get(record.get('project'))
                      or self.areas.get(record.get('area')) or self.tags.get(record.get('parent')))
            if parent is None or parent['uuid'] in seen:
                break
            seen.add(parent['uuid'])
            chain.append(parent)
            record = parent
        return chain

    def trashed(self, record):
        return record.get('trashed') == 1

    def hidden(self, record):
        """Not marked as trashed itself, but inside something that is."""
        return not self.trashed(record) and any(self.trashed(parent) for parent in self.ancestors(record))

    def lists(self, record):
        """The Things lists this item belongs to, most specific first."""
        if record['kind'] not in ('task', 'project'):
            return ()
        if self.trashed(record):
            return ('trash',)
        if record['status'] != 0:
            return ('logbook',)
        start, day = record['start'], things_date(record['startDate'])
        if start == 0:
            return ('inbox',)
        found = []
        due = (day is None and record['deadline'] is not None and record['deadlineSuppressionDate'] is None
               and things_date(record['deadline']) <= self.today)
        if not record['has_rule'] and ((day is not None and day <= self.today) or due):
            found.append('today')
        if start == 2 and (record['has_rule'] or (day is not None and day > self.today)):
            found.append('upcoming')
        elif start == 2 and day is None:
            found.append('someday')
        if start == 1 and not any(p['kind'] == 'project' and p['start'] == 2 for p in self.ancestors(record)):
            found.append('anytime')
        return tuple(found)

    def dates(self, record):
        if 'status' not in record:
            return {}
        return {'deadline': things_date(record['deadline']), 'when': things_date(record['startDate']) or self.next_date(record),
                'completed': _day(record['stopDate']) if record['status'] != 0 else None,
                'created': _day(record['creationDate']), 'modified': _day(record['userModificationDate']),
                'last_activity': self.last_activity(record)}

    def tag_names(self, record):
        return sorted(self.tags[tag]['title'] for tag in self.links.get(record['uuid'], ()))

    def effective_tags(self, record):
        """Own tags, those inherited from containers, and the parents of all of them, as Things filters."""
        tags = set()
        for holder in (record, *(p for p in self.ancestors(record) if p['kind'] != 'tag')):
            for tag in self.links.get(holder['uuid'], ()):
                tags.add(tag)
                tags.update(parent['uuid'] for parent in self.ancestors(self.tags[tag]))
        return tags

    def has(self, record, name):
        if name == 'tags':
            return bool(self.links.get(record['uuid']))
        if name == 'open_tasks':
            return record['kind'] == 'project' and self.open_tasks(record) > 0
        if name == 'repeats':
            # the last one marks a copy left by a repeating item that was stopped.
            return bool(record.get('has_rule') or record.get('rt1_repeatingTemplate') or record.get('leavesTombstone'))
        if name == 'parent':
            return bool(self.ancestors(record))
        if name == 'when':
            return record.get('startDate') is not None or bool(record.get('has_rule') and self.next_date(record))
        if name == 'reminder':
            return record.get('reminderTime') is not None
        return bool(record.get({'notes': 'note_length', 'checklist': 'checklistItemsCount'}.get(name, name)))

    def row(self, record, show=()):
        result = {'type': record['kind'], 'id': record['uuid'], 'title': record['title'] or ''}
        for parent in self.ancestors(record)[:1] if record['kind'] == 'tag' else self.ancestors(record):
            result['parent' if parent['kind'] == 'tag' else parent['kind']] = {
                'id': parent['uuid'], 'title': parent['title'] or ''}
        tags = self.tag_names(record)
        if tags:
            result['tags'] = tags
        if 'status' not in record:
            return result
        result['status'] = CHECKLIST_STATUS[record['status']]
        lists = self.lists(record)
        if lists:
            result['list'] = lists[0]
        if record['kind'] == 'task' and any(p['kind'] == 'project' and p['start'] == 2 for p in self.ancestors(record)):
            result['project_not_active'] = True  # its project waits in Someday or Upcoming, so no list shows it
        if record['reminderTime'] is not None:
            result['reminder'] = f"{record['reminderTime'] >> 26:02d}:{record['reminderTime'] >> 20 & 63:02d}"
        if 'today' in lists and record['startBucket'] == 1:
            result['evening'] = True
        dates = self.dates(record)
        result.update({key: dates[key] for key in dict.fromkeys(('when', 'deadline', 'completed', *show)) if dates[key]})
        if record['kind'] == 'project':
            result.update(open_tasks=self.open_tasks(record), last_activity=dates['last_activity'])
        if record['note_length']:
            result['has_notes'] = True
        if record['checklistItemsCount']:
            total = record['checklistItemsCount']
            result['checklist'] = f"{total - (record['openChecklistItemsCount'] or 0)}/{total} done"
        if self.has(record, 'repeats'):
            schedule = record['uuid'] if record['has_rule'] else record['rt1_repeatingTemplate']
            result['repeats'] = self.rules.get(schedule, True)
            if schedule in self.rules:
                result['repeat_role'] = 'schedule' if record['has_rule'] else 'copy'
        return result

    def notes(self, ids=None):
        query = "SELECT uuid, notes FROM main.TMTask WHERE notes IS NOT NULL AND notes != ''"
        if ids is None:
            return dict(tuple(row) for row in self.db.execute(query))
        marks = ','.join('?' * len(ids))
        return dict(tuple(row) for row in self.db.execute(f'{query} AND uuid IN ({marks})', tuple(ids)))

    def checklists(self):
        found = {}
        for row in self.db.execute('SELECT task, title FROM main.TMChecklistItem WHERE title IS NOT NULL'):
            found.setdefault(row['task'], []).append(row['title'])
        return {task: '\n'.join(titles) for task, titles in found.items()}

    def checklist(self, id):
        """[{title, status}] in order; a change being planned may already have replaced it."""
        if id not in self.planned_checklists:
            rows = self.db.execute('SELECT title, status FROM main.TMChecklistItem WHERE task = ? ORDER BY "index", uuid', (id,))
            return [{'title': row['title'] or '', 'status': CHECKLIST_STATUS.get(row['status'], 'open')} for row in rows]
        return self.planned_checklists[id]

    def contents(self, record):
        """Direct and nested untrashed items of a project, heading, area or tag, in Things' order."""
        inside = [r for r in self.everything() if any(p['uuid'] == record['uuid'] for p in self.ancestors(r))
                  and not self.trashed(r)]
        return sorted(inside, key=self.position)

    @staticmethod
    def today_position(record):
        """Today's own order: what joined it latest comes first, and This Evening is a section at the end."""
        return record['startBucket'] or 0, -(record['todayIndexReferenceDate'] or 0), record['todayIndex'] or 0, record['uuid']

    def order(self, place):
        """What can be put in order in "today" (without This Evening), or directly in a project or heading, as it stands now.

        Things shows tasks for later below the others, so they are not part of a project's order.
        """
        items = [r for r in self.items.values() if r['kind'] in ('task', 'project') and r['status'] == 0 and not r['has_rule']
                 and not self.trashed(r) and not self.hidden(r)]
        if place == 'today':
            return sorted((r for r in items if 'today' in self.lists(r) and not r['startBucket']), key=self.today_position)
        kind = self.items[place]['kind']
        return sorted((r for r in items if r['kind'] == 'task' and r['start'] == 1 and r[kind] == place and (kind == 'heading' or not r['heading'])),
                      key=lambda r: (r['index'] or 0, r['uuid']))

    def position(self, record):
        """Containers' order first, so items come out grouped as Things shows them."""
        path = [record, *self.ancestors(record)][::-1]
        return ([(('area', 'project', 'heading', 'task', 'tag').index(r['kind']) if r is not record else 9,
                  r['index'] or 0, r['uuid']) for r in path])


def _range(value, name):
    if type(value) is not dict or not value or set(value) - {'from', 'to'}:
        v.invalid(f'{name} is {{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD"}} with either or both; both ends count.')
    first, last = (v.iso_date(value[key], f'{name}.{key}') if key in value else None for key in ('from', 'to'))
    if first and last and first > last:
        v.invalid(f'{name}.from is after {name}.to.')
    return first, last


def _limited(result):
    if len(json.dumps(result, ensure_ascii=True).encode()) > RESULT_BYTES:
        raise BridgeError('SNAPSHOT_LIMIT', 'The answer is too large. Ask for fewer items at a time.')
    return result


def _groups(library, found, by):
    groups = {}
    for record in found:
        if by == 'tag':
            keys = [(tag, library.tags[tag]['title']) for tag in library.links.get(record['uuid'], ())] or [(None, None)]
        elif by in ('area', 'project', 'heading'):
            parents = [p for p in library.ancestors(record) if p['kind'] == by] or [None]
            keys = [(p['uuid'], p['title']) if p else (None, None) for p in parents[:1]]
        else:
            value = library.dates(record).get(by) if by in DATES else library.row(record).get(by)
            keys = [(None, value)]
        for key in keys:
            groups[key] = groups.get(key, 0) + 1
    if len(groups) > MAX_GROUPS:
        raise BridgeError('SNAPSHOT_LIMIT', f'More than {MAX_GROUPS} groups. Narrow the search, for example by dates.')
    rows = [{**({'id': id} if id else {}), 'value': value, 'count': count} for (id, value), count in groups.items()]
    return sorted(rows, key=lambda r: (r['value'] is None, r['value'] or '') if by in DATES else (-r['count'], r['value'] or ''))


def find(library, *, types=None, text=None, count_by=None, list=None, inside=None, status=None, tags_all=(),
         tags_any=(), tags_none=(), has=(), lacks=(), sort='position', descending=False, limit=50, offset=0, **ranges):
    if inside is not None and library.record(v.task_id(inside)) is None:
        raise BridgeError('ITEM_NOT_FOUND', 'Nothing has the ID given as "in". It takes an ID, not a name: find the project, area, heading or tag first.')
    if types is None:
        types = ('tag',) if inside in library.tags else ('task', 'project')
    by_name = {}
    for tag in library.tags.values():
        by_name.setdefault((tag['title'] or '').casefold(), set()).add(tag['uuid'])
    for name in (*tags_all, *tags_any, *tags_none):
        if name.casefold() not in by_name:
            raise BridgeError('TAG_NOT_FOUND', f'There is no tag "{name[:80]}". List tags with types=["tag"].')
    ranges = {name: _range(value, name) for name, value in ranges.items()}
    # closed and trashed items are asked for by name; otherwise the default is what is still open.
    if status is None:
        status = 'any' if list in ('logbook', 'trash') or 'completed' in ranges else 'open'
    words = text.casefold().split() if text is not None else []
    notes, checklists = (library.notes(), library.checklists()) if words else ({}, {})
    undated = dict.fromkeys(ranges, 0)

    def matches(record):
        if record['kind'] not in types:
            return False
        if 'status' in record:
            if library.trashed(record) != (list == 'trash') or library.hidden(record):
                return False
            if status != 'any' and CHECKLIST_STATUS[record['status']] != status:
                return False
        if list is not None and list not in library.lists(record):
            return False
        if inside is not None and all(parent['uuid'] != inside for parent in library.ancestors(record)):
            return False
        if words:
            content = '\n'.join((record['title'] or '', notes.get(record['uuid'], ''), checklists.get(record['uuid'], ''))).casefold()
            if any(word not in content for word in words):
                return False
        if tags_all or tags_any or tags_none:
            tags = library.effective_tags(record)
            if any(not by_name[name.casefold()] & tags for name in tags_all) or any(
                    by_name[name.casefold()] & tags for name in tags_none) or (
                    tags_any and not any(by_name[name.casefold()] & tags for name in tags_any)):
                return False
        if any(not library.has(record, name) for name in has) or any(library.has(record, name) for name in lacks):
            return False
        dates = library.dates(record) if ranges else {}
        for name, (first, last) in ranges.items():
            value = dates.get(name)
            if value is None and dates:
                undated[name] += 1
            if value is None or (first and value < first) or (last and value > last):
                return False
        return True

    found = sorted((record for record in library.everything() if matches(record)), key=library.position)
    if sort == 'position' and list == 'today':
        found.sort(key=library.today_position)
    elif sort == 'title':
        found.sort(key=lambda r: (r['title'] or '').casefold(), reverse=descending)
    elif sort in DATES:
        # undated items stay last in either direction.
        dated = [r for r in found if library.dates(r).get(sort)]
        dated.sort(key=lambda r: library.dates(r)[sort], reverse=descending)
        found = dated + [r for r in found if not library.dates(r).get(sort)]
    elif descending:
        found.reverse()
    # every item should have these; saying nothing would make a gap look like "nothing found".
    unknown = [f'{undated[name]} other items have no {name} date, so they could not be checked'
               for name in ('created', 'modified') if undated.get(name)]
    extra = {'note': '; '.join(unknown) + '.'} if unknown else {}
    if count_by is not None:
        return _limited({**extra, 'items': [], 'count': 0, 'total': len(found), 'next_offset': None,
                         'groups': _groups(library, found, count_by)})
    show = [name for name in DATES if name in ranges or name == sort]
    page = found[offset:offset + limit]

    def shown(record):
        row = library.row(record, show)
        missing = [word for word in words if word not in (record['title'] or '').casefold()]
        for source, texts in (('notes', notes), ('checklist', checklists)):
            line = next((line for line in texts.get(record['uuid'], '').splitlines() for word in missing if word in line.casefold()), None)
            if line is not None:
                row.setdefault('matched', {})[source] = line.strip()[:200]
        return row
    more = offset + len(page) < len(found)
    return _limited({**extra, 'items': [shown(record) for record in page], 'count': len(page), 'total': len(found),
                     'next_offset': offset + len(page) if more else None})


def get(library, snapshot, ids):
    items, missing = [], []
    notes = library.notes(ids)
    for id in ids:
        record = library.record(id)
        if record is None:
            missing.append(id)
            continue
        item = library.row(record)
        if 'status' in record:
            item['notes'] = notes.get(id, '')
            dates = library.dates(record)
            item.update(created=dates['created'], modified=dates['modified'], last_activity=dates['last_activity'])
            if library.hidden(record):
                item['hidden'] = 'Inside something that is in the Trash.'
        if record['kind'] == 'task' and record['checklistItemsCount']:
            item['checklist'] = [{'title': row['title'], 'status': CHECKLIST_STATUS.get(row['status'], 'open')}
                                 for row in snapshot.checklist(id)]
        if record['kind'] == 'tag':
            item['used_by'] = snapshot.tag_usage(id)
        if record['kind'] != 'task':
            inside = library.contents(record)
            still_open = [r for r in inside if r.get('status', 0) == 0]
            item['contents'] = [library.row(r) for r in still_open[:CONTENTS]]
            item['open_items'], item['closed_items'] = len(still_open), len(inside) - len(still_open)
            closed = sorted((r for r in inside if r.get('status', 0) != 0), key=lambda r: r['stopDate'] or 0, reverse=True)
            if closed:
                item['closed'] = [library.row(r) for r in closed[:CLOSED]]  # latest first
            if len(closed) > CLOSED:
                item['more_closed'] = f'Latest {CLOSED} shown. Use things_find with "in" set to this ID and status any.'
            if len(still_open) > CONTENTS:
                item['more'] = f'First {CONTENTS} shown. Use things_find with "in" set to this ID for the rest.'
        items.append(item)
    return _limited({'items': items, 'missing': missing})
