"""The general tools: find, get and change, over a synthetic store and a stand-in for Things.

No Things access. Writes go through stub service methods that spend a real permit and change
the synthetic store, so ordering, references, approval and partial failure are exercised.
"""

from contextlib import closing
from datetime import date, datetime, timedelta
import plistlib
import sqlite3
import json
from threading import Lock, RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import anyio
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from things3_everywhere import assistant, link_edits, link_token, server
from things3_everywhere.core_tools import CORE_DEFINITIONS
from things3_everywhere.errors import BridgeError
from things3_everywhere.find import COLUMNS
from things3_everywhere.local_approval import Approvals, MCPApproval
from things3_everywhere.native_observer import TASK_TYPES, NativeObserver
from things3_everywhere.permissions import SessionPolicy
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch

from temp_support import temp_folder
from test_assistant_approval import SoftwareApprover
from test_delete import make_store, write


def packed(day):
    return day.year << 16 | day.month << 12 | day.day << 7


def said(day):
    return f'{day:%a} {day.day} {day:%b} {day.year}'


TODAY = date.today()
SOON, PAST = TODAY + timedelta(days=5), TODAY - timedelta(days=5)


class Store(unittest.TestCase):
    def setUp(self):
        self.path = temp_folder(self) / 'main.sqlite'
        make_store(self.path)
        self.sql(*[f'ALTER TABLE TMTask ADD COLUMN "{name}" {kind}' for name, kind in COLUMNS.items() if name not in TASK_TYPES],
                 'CREATE TABLE TMArea (uuid TEXT PRIMARY KEY, title TEXT, "index" INTEGER)',
                 'CREATE TABLE TMTag (uuid TEXT PRIMARY KEY, title TEXT, parent TEXT, "index" INTEGER)',
                 'CREATE TABLE TMTaskTag (tasks TEXT, tags TEXT)', 'CREATE TABLE TMAreaTag (areas TEXT, tags TEXT)',
                 "INSERT INTO TMArea VALUES ('Home', 'Home', 1), ('Work', 'Work', 2)",
                 "INSERT INTO TMTag VALUES ('t-place', 'Place', NULL, 1), ('t-shop', 'Shop', 't-place', 2), ('t-hot', 'Hot', NULL, 3)")
        add = self.add
        add('P', type=1, start=1, title='Launch', area='Work')
        add('H', type=2, title='Later', project='P')
        add('direct', start=1, title='Write brief', project='P', notes='Ask about the Budget')
        add('under', start=1, title='Print flyers', heading='H', deadline=packed(SOON), checklistItemsCount=3, openChecklistItemsCount=1)
        add('inbox', start=0, title='Call plumber')
        add('today', start=1, title='Buy milk', startDate=packed(TODAY), startBucket=1, area='Home')
        add('late', start=2, title='Started already', startDate=packed(PAST))
        add('due', start=1, title='Pay rent', deadline=packed(PAST))
        add('soon', start=2, title='Trip', startDate=packed(SOON))
        add('someday', start=2, title='Learn piano')
        add('Paused', type=1, start=2, title='Paused project')
        add('in-paused', start=1, title='Waits', project='Paused')
        add('done', start=1, title='Old win', status=3, stopDate=datetime.combine(PAST, datetime.min.time()).timestamp() + 60, project='P')
        add('dropped', start=1, title='Dropped', status=2, stopDate=datetime.now().timestamp())
        add('bin', start=1, title='Binned', trashed=1)
        add('Gone', type=1, start=1, title='Gone project', trashed=1)
        add('in-gone', start=1, title='Hidden inside', project='Gone')
        add('repeat', start=2, title='Water plants', rt1_recurrenceRule=b'rule')
        self.sql("INSERT INTO TMTaskTag VALUES ('direct', 't-shop'), ('inbox', 't-hot')", "INSERT INTO TMAreaTag VALUES ('Home', 't-hot')")
        patcher = patch.object(NativeObserver, 'local', classmethod(lambda cls, app=None: NativeObserver(self.path)))
        patcher.start()
        self.addCleanup(patcher.stop)
        for target, name, stand_in in ((link_token, 'saved', lambda: True), (link_edits, 'send', self.things_link), (link_edits, 'PAUSE', 0)):
            patcher = patch.object(target, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.links, self.sabotage = [], None
        self.service = self.make_service()

    def things_link(self, service, command, parameters, capability, check):
        """What Things did with each link when tried on a reviewed build."""
        check()
        service.policy.dispatch(capability)
        self.links.append((command, parameters))
        if self.sabotage:
            return self.sabotage(parameters)
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            if parameters.get('duplicate'):
                self.duplicate(db, parameters['id'])
            else:
                item, = json.loads(parameters['data'])
                self.edit_row(db, item['id'], item['attributes'])
            db.commit()

    def edit_row(self, db, id, attributes):
        row = db.execute('SELECT * FROM TMTask WHERE uuid=?', (id,)).fetchone()
        new = {}
        if 'when' in attributes:
            base, _, time = attributes['when'].partition('@')
            today = TODAY.isoformat()
            day = {'today': today, 'evening': today, 'anytime': None, 'someday': None}.get(base, base)
            later = bool(day) and day > today
            packed_time = (int(time[:2]) << 26 | int(time[3:]) << 20) if time else row['reminderTime'] if later else None
            new = {'start': 2 if base == 'someday' or later else 1, 'startDate': packed(date.fromisoformat(day)) if day else None,
                   'startBucket': int(base == 'evening'), 'reminderTime': packed_time}
            low, high = db.execute('SELECT MIN(COALESCE(todayIndex, 0)), MAX(COALESCE("index", 0)) FROM TMTask').fetchone()
            if day == today and base != 'evening' and (row['startBucket'] or row['startDate'] is None):  # comes back on top of Today
                new.update(todayIndex=low - 1, todayIndexReferenceDate=packed(TODAY))
            if base == 'anytime' and row['start'] == 2:  # comes back last in its project
                new['index'] = high + 1
        for key in ('checklist-items', 'append-checklist-items'):
            if key in attributes:
                if key == 'checklist-items':
                    db.execute('DELETE FROM TMChecklistItem WHERE task=?', (id,))
                for entry in attributes[key]:
                    entry, count = entry['attributes'], db.execute('SELECT COUNT(*) FROM TMChecklistItem').fetchone()[0]
                    db.execute('INSERT INTO TMChecklistItem VALUES (?, ?, ?, ?, ?)', (
                        f'n{len(self.links)}-{count}', id, entry['title'], 3 if entry['completed'] else 2 if entry['canceled'] else 0, count + 10))
        total, still_open = db.execute('SELECT COUNT(*), COALESCE(SUM(status = 0), 0) FROM TMChecklistItem WHERE task=?', (id,)).fetchone()
        new.update(checklistItemsCount=total, openChecklistItemsCount=still_open)
        if 'heading-id' in attributes:
            new.update(heading=attributes['heading-id'], project=None, area=None)
        elif 'list-id' in attributes:
            area = db.execute('SELECT 1 FROM TMArea WHERE uuid=?', (attributes['list-id'],)).fetchone()
            new.update(heading=None, project=None if area else attributes['list-id'], area=attributes['list-id'] if area else None)
        if ('heading-id' in attributes or 'list-id' in attributes) and row['start'] == 0:
            new['start'] = 1
        for key, value in new.items():
            db.execute(f'UPDATE TMTask SET "{key}"=? WHERE uuid=?', (value, id))

    def duplicate(self, db, id):
        rows = db.execute('SELECT * FROM TMTask WHERE uuid=? OR (trashed=0 AND (project=? OR heading IN '
                          '(SELECT uuid FROM TMTask WHERE project=?)))', (id, id, id)).fetchall()
        names = {row['uuid']: f'copy{len(self.links)}-{row["uuid"]}' for row in rows}
        for row in rows:
            values = {**dict(row), **{key: names.get(row[key], row[key]) for key in ('uuid', 'project', 'heading')}}
            columns = ', '.join(f'"{key}"' for key in values)
            db.execute(f'INSERT INTO TMTask ({columns}) VALUES ({", ".join("?" * len(values))})', tuple(values.values()))
            db.execute('INSERT INTO TMTaskTag SELECT ?, tags FROM TMTaskTag WHERE tasks=?', (names[row['uuid']], row['uuid']))
            db.execute('INSERT INTO TMChecklistItem SELECT ? || uuid, ?, title, status, "index" FROM TMChecklistItem WHERE task=?',
                       (names[row['uuid']], names[row['uuid']], row['uuid']))

    def sql(self, *statements):
        with closing(sqlite3.connect(self.path)) as db:
            for statement in statements:
                db.execute(*statement) if isinstance(statement, tuple) else db.execute(statement)
            db.commit()

    def add(self, uuid, **fields):
        write(self.path, uuid, **{'creationDate': 0.0, 'userModificationDate': 0.0, **fields})

    def make_service(self, env=None):
        self.calls, self.fail_on, self.unverified = [], None, None
        policy = SessionPolicy(env or {})
        store = self

        def tool(name):
            def run(execution='preview', **arguments):
                from things3_everywhere.permissions import mutation_capability
                capability = mutation_capability('things_' + name, arguments)
                if execution == 'preview':
                    store.previews.append(name)
                    return {'outcome': 'preview', 'execution_blockers': ['APPROVAL_REQUIRED', *store.blockers.get(name, ())]}
                if name == store.fail_on:
                    raise BridgeError('SCRIPT_FAILED', 'no')
                policy.dispatch(capability)
                store.calls.append((name, arguments))
                new = {}
                if name.startswith('create_'):
                    new = {'id': f'new-{len(store.calls)}'}
                return {'outcome': 'accepted_unverified' if name == store.unverified else 'verified', **new}
            return run
        self.previews, self.blockers = [], {}
        names = ('create_task', 'create_task_under_heading', 'create_project', 'create_project_with_headings', 'create_area',
                 'create_tag', 'update_task', 'update_project', 'update_area', 'update_tag', 'complete_task', 'delete_task',
                 'delete_project', 'restore_task', 'restore_project')
        return SimpleNamespace(policy=policy, adapter=SimpleNamespace(), _writes=RLock(), _native=lambda: NativeObserver(self.path), _approval_gate=Lock(),
                               get_selected_tasks=lambda: {'tasks': [{'id': 'inbox'}]}, **{name: tool(name) for name in names})

    def call(self, name, **arguments):
        body, failed = dispatch(self.service, name, arguments)
        self.assertFalse(failed, body)
        return body

    def code(self, name, **arguments):
        body, failed = dispatch(self.service, name, arguments)
        self.assertTrue(failed, body)
        return body['error']['code']

    def ids(self, **filters):
        return {row['id'] for row in self.call('things_find', **filters)['items']}


class FindTests(Store):
    def test_default_is_everything_open_and_visible(self):
        self.assertEqual(self.ids(), {'P', 'direct', 'under', 'inbox', 'today', 'late', 'due', 'soon', 'someday', 'Paused',
                                      'in-paused', 'repeat'})

    def test_lists(self):
        for name, expected in {
                'inbox': {'inbox'}, 'today': {'today', 'late', 'due'}, 'upcoming': {'soon', 'repeat'},
                'someday': {'someday', 'Paused'}, 'anytime': {'P', 'direct', 'under', 'today', 'due'},
                'logbook': {'done', 'dropped'}, 'trash': {'bin', 'Gone'}}.items():
            with self.subTest(list=name):
                self.assertEqual(self.ids(list=name), expected)

    def test_text_ignores_case_and_reads_notes(self):
        self.assertEqual(self.ids(text='BUDGET'), {'direct'})
        self.assertEqual(self.ids(text='trip'), {'soon'})
        self.assertNotIn('notes', self.call('things_find', text='budget')['items'][0])

    def test_inside_is_nested(self):
        self.assertEqual(self.ids(**{'in': 'Work'}), {'P', 'direct', 'under'})
        self.assertEqual(self.ids(**{'in': 'H'}), {'under'})
        self.assertEqual(self.ids(**{'in': 'P', 'types': ['heading']}), {'H'})
        self.assertEqual(self.ids(**{'in': 't-place', 'types': ['tag']}), {'t-shop'})
        self.assertEqual(self.code('things_find', **{'in': 'nope'}), 'ITEM_NOT_FOUND')

    def test_tags_count_inherited_and_nested_like_things(self):
        self.assertEqual(self.ids(tags_all=['hot']), {'inbox', 'today'})
        self.assertEqual(self.ids(tags_all=['Place']), {'direct'})
        self.assertEqual(self.ids(tags_any=['Shop', 'Hot']), {'direct', 'inbox', 'today'})
        self.assertEqual(self.ids(tags_all=['Shop', 'Hot']), set())
        self.assertEqual(self.code('things_find', tags_all=['Typo']), 'TAG_NOT_FOUND', 'a typo is not "no matches"')

    def test_properties_and_dates_combine(self):
        self.assertEqual(self.ids(has=['deadline'], lacks=['parent']), {'due'})
        self.assertEqual(self.ids(has=['checklist']), {'under'})
        self.assertEqual(self.ids(deadline={'from': TODAY.isoformat()}), {'under'})
        self.assertEqual(self.ids(deadline={'to': SOON.isoformat()}), {'under', 'due'})
        self.assertEqual(self.ids(completed={'from': PAST.isoformat(), 'to': PAST.isoformat()}), {'done'})
        self.assertEqual(self.ids(completed={'from': PAST.isoformat()}, status='canceled'), {'dropped'})

    def test_rows_carry_context(self):
        row, = self.call('things_find', text='flyers')['items']
        self.assertEqual((row['heading']['id'], row['project']['title'], row['area']['id'], row['checklist']),
                         ('H', 'Launch', 'Work', '2/3 done'))
        row, = self.call('things_find', text='milk')['items']
        self.assertEqual((row['list'], row['evening']), ('today', True))

    def test_pages_and_sorting(self):
        everything, offset = [], 0
        while offset is not None:
            page = self.call('things_find', limit=5, offset=offset)
            self.assertEqual(page['total'], 12)
            everything += [row['id'] for row in page['items']]
            offset = page['next_offset']
        self.assertEqual((len(everything), len(set(everything))), (12, 12))
        for descending in (False, True):
            rows = self.call('things_find', sort='deadline', descending=descending)['items']
            self.assertEqual([r['id'] for r in rows[:2]], ['under', 'due'] if descending else ['due', 'under'])

    def test_wrong_arguments_say_what_fits_without_repeating_them(self):
        body, _ = dispatch(self.service, 'things_find', {'status': 'private words'})
        self.assertIn('status: one of: open', body['error']['message'])
        self.assertNotIn('private words', str(body))
        for bad in ({'deadline': {'from': '2026-02-31'}}, {'limit': 0}, {'extra': 1}, []):
            self.assertTrue(dispatch(self.service, 'things_find', bad)[1])

    def test_words_match_in_any_order(self):
        self.assertEqual(self.ids(text='budget write'), {'direct'})
        self.assertEqual(self.ids(text='budget milk'), set())

    def test_counts_by_group(self):
        def counts(by, **filters):
            body = self.call('things_find', count_by=by, **filters)
            self.assertEqual(body['items'], [])
            return {row['value']: row['count'] for row in body['groups']}
        self.assertEqual(counts('area', types=['task']), {'Work': 2, 'Home': 1, None: 7})
        self.assertEqual(counts('status', status='any'), {'open': 12, 'completed': 1, 'canceled': 1})
        self.assertEqual(counts('completed', list='logbook'), {PAST.isoformat(): 1, TODAY.isoformat(): 1})
        self.assertEqual(counts('tag', types=['task'], has=['tags']), {'Shop': 1, 'Hot': 1})

    def test_projects_show_open_tasks(self):
        rows = {row['id']: row['open_tasks'] for row in self.call('things_find', types=['project'])['items']}
        self.assertEqual(rows, {'P': 2, 'Paused': 1})
        self.sql("UPDATE TMTask SET status=3 WHERE uuid='in-paused'")
        self.assertEqual(self.ids(types=['project'], lacks=['open_tasks']), {'Paused'}, 'projects with no next step')

    def test_unknown_dates_are_left_out_and_used_ones_are_shown(self):
        self.assertEqual(self.ids(modified={'to': TODAY.isoformat()}), set())
        self.sql(('UPDATE TMTask SET userModificationDate=? WHERE uuid=?', (datetime.now().timestamp(), 'inbox')))
        row, = self.call('things_find', modified={'to': TODAY.isoformat()})['items']
        self.assertEqual((row['id'], row['modified']), ('inbox', TODAY.isoformat()))

    def test_errors_help_to_fix_the_call(self):
        for arguments, words in (({'tags': ['Hot']}, ('"tags" is not an option', 'tags_all or tags_any')),
                                 ({'when': {'from': '27 May'}}, ('YYYY-MM-DD',)), ({'in': 'My area'}, ('not a name',)),
                                 ({'when': {'from': '2030-02-01', 'to': '2030-01-01'}}, ('is after',))):
            body, failed = dispatch(self.service, 'things_find', arguments)
            self.assertTrue(failed)
            for word in words:
                self.assertIn(word, body['error']['message'])
            self.assertNotIn('retry_safe', body['error'], 'correcting a refused call is fine')

    def test_repeating_items_show_how_often_and_their_next_date(self):
        def rule(**fields):
            return plistlib.dumps({'rrv': 4, 'tp': 0, 'fa': 1, 'fu': 256, **fields})
        self.assertEqual(self.call('things_find', has=['repeats'])['items'][0]['repeats'], True, 'an unreadable rule is not guessed at')
        for fields, words in (({}, 'every week'), ({'fu': 16, 'fa': 2}, 'every 2 days'), ({'fu': 8}, 'every month'),
                              ({'fu': 4}, 'every year'), ({'tp': 1}, True), ({'fu': 999}, True), ({'rrv': 5}, True)):
            self.sql(('UPDATE TMTask SET rt1_recurrenceRule=?, rt1_nextInstanceStartDate=? WHERE uuid=?', (rule(**fields), packed(SOON), 'repeat')))
            row, = self.call('things_find', has=['repeats'], when={'from': TODAY.isoformat(), 'to': SOON.isoformat()})['items']
            self.assertEqual((row['repeats'], row['when']), (words, SOON.isoformat()))
        self.sql("UPDATE TMTask SET rt1_instanceCreationPaused=1 WHERE uuid='repeat'")
        self.assertNotIn('when', self.call('things_get', ids=['repeat'])['items'][0], 'a paused one has no next date')

    def test_missing_dates_are_reported_not_counted_as_nothing(self):
        self.assertIn('no modified date', self.call('things_find', modified={'to': TODAY.isoformat()})['note'])
        self.assertNotIn('note', self.call('things_find', deadline={'to': TODAY.isoformat()}), 'having no deadline is normal')

    def test_quiet_projects_by_latest_activity_inside(self):
        stamp = datetime.combine(PAST, datetime.min.time()).timestamp() + 60
        self.sql(('UPDATE TMTask SET userModificationDate=? WHERE uuid=?', (stamp + 86400 * 5, 'under')))
        rows = {row['id']: row.get('last_activity') for row in self.call('things_find', types=['project'], sort='last_activity')['items']}
        self.assertEqual(rows, {'P': TODAY.isoformat(), 'Paused': None})
        self.assertEqual(self.ids(types=['project'], last_activity={'to': PAST.isoformat()}), set())

    def test_leaving_out_tags_and_searching_checklists(self):
        self.assertNotIn('inbox', self.ids(tags_none=['Hot']))
        self.assertNotIn('direct', self.ids(tags_none=['Place']), 'nested tags count, as in tags_all')
        self.assertIn('soon', self.ids(tags_none=['Hot', 'Place']))
        self.sql("INSERT INTO TMChecklistItem VALUES ('c', 'under', 'Paint rollers', 0, 1)")
        row, = self.call('things_find', text='paint flyers')['items']
        self.assertEqual((row['id'], row['matched']), ('under', {'checklist': 'Paint rollers'}))
        self.assertTrue(self.call('things_find', text='waits')['items'][0]['project_not_active'])

    def test_a_project_lists_what_was_finished(self):
        item, = self.call('things_get', ids=['P'])['items']
        self.assertEqual([row['id'] for row in item['closed']], ['done'])

    def test_a_changed_store_schema_is_refused(self):
        self.sql('ALTER TABLE TMTag RENAME COLUMN parent TO other')
        self.assertEqual(self.code('things_find'), 'NATIVE_EVIDENCE_UNAVAILABLE')

    def test_loops_in_damaged_data_end(self):
        self.sql("UPDATE TMTag SET parent='t-shop' WHERE uuid='t-place'")
        self.assertEqual(self.ids(tags_all=['Shop']), {'direct'})


class GetTests(Store):
    def test_any_type_in_one_call(self):
        self.sql("INSERT INTO TMChecklistItem VALUES ('c1', 'under', 'Paper', 3, 1)")
        body = self.call('things_get', ids=['under', 'direct', 'P', 'Home', 't-shop', 'gone'])
        self.assertEqual(body['missing'], ['gone'])
        under, direct, project, area, tag = body['items']
        self.assertEqual(under['checklist'], [{'title': 'Paper', 'status': 'completed'}])
        self.assertEqual(direct['notes'], 'Ask about the Budget')
        self.assertEqual({r['id'] for r in project['contents']}, {'direct', 'under', 'H'})
        self.assertEqual((project['open_items'], project['closed_items']), (3, 1))
        self.assertEqual([r['id'] for r in area['contents']], ['today'])
        self.assertEqual(tag['used_by'], {'tasks': 1, 'projects': 0})

    def test_trash_and_selection(self):
        binned, hidden = self.call('things_get', ids=['bin', 'in-gone'])['items']
        self.assertEqual(binned['list'], 'trash')
        self.assertIn('hidden', hidden)
        self.assertEqual(self.call('things_get', selected=True)['items'][0]['id'], 'inbox')
        for bad in ({}, {'ids': ['P'], 'selected': True}):
            self.assertEqual(self.code('things_get', **bad), 'INVALID_INPUT')


def create(kind, title, **more):
    fields = {'title': title, **more.pop('fields', {})}
    return {'action': 'create', 'type': kind, 'fields': fields, **more}


class ChangeTests(Store):
    def setUp(self):
        super().setUp()
        self.approver = SoftwareApprover()
        self.approvals = Approvals(self.approver, folder=temp_folder(self))

    def apply(self, *steps):
        planned = assistant.plan(self.service, {'steps': list(steps)}, self.approvals)
        self.assertEqual(self.calls, [], 'planning never writes')
        return assistant.apply(self.service, planned['plan_id'], self.approvals)

    def test_later_steps_use_what_earlier_ones_create(self):
        result = self.apply(create('area', 'Travel', ref='area'), create('project', 'Trip', ref='trip', **{'in': '$area'}),
                            create('task', 'Costs $trip', **{'in': '$trip'}),
                            {'action': 'update', 'id': 'inbox', 'in': '$trip'})
        self.assertEqual(result['outcome'], 'completed')
        self.assertEqual(self.calls, [
            ('create_area', {'fields': {'title': 'Travel'}}),
            ('create_project', {'fields': {'title': 'Trip'}, 'area_id': 'new-1'}),
            ('create_task', {'fields': {'title': 'Costs $trip'}, 'destination': {'kind': 'project', 'id': 'new-2'}}),
            ('update_task', {'id': 'inbox', 'fields': {'project_id': 'new-2'}})])
        self.assertEqual(len(self.approver.prompts), 1, 'one approval for the whole list')
        self.assertEqual([row['text'] for row in self.approver.prompts[0]['view']['rows']], [
            'Create area "Travel"', 'Create project "Trip" in area "Travel"', 'Create task "Costs $trip" in project "Trip"',
            'Update task "Call plumber": move from Inbox to project "Trip"'])

    def test_many_fields_become_ordered_single_writes(self):
        self.apply({'action': 'update', 'id': 'direct', 'in': 'Paused',
                    'fields': {'status': 'completed', 'when': 'someday', 'title': 'New', 'tags': []}})
        self.assertEqual([(name, args.get('fields')) for name, args in self.calls], [
            ('update_task', {'project_id': 'Paused'}), ('update_task', {'title': 'New'}), ('update_task', {'tags': []}),
            ('update_task', {'when': 'someday'}), ('complete_task', None)])
        self.calls.clear()
        self.apply({'action': 'update', 'id': 'done', 'fields': {'title': 'Again', 'status': 'open'}})
        self.assertEqual([args['fields'] for _, args in self.calls], [{'status': 'open'}, {'title': 'Again'}])

    def test_each_kind_of_step_reaches_the_right_tool(self):
        cases = [
            (create('task', 'x', **{'in': 'H'}), ['create_task_under_heading']),
            (create('task', 'x', **{'in': 'inbox'}), ['create_task']),
            (create('project', 'x', items=[{'type': 'heading', 'title': 'A'}, {'type': 'task', 'title': 'B'}]), ['create_project_with_headings']),
            (create('project', 'x', fields={'notes': 'n', 'when': 'someday'}, **{'in': 'Home'}), ['create_project', 'update_project', 'update_project']),
            (create('area', 'x', fields={'tags': ['Hot']}), ['create_area', 'update_area']),
            (create('tag', 'x', **{'in': 't-hot'}), ['create_tag', 'update_tag']),
            ({'action': 'update', 'id': 'P', 'in': None}, ['update_project']),
            ({'action': 'update', 'id': 'Home', 'fields': {'title': 'House'}}, ['update_area']),
            ({'action': 'update', 'id': 't-hot', 'in': 't-place'}, ['update_tag']),
            ({'action': 'update', 'id': 'today', 'in': None}, ['update_task']),
            ({'action': 'delete', 'id': 'P'}, ['delete_project']), ({'action': 'restore', 'id': 'bin'}, ['restore_task'])]
        for step, expected in cases:
            with self.subTest(step=step):
                self.calls.clear()
                self.assertEqual(self.apply(step)['outcome'], 'completed')
                self.assertEqual([name for name, _ in self.calls], expected)

    def test_the_window_states_consequences(self):
        def text(step):
            return self.call('things_change', steps=[step])['changes'][0]['change']
        self.assertEqual(text({'action': 'delete', 'id': 'P'}),
                         "Delete project \"Launch\" in area \"Work\", with 3 tasks and 1 heading inside (moves to Things' Trash)")
        self.assertEqual(text({'action': 'update', 'id': 'P', 'fields': {'status': 'completed'}}),
                         'Complete project "Launch" with its 2 open tasks')
        self.assertIn('(on 1 task and 0 projects)', text({'action': 'update', 'id': 't-shop', 'fields': {'title': 'Store'}}))
        self.assertIn('checklist', text(create('task', 'x', fields={'checklist': ['a', 'b']})))

    def test_impossible_steps_are_refused_with_the_reason(self):
        for step, code in (
                (create('heading', 'x'), 'INVALID_INPUT'), (create('task', 'x', **{'in': 't-hot'}), 'UNSUPPORTED_OPERATION'),
                ({'action': 'update', 'id': 'P', 'in': 'H'}, 'UNSUPPORTED_OPERATION'),
                ({'action': 'update', 'id': 'P', 'fields': {'checklist': ['a']}}, 'UNSUPPORTED_FIELD'),
                ({'action': 'update', 'id': 'direct', 'fields': {'checklist': ['a'], 'add_checklist': ['b']}}, 'INVALID_INPUT'),
                ({'action': 'copy', 'id': 'repeat'}, 'RECURRENCE_UNSAFE'), ({'action': 'copy', 'id': 'Home'}, 'UNSUPPORTED_OPERATION'),
                ({'action': 'copy', 'ids': ['direct']}, 'INVALID_INPUT'), ({'action': 'copy', 'id': 'bin'}, 'IN_TRASH'),
                ({'action': 'delete', 'id': 'Home'}, 'UNSUPPORTED_OPERATION'), ({'action': 'delete', 'id': 'nope'}, 'ITEM_NOT_FOUND'),
                ({'action': 'update', 'id': 'direct'}, 'INVALID_INPUT'), ({'action': 'delete', 'id': 'P', 'fields': {'title': 'x'}}, 'INVALID_INPUT'),
                (create('task', 'x', **{'in': '$later'}), 'INVALID_INPUT'), (create('task', 'x', id='P'), 'INVALID_INPUT'),
                (create('task', 'x', ref='new'), 'INVALID_INPUT'), (create('project', 'x', fields={'checklist': ['a']}), 'UNSUPPORTED_FIELD')):
            with self.subTest(step=step):
                self.assertEqual(self.code('things_change', steps=[step]), code)
        self.assertEqual(self.calls, [])

    def changes(self, *steps):
        return [row['change'] for row in self.call('things_change', steps=list(steps))['changes']]

    def test_descriptions_count_what_earlier_steps_did(self):
        close = {'action': 'update', 'id': 'P', 'fields': {'status': 'completed'}}
        self.assertEqual(self.changes({'action': 'update', 'ids': ['direct', 'under'], 'in': 'Paused'}, close)[-1], 'Complete project "Launch"')
        self.assertEqual(self.changes({'action': 'update', 'id': 'direct', 'fields': {'status': 'completed'}}, close)[-1],
                         'Complete project "Launch" with its 1 open task')
        self.assertEqual(self.changes(create('task', 'New', **{'in': 'P'}), close)[-1], 'Complete project "Launch" with its 3 open tasks')
        self.assertIn('"Renamed"', self.changes(
            {'action': 'update', 'id': 'P', 'fields': {'title': 'Renamed'}}, {'action': 'delete', 'id': 'P'})[-1])

    def test_steps_that_contradict_earlier_ones_are_refused(self):
        bin_it = {'action': 'delete', 'id': 'direct'}
        self.assertEqual(self.code('things_change', steps=[bin_it, {'action': 'update', 'id': 'direct', 'fields': {'title': 'x'}}]), 'IN_TRASH')
        self.assertEqual(self.code('things_change', steps=[{'action': 'delete', 'id': 'P'}, create('task', 'x', **{'in': 'P'})]), 'IN_TRASH')
        self.assertEqual(self.changes(bin_it, {'action': 'restore', 'id': 'direct'})[1], 'Put back task "Write brief" from Trash')
        self.assertEqual(self.code('things_change', steps=[create('tag', 'A'), create('tag', 'a')]), 'TAG_NAME_EXISTS')

    def test_what_things_would_refuse_or_drop_is_caught_first(self):
        for step, code in (
                (create('task', 'x', fields={'tags': ['Nope']}), 'TAG_NOT_FOUND'),
                (create('project', 'x', items=[{'type': 'task', 'title': 'y', 'tags': ['Nope']}]), 'TAG_NOT_FOUND'),
                ({'action': 'update', 'id': 'inbox', 'fields': {'add_tags': ['Nope']}}, 'TAG_NOT_FOUND'),
                (create('task', 'x', fields={'when': '2020-01-01'}), 'INVALID_INPUT'),
                ({'action': 'update', 'id': 'repeat', 'fields': {'title': 'x'}}, 'RECURRENCE_UNSAFE'),
                ({'action': 'update', 'id': 'direct', 'in': None}, 'INVALID_INPUT'), ({'action': 'restore', 'id': 'direct'}, 'INVALID_INPUT'),
                ({'action': 'update', 'id': 'inbox', 'fields': {'tags': [], 'add_tags': ['Hot']}}, 'INVALID_INPUT'),
                ({'action': 'delete', 'ids': ['inbox'], 'id': 'inbox'}, 'INVALID_INPUT'),
                (create('task', 'x', fields={'add_tags': ['Hot']}), 'UNSUPPORTED_FIELD')):
            with self.subTest(step=step):
                self.assertEqual(self.code('things_change', steps=[step]), code)

    def test_a_new_project_shows_what_is_inside(self):
        text, = self.changes(create('project', 'Trip', items=[{'type': 'heading', 'title': 'Before'}, {
            'type': 'task', 'title': 'Book', 'deadline': SOON.isoformat(), 'tags': ['Hot']}]))
        self.assertEqual(text, f'Create project "Trip" with 1 heading and 1 task\n• Before: Book (deadline {said(SOON)}; tags Hot)')

    def test_one_change_to_many_items_lists_each(self):
        result = self.apply({'action': 'update', 'ids': ['inbox', 'today', 'due'], 'fields': {'add_tags': ['Shop']}})
        self.assertEqual([r['id'] for r in result['results']], ['inbox', 'today', 'due'])
        self.assertEqual([args['fields']['tags'] for _, args in self.calls], [['Hot', 'Shop'], ['Shop'], ['Shop']])
        self.assertEqual([row['text'] for row in self.approver.prompts[0]['view']['rows']],
                         [f'Update task "{title}": add tags Shop' for title in ('Call plumber', 'Buy milk', 'Pay rent')])

    def test_partial_edits_keep_what_changed_while_waiting_for_approval(self):
        sign = self.approver.approve

        def edit_meanwhile(*args, **kwargs):
            self.sql("UPDATE TMTask SET notes='Edited in Things' WHERE uuid='direct'", "INSERT INTO TMTaskTag VALUES ('direct', 't-hot')")
            return sign(*args, **kwargs)
        self.approver.approve = edit_meanwhile
        self.apply({'action': 'update', 'id': 'direct', 'fields': {'append_notes': 'And this', 'remove_tags': ['Shop']}})
        self.assertEqual([args['fields'] for _, args in self.calls], [{'notes': 'Edited in Things\nAnd this'}, {'tags': ['Hot']}])

    def test_descriptions_give_old_and_new_values(self):
        def text(id, **step):
            return self.changes({'action': 'update', 'id': id, **step})[0].partition(': ')[2]
        later = TODAY + timedelta(days=9)
        self.assertEqual(text('under', fields={'deadline': later.isoformat()}), f'move deadline from {said(SOON)} to {said(later)}')
        self.assertEqual(text('under', fields={'deadline': None}), f'clear deadline (was {said(SOON)})')
        self.assertEqual(text('soon', fields={'when': later.isoformat()}), f'schedule for {said(later)} (was {said(SOON)})')
        self.assertEqual(text('someday', fields={'when': 'today'}), 'move to Today (was Someday)')
        self.assertEqual(text('direct', fields={'tags': ['Hot']}), 'set tags to Hot (was Shop)')
        self.assertEqual(text('direct', fields={'notes': 'New'}), 'replace notes with "New"')
        self.assertEqual(text('Paused', **{'in': 'Work'}), 'move to area "Work"')
        self.assertEqual(text('P', **{'in': 'Home'}), 'move from area "Work" to area "Home"')
        self.assertEqual(text('under', **{'in': 'Paused'}), 'move from heading "Later" in project "Launch" to project "Paused project"')
        self.assertIn(f'(after its deadline, {said(PAST)})', text('due', fields={'when': SOON.isoformat()}))
        self.assertEqual(self.changes(create('task', 'x', **{'in': 'H'})), ['Create task "x" under heading "Later" in project "Launch"'])
        self.assertEqual(self.changes(create('task', 'x', fields={'when': 'someday', 'checklist': ['a', 'b']})),
                         ['Create task "x", not in a project or area (in Someday; checklist: a, b)'])

    def test_what_is_already_so_is_said_and_not_written(self):
        result = self.apply({'action': 'update', 'ids': ['direct', 'inbox'], 'fields': {'add_tags': ['Hot']}},
                            {'action': 'update', 'id': 'P', 'in': 'Work', 'fields': {'title': 'Launch', 'status': 'open', 'deadline': None}})
        self.assertEqual([args['id'] for _, args in self.calls], ['direct'])
        self.assertEqual([r['outcome'] for r in result['results']], ['verified', 'unchanged', 'unchanged'])
        self.assertEqual(result['results'][1]['change'], 'No change to task "Call plumber" [already tagged Hot]')
        self.assertEqual(len(self.approver.prompts[0]['view']['rows']), 1, 'only real changes are put to the person')
        self.calls.clear()
        result = self.apply({'action': 'update', 'id': 'inbox', 'in': 'inbox'})
        self.assertEqual((result['results'][0]['outcome'], self.calls), ('unchanged', []))
        self.assertEqual(len(self.approver.prompts), 1)

    def test_a_name_already_in_use_is_pointed_out(self):
        self.assertEqual(self.changes(create('task', 'buy MILK!')),
                         ['Create task "buy MILK!" in Inbox [an open task with this name already exists in area "Home"]'])
        self.assertIn('already exists', self.changes(create('task', 'New'), create('task', 'new'))[1], 'also within one request')
        self.assertNotIn('already', self.changes(create('task', 'Old win'))[0], 'finished ones do not count')
        self.assertIn('[there is already an open task "Call plumber" in Inbox]', self.changes(create('task', 'Call the plumber'))[0])
        self.assertNotIn('already', self.changes(create('task', 'Milk'))[0], 'one shared word is not enough')

    def test_one_task_per_date(self):
        days = [(TODAY + timedelta(days=n)).isoformat() for n in (1, 3)]
        lines = self.changes(create('task', 'Italian', dates=days, **{'in': 'P'}))
        self.assertEqual(lines, ['Create 2 separate tasks "Italian" in project "Launch" (one on each date below)\n• '
                                 + '\n• '.join(said(date.fromisoformat(d)) for d in days)])
        self.assertIn('not active yet', self.changes(create('task', 'Italian', dates=days, **{'in': 'Paused'}))[0])
        result = self.apply(create('task', 'Italian', dates=days))
        self.assertEqual([r['id'] for r in result['results']], ['new-1', 'new-2'])
        self.assertEqual(len(self.approver.prompts[0]['view']['rows']), 1, 'one row that lists every date')
        self.assertEqual([args['fields']['when'] for _, args in self.calls], days)
        self.assertEqual(len(self.approver.prompts), 1)
        for step in (create('project', 'x', dates=days), create('task', 'x', dates=days, ref='r'),
                     create('task', 'x', fields={'when': 'today'}, dates=days), create('task', 'x', dates=['2020-01-01'])):
            self.assertEqual(self.code('things_change', steps=[step]), 'INVALID_INPUT')

    def test_reminders_on_new_tasks(self):
        when = SOON.isoformat() + '@14:00'
        self.assertEqual(self.changes(create('task', 'x', fields={'when': when})),
                         [f'Create task "x", not in a project or area (starts {said(SOON)}, reminder at 14:00)'])
        for bad in ('someday@10:00', SOON.isoformat() + '@25:00', SOON.isoformat() + '@9:00', 'today@00:00'):
            self.assertEqual(self.code('things_change', steps=[create('task', 'x', fields={'when': bad})]), 'INVALID_INPUT', bad)

    # edits through Things' links -----------------------------------------------

    def one(self, id):
        return self.call('things_get', ids=[id])['items'][0]

    def edit(self, id, fields=None, **step):
        result = self.apply({'action': 'update', 'id': id, **({'fields': fields} if fields else {}), **step})
        self.assertEqual(result['outcome'], 'completed', result)
        return self.one(id)

    def test_an_existing_item_takes_any_start_a_new_one_does(self):
        day, later = SOON.isoformat(), (SOON + timedelta(days=2)).isoformat()
        for id in ('direct', 'P'):
            for when, expected in ((day + '@14:30', (day, '14:30', None)), (later, (later, '14:30', None)), ('evening', (TODAY.isoformat(), None, True)),
                                   ('evening@23:59', (TODAY.isoformat(), '23:59', True)), ('today', (TODAY.isoformat(), None, None)),
                                   (day + '@09:05', (day, '09:05', None)), ('someday', (None, None, None))):
                with self.subTest(id=id, when=when):
                    item = self.edit(id, {'when': when})
                    self.assertEqual((item.get('when'), item.get('reminder'), item.get('evening')), expected)

    def test_what_happens_to_a_reminder_is_said(self):
        day, later = SOON.isoformat(), (SOON + timedelta(days=2)).isoformat()
        self.sql(f"UPDATE TMTask SET reminderTime={14 << 26 | 30 << 20} WHERE uuid='soon'")

        def text(when):
            return self.changes({'action': 'update', 'id': 'soon', 'fields': {'when': when}})[0].partition(': ')[2]
        self.assertTrue(text(later).endswith('keeping its 14:30 reminder'))
        self.assertTrue(text('anytime').endswith('dropping its 14:30 reminder'))
        self.assertTrue(text(day + '@15:00').endswith('(its reminder was at 14:30)'))
        self.assertIn('[already scheduled for', self.changes({'action': 'update', 'id': 'soon', 'fields': {'when': day + '@14:30'}})[0])

    def test_checklists_can_be_edited_in_part_or_whole(self):
        def state(item):
            return [(c['title'], c['status']) for c in item.get('checklist', ())]
        self.assertEqual(state(self.edit('direct', {'checklist': ['a', {'title': 'b', 'status': 'completed'}, 'c']})),
                         [('a', 'open'), ('b', 'completed'), ('c', 'open')])
        item = self.edit('direct', {'edit_checklist': [{'item': 'a', 'status': 'completed'}, {'item': 'c', 'title': 'C2'}], 'add_checklist': ['d']})
        self.assertEqual(state(item), [('a', 'completed'), ('b', 'completed'), ('C2', 'open'), ('d', 'open')])
        self.assertEqual(state(self.edit('direct', {'checklist': ['d', 'b']})), [('d', 'open'), ('b', 'completed')], 'reordering keeps ticks')
        self.assertIn('append-checklist-items', str(self.edit('direct', {'add_checklist': ['e']}) and self.links[-1]), 'adding leaves the rest alone')
        self.assertEqual(state(self.edit('direct', {'edit_checklist': [{'item': 'd', 'remove': True}]})), [('b', 'completed'), ('e', 'open')])
        self.edit('direct', {'checklist': None})
        self.assertEqual(self.code('things_change', steps=[{'action': 'update', 'id': 'direct', 'fields': {
            'edit_checklist': [{'item': 'nope', 'status': 'completed'}]}}]), 'CHECKLIST_ITEM_NOT_FOUND')
        self.edit('direct', {'checklist': ['same', 'same']})
        self.assertEqual(self.code('things_change', steps=[{'action': 'update', 'id': 'direct', 'fields': {
            'edit_checklist': [{'item': 'same', 'status': 'completed'}]}}]), 'CHECKLIST_ITEM_AMBIGUOUS')

    def test_checklist_changes_read_plainly(self):
        self.sql("INSERT INTO TMChecklistItem VALUES ('c1', 'under', 'Paper', 3, 1), ('c2', 'under', 'Ink', 0, 2)")

        def text(**fields):
            return self.changes({'action': 'update', 'id': 'under', 'fields': fields})[0].partition(': ')[2]
        self.assertEqual(text(edit_checklist=[{'item': 'Ink', 'status': 'completed'}], add_checklist=['Glue']),
                         'tick checklist item "Ink", add to checklist: Glue')
        self.assertEqual(text(checklist=['Ink']), 'replace checklist: \u2610 Ink (takes out Paper)')
        self.assertIn('[already with that checklist]', self.changes({'action': 'update', 'id': 'under', 'fields': {'checklist': ['Paper', 'Ink']}})[0])

    def test_a_partial_checklist_edit_uses_what_is_there_when_it_runs(self):
        self.sql("INSERT INTO TMChecklistItem VALUES ('c1', 'under', 'Paper', 0, 1)")
        steps = [{'action': 'update', 'id': 'inbox', 'fields': {'when': 'evening'}},
                 {'action': 'update', 'id': 'under', 'fields': {'add_checklist': ['Ink']}}]
        original = self.edit_row

        def also_added_by_hand(db, id, attributes):
            original(db, id, attributes)
            if id == 'inbox':
                db.execute("INSERT INTO TMChecklistItem VALUES ('c9', 'under', 'By hand', 3, 2)")
        with patch.object(self, 'edit_row', also_added_by_hand):
            self.assertEqual(self.apply(*steps)['outcome'], 'completed')
        with NativeObserver(self.path).snapshot() as db:
            self.assertEqual([(c['title'], c['status']) for c in db.checklist('under')], [('Paper', 0), ('By hand', 3), ('Ink', 0)])

    def test_moves_that_scripting_cannot_make(self):
        self.sql(f"UPDATE TMTask SET reminderTime={9 << 26} WHERE uuid='soon'")
        for id, place, expected in (('inbox', 'H', ('H', 'P', 'Work')), ('direct', 'H', ('H', 'P', 'Work')), ('under', 'Paused', (None, 'Paused', None)),
                                    ('soon', 'H', ('H', 'P', 'Work')), ('soon', 'Home', (None, None, 'Home'))):
            with self.subTest(id=id, place=place):
                item = self.edit(id, **{'in': place})
                self.assertEqual(tuple(item.get(key, {}).get('id') for key in ('heading', 'project', 'area')), expected)
        self.assertEqual(self.one('soon')['reminder'], '09:00', 'a move keeps the date and reminder')
        self.assertIn('already in heading', self.changes({'action': 'update', 'id': 'inbox', 'in': 'H'})[0])

    def test_copy_then_change_works_for_tasks_and_projects(self):
        self.sql("INSERT INTO TMChecklistItem VALUES ('c1', 'under', 'Paper', 3, 1)")
        text, _ = self.changes({'action': 'copy', 'id': 'P', 'ref': 'c', 'fields': {'title': 'Relaunch', 'when': 'evening'}},
                               create('task', 'Extra', **{'in': '$c'}))
        self.assertEqual(text, 'Copy project "Launch" in area "Work", with 3 tasks (1 already closed) and 1 heading inside; '
                               'then on the copy: rename to "Relaunch", move to This Evening (was Anytime)')
        result = self.apply({'action': 'copy', 'id': 'P', 'ref': 'c', 'fields': {'when': 'evening'}}, create('task', 'Extra', **{'in': '$c'}))
        self.assertEqual(result['outcome'], 'completed', result)
        id = result['results'][0]['id']
        self.assertNotEqual(id, 'P')
        self.assertTrue(self.one(id)['evening'])
        self.assertNotIn('evening', self.one('P'))
        self.assertEqual(self.calls[-1][1]['destination'], {'kind': 'project', 'id': id})
        self.calls.clear()
        result = self.apply({'action': 'copy', 'id': 'under', 'in': 'Paused', 'fields': {'add_checklist': ['Ink']}})
        self.assertEqual(self.one(result['results'][0]['id'])['project']['id'], 'Paused')
        self.assertEqual(self.one('under')['project']['id'], 'P')

    def test_renaming_a_copy_does_not_warn_about_its_original(self):
        text, = self.changes({'action': 'copy', 'id': 'P', 'fields': {'title': 'Launch two'}})
        self.assertNotIn('already', text.partition('then on the copy')[2])

    def test_a_link_that_does_something_else_is_never_called_done(self):
        when = {'action': 'update', 'id': 'direct', 'fields': {'when': 'evening'}}
        for sabotage in (lambda p: None, lambda p: self.sql("UPDATE TMTask SET start=1, startBucket=1, startDate=%d, title='other' "
                                                            "WHERE uuid='direct'" % packed(TODAY))):
            self.sabotage = sabotage
            result = self.apply(when, {'action': 'delete', 'id': 'inbox'})
            self.assertEqual((result['outcome'], result['results'][0]['error']['code'], result['results'][1]['outcome']),
                             ('stopped', 'WRITE_UNVERIFIED', 'not_attempted'))
        for sabotage in (lambda p: None, lambda p: self.sql("INSERT INTO TMTask (uuid, type, status, trashed, title) VALUES ('odd', 0, 0, 0, 'x')")):
            self.sabotage = sabotage
            result = self.apply({'action': 'copy', 'id': 'inbox'})
            self.assertEqual(result['results'][0]['error']['code'], 'WRITE_UNVERIFIED')
        self.assertNotIn('delete_task', [name for name, _ in self.calls])

    def test_a_lost_confirmation_is_settled_by_what_is_stored(self):
        lost = BridgeError('WRITE_UNCERTAIN', 'synthetic', outcome='unknown')
        steps = ({'action': 'update', 'id': 'direct', 'fields': {'when': 'evening'}}, {'action': 'copy', 'id': 'under'})
        for step in steps:
            for happened in (False, True):
                with self.subTest(step=step, happened=happened):
                    self.links.clear()
                    self.sabotage = None if happened else lambda parameters: None

                    def link(*arguments):
                        self.things_link(*arguments)
                        return lost
                    with patch.object(link_edits, 'send', link):
                        result = self.apply(step)
                    self.assertEqual(result['outcome'], 'completed' if happened else 'stopped')
                    if not happened:
                        self.assertEqual(result['results'][0]['error']['code'], 'WRITE_UNCERTAIN')
                    self.assertEqual(len(self.links), 1, 'never sent twice')

    def test_without_the_token_nothing_is_written_and_the_rest_still_works(self):
        with patch.object(link_token, 'saved', lambda: False):
            plain = {'action': 'update', 'id': 'inbox', 'fields': {'title': 'New name'}}
            body, _ = dispatch(self.service, 'things_change', {'steps': [plain, {'action': 'update', 'id': 'direct', 'fields': {'when': 'evening'}}]})
            self.assertEqual(body['error']['code'], 'TOKEN_MISSING')
            self.assertIn('Step 2', body['error']['message'])
            self.assertEqual(self.apply(plain)['outcome'], 'completed')
        self.assertEqual(self.links, [])

    def test_new_items_can_start_ticked_and_projects_in_the_evening(self):
        steps = [create('task', 'x', fields={'checklist': ['a', {'title': 'b', 'status': 'completed'}]}),
                 create('project', 'y', fields={'when': 'evening'}, items=[{'type': 'task', 'title': 'z'}])]
        self.assertIn('checklist: \u2610 a, \u2611 b', self.changes(*steps)[0])
        body = self.call('things_change', steps=steps)
        self.assertEqual(body['capabilities'], ['create_projects', 'create_tasks', 'edit_projects', 'edit_tasks'])

    def test_duplicate_names_within_one_request_are_all_noticed(self):
        lines = self.changes(create('task', 'Same thing'), create('task', 'Other'), create('task', 'Same thing'))
        self.assertIn('already exists', lines[2])

    # copies of repeating tasks ---------------------------------------------------

    def test_a_copy_can_be_changed_and_its_schedule_cannot(self):
        self.add('now', start=1, title='Water plants', startDate=packed(TODAY), rt1_repeatingTemplate='repeat', leavesTombstone=1)
        rows = {row['id']: row for row in self.call('things_find', has=['repeats'])['items']}
        self.assertEqual({id: row['repeat_role'] for id, row in rows.items()}, {'repeat': 'schedule', 'now': 'copy'})
        self.assertEqual(self.changes({'action': 'update', 'id': 'now', 'fields': {'status': 'completed'}})[0],
                         'Complete task "Water plants" (this copy only; it keeps repeating)')
        self.assertTrue(self.changes({'action': 'delete', 'id': 'now'})[0].endswith('(this copy only; it keeps repeating)'))
        body, _ = dispatch(self.service, 'things_change', {'steps': [{'action': 'update', 'id': 'repeat', 'fields': {'status': 'completed'}}]})
        self.assertEqual(body['error']['code'], 'RECURRENCE_UNSAFE')
        self.assertIn('use its open copy: now.', body['error']['message'])
        self.assertEqual(self.code('things_change', steps=[{'action': 'copy', 'id': 'now'}]), 'RECURRENCE_UNSAFE')

    def test_link_edits_of_a_copy_must_leave_its_schedule_alone(self):
        self.add('now', start=1, title='Water plants', startDate=packed(TODAY), rt1_repeatingTemplate='repeat')
        self.assertTrue(self.edit('now', {'when': 'evening'})['evening'])
        self.sabotage = lambda parameters: self.sql("UPDATE TMTask SET startBucket=1 WHERE uuid='now'",
                                                    "UPDATE TMTask SET rt1_recurrenceRule=x'01' WHERE uuid='repeat'")
        self.sql("UPDATE TMTask SET startBucket=0 WHERE uuid='now'")
        result = self.apply({'action': 'update', 'id': 'now', 'fields': {'when': 'evening'}})
        self.assertEqual(result['results'][0]['error']['code'], 'WRITE_UNVERIFIED')

    # putting items in order ------------------------------------------------------

    def today_list(self):
        return [row['id'] for row in self.call('things_find', list='today')['items'] if not row.get('evening')]

    def fill_today(self):
        for number, id in enumerate('abcd'):
            self.add(id, start=1, title=id.upper(), startDate=packed(TODAY), todayIndex=number, todayIndexReferenceDate=packed(TODAY))
        self.sql('UPDATE TMTask SET todayIndexReferenceDate=%d WHERE uuid IN (\'late\', \'due\')' % packed(PAST))

    def reorder(self, *ids, place='today'):
        return {'action': 'reorder', 'in': place, 'ids': list(ids)}

    def test_today_is_put_in_order_and_the_rest_keeps_its_own(self):
        self.fill_today()
        self.sql('UPDATE TMTask SET reminderTime=%d WHERE uuid=\'c\'' % (9 << 26))
        self.assertEqual(self.today_list(), ['a', 'b', 'c', 'd', 'due', 'late'])
        text, = self.changes(self.reorder('c', 'a'))
        self.assertEqual(text, 'Put these first in Today, in this order:\n• "C"\n• "A"')
        self.assertEqual(self.apply(self.reorder('c', 'a'))['outcome'], 'completed')
        self.assertEqual(self.today_list(), ['c', 'a', 'b', 'd', 'due', 'late'])
        self.assertEqual(len(self.links), 2, 'only what has to move is moved')
        self.assertEqual(self.one('c')['reminder'], '09:00')
        self.assertEqual(self.apply(self.reorder('c', 'a'))['results'][0]['outcome'], 'unchanged')

    def test_every_order_of_a_project_comes_out_right(self):
        from itertools import permutations
        self.add('Q', type=1, start=1, title='Queue')
        for number, id in enumerate('wxyz'):
            self.add(id, start=1, title=id, project='Q', index=number)
        self.add('q-later', start=2, title='later', project='Q', startDate=packed(SOON), index=-5)
        for wanted in permutations('wxyz', 2):
            before = [r['id'] for r in self.call('things_find', **{'in': 'Q'})['items'] if r['id'] != 'q-later']
            self.assertEqual(self.apply(self.reorder(*wanted, place='Q'))['outcome'], 'completed')
            after = [r['id'] for r in self.call('things_find', **{'in': 'Q'})['items'] if r['id'] != 'q-later']
            self.assertEqual(after, [*wanted, *(id for id in before if id not in wanted)])

    def test_a_heading_is_put_in_order(self):
        self.add('under2', start=1, title='Fold flyers', heading='H', index=5)
        self.assertIn('Put "Fold flyers" first in heading "Later" in project "Launch"', self.changes(self.reorder('under2', place='H'))[0])
        self.assertEqual(self.apply(self.reorder('under2', place='H'))['outcome'], 'completed')

    def test_a_past_start_is_said_to_become_today(self):
        self.fill_today()
        self.assertIn('(start date becomes today: "Pay rent", "Started already")', self.changes(self.reorder('late', 'due'))[0])
        self.assertEqual(self.apply(self.reorder('late', 'due'))['outcome'], 'completed')
        self.assertEqual(self.today_list()[:2], ['late', 'due'])

    def test_something_new_or_just_moved_can_go_first_today(self):
        self.fill_today()
        steps = [{'action': 'update', 'id': 'c', 'fields': {'when': 'today@23:59'}}, self.reorder('b', 'c')]
        self.assertEqual(self.apply(*steps)['outcome'], 'completed')
        self.assertEqual(self.today_list()[:2], ['b', 'c'])
        self.changes(create('task', 'new', ref='n', fields={'when': 'today'}), self.reorder('$n', 'b'))

    def test_what_cannot_be_put_in_order_is_refused_before_anything_moves(self):
        self.fill_today()
        self.add('dated', start=1, title='Dated', project='P', startDate=packed(TODAY), index=-9)
        for step in (self.reorder('today'), self.reorder('soon'), self.reorder('inbox', place='P'), self.reorder('direct', place='P'),
                     self.reorder('a', place='Home'), self.reorder('in-gone', place='Gone'), self.reorder('a', place='inbox'),
                     self.reorder('a', place=None), {'action': 'reorder', 'ids': ['a']}, {'action': 'reorder', 'in': 'today'},
                     self.reorder('repeat'), {**self.reorder('a'), 'fields': {'title': 'x'}}):
            with self.subTest(step=step):
                self.code('things_change', steps=[step])
        self.code('things_change', steps=[create('project', 'new', ref='n'), self.reorder('direct', place='$n')])
        self.code('things_change', steps=[create('task', 'new', **{'in': 'P'}), self.reorder('direct', place='P')])
        self.assertEqual(self.links, [])

    def test_an_interrupted_move_names_the_item_and_is_never_repeated(self):
        self.fill_today()
        real = self.edit_row
        self.edit_row = lambda db, id, attributes: real(db, id, attributes) if attributes['when'].startswith('evening') else None
        result = self.apply(self.reorder('d'), {'action': 'delete', 'id': 'inbox'})
        entry = result['results'][0]
        self.assertEqual((result['outcome'], entry['id'], entry['error']['code'], len(self.links)), ('stopped', 'd', 'WRITE_UNVERIFIED', 2))
        self.assertIn('left in This Evening', entry['note'])
        self.assertEqual(result['results'][1]['outcome'], 'not_attempted')

    def test_coming_back_to_the_wrong_position_is_not_called_done(self):
        self.fill_today()
        real = self.edit_row

        def misplaced(db, id, attributes):
            real(db, id, attributes)
            db.execute('UPDATE TMTask SET todayIndex=99 WHERE uuid=?', (id,))
        self.edit_row = misplaced
        self.assertEqual(self.apply(self.reorder('d'))['results'][0]['error']['code'], 'WRITE_UNVERIFIED')

    def test_asking_for_a_repeat_says_what_to_do_instead(self):
        body, _ = dispatch(self.service, 'things_change', {'steps': [create('task', 'x', fields={'repeats': 'weekly'})]})
        self.assertIn('Items > Repeat', body['error']['message'])
        self.assertIn('"dates"', body['error']['message'])

    def test_a_slow_check_is_asked_once_more(self):
        asked = []

        def slow(execution='preview', **_):
            asked.append(execution)
            if len(asked) == 1:
                raise BridgeError('TIMEOUT', 'slow')
            return {'outcome': 'preview', 'execution_blockers': []}
        self.service.delete_task = slow
        self.call('things_change', steps=[{'action': 'delete', 'id': 'inbox'}])
        self.assertEqual(asked, ['preview', 'preview'])

    def test_a_blocked_step_stops_everything_before_approval(self):
        self.blockers['delete_project'] = ['REPEATING_CONTENTS']
        with self.assertRaises(BridgeError) as caught:
            self.apply(create('task', 'x'), {'action': 'delete', 'id': 'P'})
        self.assertEqual(caught.exception.code, 'PLAN_BLOCKED')
        self.assertEqual((self.calls, self.approver.prompts), ([], []))

    def test_steps_that_depend_on_earlier_ones_are_marked_as_not_checked_yet(self):
        body = self.call('things_change', steps=[
            create('tag', 'Fresh'), create('task', 'x', fields={'tags': ['Fresh']}),
            {'action': 'update', 'id': 'done', 'fields': {'status': 'open'}}, {'action': 'update', 'id': 'done', 'fields': {'title': 'y'}},
            {'action': 'update', 'id': 'due', 'fields': {'title': 'y', 'notes': 'z'}}])
        self.assertEqual([c['checked'] for c in body['changes']], ['now', 'when_it_runs', 'now', 'when_it_runs', 'partly_now'])
        self.assertFalse(body['mutated'])

    def test_failure_stops_and_says_what_was_done(self):
        for attribute, code in (('fail_on', 'SCRIPT_FAILED'), ('unverified', 'WRITE_UNVERIFIED')):
            with self.subTest(attribute):
                self.service = self.make_service()
                setattr(self, attribute, 'update_area')
                result = self.apply(create('task', 'One'), create('area', 'A', ref='a', fields={'tags': ['Hot']}), create('project', 'P2', **{'in': '$a'}))
                self.assertEqual(result['outcome'], 'stopped')
                self.assertEqual([r['outcome'] for r in result['results']], ['verified', 'failed', 'not_attempted'])
                failed = result['results'][1]
                self.assertEqual((failed['error']['code'], failed['writes_done'], failed['writes_planned'], failed['id']), (code, 1, 2, 'new-2'))
                self.assertNotIn('create_project', [name for name, _ in self.calls])

    def test_declining_writes_nothing_and_apply_needs_a_route(self):
        self.approver.answer = 'deny'
        with self.assertRaises(BridgeError):
            self.apply(create('task', 'x'))
        self.assertEqual(self.code('things_change', steps=[create('task', 'x')], apply=True), 'APPROVAL_REQUIRED')
        self.assertEqual(self.calls, [])


class McpTests(ChangeTests):
    """The same behaviour over a real MCP connection."""

    def run_mcp(self, body, *, toolset='core', touch_id=True, env=None):
        self.service = self.make_service(env)
        gate = MCPApproval('auto', approvals=self.approvals, ready=lambda: touch_id)
        self.service.mcp_approval, self.service.policy.local_approval = gate, gate.active
        self.forms = []

        async def exercise():
            async def elicit(context, params):
                self.forms.append(params.message)
                return ElicitResult(action='accept', content={'confirm': True})
            async with create_connected_server_and_client_session(
                    server.build_server(self.service, toolset), elicitation_callback=elicit) as session:
                await body(session)
        anyio.run(exercise)

    def apply(self, *steps):
        async def body(session):
            result = await session.call_tool('things_change', {'steps': list(steps), 'apply': True})
            self.result = result.structuredContent
        self.run_mcp_kept(body)
        if 'error' in self.result:
            raise BridgeError(self.result['error']['code'], self.result['error']['message'])
        return self.result

    def run_mcp_kept(self, body):
        # keep failure settings the test made on the current service.
        kept = self.fail_on, self.unverified, self.blockers
        make = self.make_service

        def remake(env=None):
            service = make(env)
            self.fail_on, self.unverified, self.blockers = kept
            return service
        with patch.object(self, 'make_service', remake):
            self.run_mcp(body)

    def test_core_is_small_and_hides_the_rest(self):
        async def body(session):
            tools = (await session.list_tools()).tools
            self.assertEqual([t.name for t in tools], [t['name'] for t in CORE_DEFINITIONS])
            self.assertEqual(len(tools), 6)
            self.assertEqual({t.name for t in tools if t.annotations.readOnlyHint}, {'things_find', 'things_get', 'things_server_info'})
            refused = await session.call_tool('things_delete_task', {'id': 'direct', 'execution': 'execute'})
            self.assertEqual(refused.structuredContent['error']['code'], 'UNKNOWN_TOOL')
            found = await session.call_tool('things_find', {'list': 'inbox'})
            self.assertEqual(found.structuredContent['total'], 1)
        self.run_mcp(body)

        async def detailed(session):
            self.assertEqual(len((await session.list_tools()).tools), len(TOOL_DEFINITIONS))
        self.run_mcp(detailed, toolset='detailed')

    def test_client_form_shows_every_change_when_touch_id_is_not_set_up(self):
        async def body(session):
            result = await session.call_tool('things_change', {'steps': [create('task', 'One'), {'action': 'delete', 'id': 'P'}], 'apply': True})
            self.assertEqual(result.structuredContent['outcome'], 'completed')
        self.run_mcp(body, touch_id=False)
        self.assertEqual(len(self.forms), 1)
        self.assertIn('1. Create task "One" in Inbox', self.forms[0])
        self.assertIn('2. Delete project "Launch"', self.forms[0])
        self.assertEqual(self.approver.prompts, [])

    def test_session_grant_covers_only_its_scope(self):
        async def body(session):
            await session.call_tool('things_permissions', {'action': 'request', 'capabilities': ['create_tasks'], 'minutes': 5})
            allowed = await session.call_tool('things_change', {'steps': [create('task', 'One')], 'apply': True})
            self.assertEqual(allowed.structuredContent['outcome'], 'completed')
            mixed = await session.call_tool('things_change', {'steps': [create('task', 'Two'), {'action': 'delete', 'id': 'P'}], 'apply': True})
            self.assertEqual(mixed.structuredContent['error']['code'], 'PERMISSION_SCOPE')
        self.run_mcp(body)
        self.assertEqual([name for name, _ in self.calls], ['create_task'], 'nothing from a list that is only partly allowed')
        self.assertEqual(len(self.approver.prompts), 1)

    def test_read_only_lock_and_revocation_stop_writes(self):
        async def locked(session):
            result = await session.call_tool('things_change', {'steps': [create('task', 'x')], 'apply': True})
            self.assertEqual(result.structuredContent['error']['code'], 'READ_ONLY')
        self.run_mcp(locked, env={'THINGS_ALLOW_WRITES': 'false'})

        async def revoked(session):
            original = self.service.create_task

            def then_revoke(**arguments):
                body = original(**arguments)
                if arguments.get('execution') == 'execute':
                    self.service.policy.reduce('read-only')
                return body
            self.service.create_task = then_revoke
            result = await session.call_tool('things_change', {'steps': [create('task', 'One'), create('task', 'Two')], 'apply': True})
            self.assertEqual([r['outcome'] for r in result.structuredContent['results']], ['verified', 'failed'])
        self.run_mcp(revoked)
        self.assertEqual(len(self.calls), 1)


class ToolsetTests(unittest.TestCase):
    def test_core_is_the_default(self):
        for value, expected in ((None, 'core'), ('detailed', 'detailed'), ('anything', 'core')):
            with patch.dict('os.environ', {} if value is None else {'THINGS_TOOLSET': value}):
                if value is None:
                    import os
                    os.environ.pop('THINGS_TOOLSET', None)
                self.assertEqual(server.configured_toolset(), expected)


if __name__ == '__main__':
    unittest.main()
