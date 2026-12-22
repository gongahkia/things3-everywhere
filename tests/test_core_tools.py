"""The general tools: find, get and change, over a synthetic store and a stand-in for Things.

No Things access. Writes go through stub service methods that spend a real permit and change
the synthetic store, so ordering, references, approval and partial failure are exercised.
"""

from contextlib import closing
from datetime import date, datetime, timedelta
import plistlib
import sqlite3
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import anyio
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from things3_everywhere import assistant, server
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
        self.service = self.make_service()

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
        return SimpleNamespace(policy=policy, _native=lambda: NativeObserver(self.path), _approval_gate=Lock(),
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
                ({'action': 'update', 'id': 'direct', 'in': 'H'}, 'UNSUPPORTED_OPERATION'),
                ({'action': 'update', 'id': 'direct', 'fields': {'checklist': ['a']}}, 'UNSUPPORTED_FIELD'),
                ({'action': 'update', 'id': 'direct', 'fields': {'when': 'evening'}}, 'UNSUPPORTED_FIELD'),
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

    def test_reminders_on_new_tasks_only(self):
        when = SOON.isoformat() + '@14:00'
        self.assertEqual(self.changes(create('task', 'x', fields={'when': when})),
                         [f'Create task "x", not in a project or area (starts {said(SOON)}, reminder at 14:00)'])
        self.assertEqual(self.code('things_change', steps=[{'action': 'update', 'id': 'direct', 'fields': {'when': when}}]), 'UNSUPPORTED_FIELD')
        for bad in ('someday@10:00', SOON.isoformat() + '@25:00', SOON.isoformat() + '@9:00', 'today@00:00'):
            self.assertEqual(self.code('things_change', steps=[create('task', 'x', fields={'when': bad})]), 'INVALID_INPUT', bad)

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
