"""Today, Anytime, Someday and This Evening, and projects created with headings, against synthetic stores.

No Things access: the json link is never opened (an injected runner stands in for osascript) and
a temporary SQLite file stands in for the local store.
"""

from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from things3_everywhere import assistant, json_creation as jc
from things3_everywhere import validation as v
from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver, start_matches
from things3_everywhere.permissions import mutation_capability
from things3_everywhere.tools import TOOL_DEFINITIONS, validate_call
from things3_everywhere.transport import SCRIPT
from things3_everywhere.url_creation import CallbackAddress, parse_callback
from temp_support import temp_folder

TODAY = date(2031, 5, 6)
PACKED = TODAY.year << 16 | TODAY.month << 12 | TODAY.day << 7
ADDRESS = CallbackAddress(34567, 'a' * 64)
COLUMNS = ('uuid TEXT PRIMARY KEY, type INTEGER, status INTEGER, trashed INTEGER, title TEXT, notes TEXT, '
           'deadline INTEGER, start INTEGER, startDate INTEGER, startBucket INTEGER, reminderTime INTEGER, area TEXT, project TEXT, '
           'heading TEXT, "index" INTEGER')


def row(**values):
    base = dict(type=0, status=0, trashed=0, title='', notes='', deadline=None, start=1, startDate=None,
                startBucket=0, reminderTime=None, area=None, project=None, heading=None)
    return {**base, **values}


class StartListTests(unittest.TestCase):
    def test_native_start_checks(self):
        self.assertTrue(start_matches(row(start=2), 'someday'))
        self.assertTrue(start_matches(row(start=1), 'anytime'))
        self.assertTrue(start_matches(row(startDate=PACKED), 'today', TODAY))
        self.assertTrue(start_matches(row(startDate=PACKED), '2031-05-06'))
        for when, values in (('someday', dict(start=1)), ('anytime', dict(start=1, startDate=PACKED)),
                             ('anytime', dict(start=0)), ('today', dict(start=1)), ('someday', dict(start=2, startDate=PACKED))):
            with self.subTest(when=when, values=values):
                self.assertFalse(start_matches(row(**values), when, TODAY))

    def test_evening_needs_the_evening_bucket_today(self):
        with patch.object(jc, 'date') as clock:
            clock.today.return_value = TODAY
            self.assertTrue(jc.start_ok(row(startDate=PACKED, startBucket=1), 'evening'))
            self.assertFalse(jc.start_ok(row(startDate=PACKED, startBucket=0), 'evening'))
            self.assertFalse(jc.start_ok(row(startDate=PACKED, startBucket=1), 'today'))
            self.assertTrue(jc.start_ok(row(startDate=PACKED), 'today'))

    def test_existing_items_take_start_lists_but_not_evening(self):
        for when in ('today', 'anytime', 'someday', '2031-05-06'):
            self.assertEqual(v.update_fields({'when': when}), {'when': when})
            self.assertEqual(v.project_update_fields({'when': when}), {'when': when})
        with self.assertRaises(BridgeError) as caught:
            v.update_fields({'when': 'evening'})
        self.assertEqual(caught.exception.code, 'UNSUPPORTED_FIELD')
        validate_call('things_update_task', {'id': 'T', 'fields': {'when': 'someday'}})
        validate_call('things_update_project', {'id': 'P', 'fields': {'when': 'anytime'}})

    def test_script_moves_by_list_id_not_name(self):
        script = SCRIPT.read_text()
        self.assertIn('"TMSomedayListSource"', script)
        self.assertIn('"TMNextListSource"', script)
        self.assertIn('"TMTodayListSource"', script)
        self.assertEqual(script.count('move targetTask to startList'), 1)
        self.assertEqual(script.count('move targetItem to startList'), 1)

    def test_creation_accepts_start_lists(self):
        for when in ('today', 'evening', 'anytime', 'someday'):
            self.assertEqual(v.creation_fields({'title': 'x', 'when': when}, {'kind': 'builtin', 'id': 'Inbox'})['when'], when)

    def test_summaries(self):
        self.assertEqual(assistant._when_phrase('someday'), 'move to Someday')
        self.assertEqual(assistant._extras({'when': 'evening'}), ' (in This Evening)')


class CallbackTests(unittest.TestCase):
    def test_json_callback_returns_exactly_one_id(self):
        ok = parse_callback(ADDRESS.path('success') + '?x-things-ids=%5B%22AbCdEfGhIjKlMnOpQrStUv%22%5D', ADDRESS)
        self.assertEqual((ok.event, ok.task_id), ('success', 'AbCdEfGhIjKlMnOpQrStUv'))
        for query in ('%5B%22a%22%2C%22b%22%5D', '%5B%5D', 'not-json', '%7B%7D'):
            with self.subTest(query=query):
                self.assertEqual(parse_callback(ADDRESS.path('success') + '?x-things-ids=' + query, ADDRESS).event,
                                 'malformed_success')
        both = '?x-things-id=AbCdEfGhIjKlMnOpQrStUv&x-things-ids=%5B%22AbCdEfGhIjKlMnOpQrStUv%22%5D'
        self.assertEqual(parse_callback(ADDRESS.path('success') + both, ADDRESS).event, 'malformed_success')


class OutlineRequestTests(unittest.TestCase):
    ITEMS = [{'type': 'task', 'title': 'Top'}, {'type': 'heading', 'title': 'A'},
             {'type': 'task', 'title': 'A1', 'when': 'evening', 'deadline': '2031-06-01'}, {'type': 'heading', 'title': 'B'}]

    def test_shape_and_link(self):
        request = jc.outline_request({'title': 'Launch', 'when': 'someday'}, self.ITEMS, 'Area-a')
        data = jc.outline_data(request)
        self.assertEqual(data[0]['attributes']['area-id'], 'Area-a')
        self.assertEqual([i['type'] for i in data[0]['attributes']['items']], ['to-do', 'heading', 'to-do', 'heading'])
        prepared = jc.prepare_json(data, ADDRESS)
        self.assertTrue(prepared.url.startswith('things:///json?data='))
        self.assertIn('reveal=false', prepared.url)
        self.assertIn('x-success=', prepared.url)
        jc.JSONAttempt(prepared, ttl=60)

    def test_tampered_link_is_refused(self):
        prepared = jc.prepare_json(jc.outline_data(jc.outline_request({'title': 'P'}, self.ITEMS)), ADDRESS)
        other = jc.prepare_json([{'type': 'to-do', 'attributes': {'title': 'other'}}], ADDRESS)
        with self.assertRaises(BridgeError):
            jc.JSONAttempt(jc.PreparedJSON(prepared.data_json, ADDRESS, other.url), ttl=60)

    def test_refusals(self):
        for fields, items in (({'title': 'P', 'when': 'evening'}, self.ITEMS), ({'title': 'P', 'tags': ['x,y']}, self.ITEMS),
                              ({'title': 'P'}, []), ({'title': 'P'}, [{'type': 'heading', 'title': 'A'}] * 2),
                              ({'title': 'P'}, [{'type': 'task', 'title': 'x', 'tags': ['y,z']}]),
                              ({'title': 'P'}, [{'type': 'heading', 'title': 'A', 'notes': 'n'}]),
                              ({'title': 'P'}, [{'type': 'task', 'title': str(i)} for i in range(101)])):
            with self.subTest(fields=fields, items=str(items)[:40]), self.assertRaises(BridgeError):
                jc.outline_request(fields, items)

    def test_tool_and_capability(self):
        self.assertIn('things_create_project_with_headings', {d['name'] for d in TOOL_DEFINITIONS})
        self.assertEqual(mutation_capability('things_create_project_with_headings', {'fields': {'title': 'P'}}), 'create_projects')
        self.assertIn('things_create_project_with_headings', assistant.WRITE_TOOLS)
        self.assertEqual(assistant.describe(None, 'things_create_project_with_headings', {},
                                            {'project': {'title': 'Launch', 'when': 'someday'}, 'area_id': None,
                                             'headings': 2, 'tasks': 1}),
                         'Create project "Launch" in Someday with 2 headings and 1 task')


class Store(unittest.TestCase):
    def setUp(self):
        from test_delete import make_store
        from things3_everywhere.native_observer import TASK_TYPES
        self.path = temp_folder(self) / 'main.sqlite'
        make_store(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            for name, kind in (('title', 'TEXT'), ('notes', 'TEXT'), ('startBucket', 'INTEGER'), ('index', 'INTEGER')):
                if name not in TASK_TYPES:
                    db.execute(f'ALTER TABLE TMTask ADD COLUMN "{name}" {kind}')
            db.execute('CREATE TABLE TMArea (uuid TEXT PRIMARY KEY, title TEXT)')
            db.execute("INSERT INTO TMArea VALUES ('Area-a', 'Home')")
            db.commit()
        self.index = 0
        patcher = patch.object(jc, 'date')
        clock = patcher.start()
        clock.today.return_value = TODAY
        self.addCleanup(patcher.stop)

    def add(self, uuid, **values):
        from things3_everywhere.native_observer import ORDINARY_MARKERS
        self.index += 1
        markers = {k: val for k, val in ORDINARY_MARKERS.items() if k != 'has_rule'}
        record = {**markers, 'uuid': uuid, 'index': self.index, **row(**values)}
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('INSERT INTO TMTask (' + ', '.join('"%s"' % k for k in record) + ') VALUES ('
                       + ', '.join('?' for _ in record) + ')', tuple(record.values()))
            db.commit()

    def db(self):
        return NativeObserver(self.path).snapshot()


class OutlineVerifyTests(Store):
    def request(self):
        return jc.outline_request({'title': 'Launch', 'notes': 'n', 'when': 'someday'}, OutlineRequestTests.ITEMS, 'Area-a')

    def build(self, **changes):
        self.add('P', **{**dict(type=1, title='Launch', notes='n', start=2, area='Area-a'), **changes.get('project', {})})
        self.add('Top', title='Top', project='P')
        self.add('HA', type=2, title='A', project='P')
        self.add('A1', **{**dict(title='A1', heading='HA', startDate=PACKED, startBucket=1,
                                 deadline=2031 << 16 | 6 << 12 | 1 << 7), **changes.get('a1', {})})
        self.add('HB', type=2, title='B', project='P')

    def test_exact_outline_verifies(self):
        self.build()
        with self.db() as db:
            self.assertTrue(jc.verify_outline(db, 'P', self.request()))

    def test_any_difference_fails(self):
        for case in ({'project': {'start': 1}}, {'a1': {'startBucket': 0}}, {'a1': {'title': 'Other'}},
                     {'project': {'area': None}}):
            with self.subTest(case=case):
                self.setUp()
                self.build(**case)
                with self.db() as db:
                    self.assertFalse(jc.verify_outline(db, 'P', self.request()))

    def test_extra_or_misplaced_items_fail(self):
        self.build()
        self.add('Extra', title='Extra', heading='HB')
        with self.db() as db:
            self.assertFalse(jc.verify_outline(db, 'P', self.request()))

    def test_name_clash_and_missing_area_block_before_dispatch(self):
        self.add('Old', type=1, title='Launch')
        with self.db() as db, self.assertRaises(BridgeError) as caught:
            jc.check_outline_targets(db, self.request())
        self.assertEqual(caught.exception.code, 'PROJECT_NAME_EXISTS')
        request = jc.outline_request({'title': 'Fresh'}, [{'type': 'heading', 'title': 'H'}], 'Area-z')
        with self.db() as db, self.assertRaises(BridgeError) as caught:
            jc.check_outline_targets(db, request)
        self.assertEqual(caught.exception.code, 'NOT_FOUND')

    def test_started_task_placement(self):
        self.add('T', title='x', startDate=PACKED, startBucket=1, area='Area-a')
        evening = {'title': 'x', 'when': 'evening'}
        with self.db() as db:
            self.assertTrue(jc.verify_started_task(db, 'T', evening, {'kind': 'area', 'id': 'Area-a'}))
            self.assertFalse(jc.verify_started_task(db, 'T', evening, {'kind': 'builtin', 'id': 'Inbox'}))
            self.assertFalse(jc.verify_started_task(db, 'T', {'title': 'x', 'when': 'someday'}, {'kind': 'area', 'id': 'Area-a'}))


class ChecklistAndDateTests(Store):
    INBOX = {'kind': 'builtin', 'id': 'Inbox'}
    LATER = date(2031, 5, 9)
    LATER_PACKED = LATER.year << 16 | LATER.month << 12 | LATER.day << 7

    def tick(self, task, *titles, status=0):
        with closing(sqlite3.connect(self.path)) as db:
            for index, title in enumerate(titles):
                db.execute('INSERT INTO TMChecklistItem (uuid, title, status, "index", task) VALUES (?, ?, ?, ?, ?)',
                           (f'{task}-{index}', title, status, index, task))
            db.commit()

    def test_checklist_validation(self):
        ok = v.creation_fields({'title': 'x', 'checklist': [' One ', 'Two', 'Two']}, self.INBOX, allow_checklist=True)
        self.assertEqual(ok['checklist'], ['One', 'Two', 'Two'])
        for bad in ([], 'One', [''], ['  '], ['a\nb'], [1], ['x'] * 101, ['x' * 501], None):
            with self.subTest(bad=str(bad)[:20]), self.assertRaises(BridgeError):
                v.creation_fields({'title': 'x', 'checklist': bad}, self.INBOX, allow_checklist=True)

    def test_only_single_task_creation_takes_a_checklist(self):
        fields = {'title': 'x', 'checklist': ['One']}
        validate_call('things_create_task', {'fields': fields})
        validate_call('things_create_task_under_heading', {'fields': fields, 'heading_id': 'H'})
        with self.assertRaises(BridgeError):
            v.creation_fields(fields, self.INBOX)
        for name, arguments in (('things_create_task_approved', {'fields': fields}),
                                ('things_update_task', {'id': 'T', 'fields': {'checklist': ['One']}})):
            with self.subTest(name=name), self.assertRaises(BridgeError):
                validate_call(name, arguments)

    def test_link_carries_ordered_items_and_date(self):
        attributes = jc.task_data({'title': 'x', 'when': '2031-05-09', 'checklist': ['One', 'Two']}, self.INBOX)[0]['attributes']
        self.assertEqual(attributes['when'], '2031-05-09')
        self.assertEqual([i['attributes']['title'] for i in attributes['checklist-items']], ['One', 'Two'])
        self.assertEqual({i['type'] for i in attributes['checklist-items']}, {'checklist-item'})

    def test_past_start_is_refused(self):
        for when in ('2031-05-06', '2031-05-07', 'evening', 'someday'):
            jc.future_start(when)
        with self.assertRaises(BridgeError):
            jc.future_start('2031-05-05')
        with self.assertRaises(BridgeError):
            jc.outline_request({'title': 'P'}, [{'type': 'task', 'title': 'x', 'when': '2031-05-05'}])

    def test_reminder_is_sent_and_must_be_confirmed(self):
        fields = {'title': 'x', 'when': '2031-05-09@14:30'}
        self.assertEqual(v.creation_fields(fields, self.INBOX, allow_checklist=True), fields)
        self.assertEqual(jc.task_data(fields, self.INBOX)[0]['attributes']['when'], '2031-05-09@14:30')
        self.add('T', title='x', start=2, startDate=self.LATER_PACKED, reminderTime=14 << 26 | 30 << 20)
        with self.db() as db:
            self.assertTrue(jc.verify_started_task(db, 'T', fields, self.INBOX))
            for when in ('2031-05-09', '2031-05-09@14:31', '2031-05-10@14:30'):
                self.assertFalse(jc.verify_started_task(db, 'T', {**fields, 'when': when}, self.INBOX), when)
        for bad in ('someday@10:00', '2031-02-30@10:00', '2031-05-09@24:00', '2031-05-09@', 'today@6pm'):
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                v.creation_when(bad)
        for value in ('today@10:00', 'evening@10:00', '2031-05-09@10:00'):
            with self.assertRaises(BridgeError):
                v.existing_when(value)

    def test_verifies_date_and_exact_checklist(self):
        fields = {'title': 'x', 'when': '2031-05-09', 'checklist': ['One', 'Two']}
        self.add('T', title='x', start=2, startDate=self.LATER_PACKED)
        with self.db() as db:
            self.assertFalse(jc.verify_started_task(db, 'T', fields, self.INBOX))
        self.tick('T', 'One', 'Two')
        with self.db() as db:
            self.assertTrue(jc.verify_started_task(db, 'T', fields, self.INBOX))
            for change in ({'checklist': ['Two', 'One']}, {'checklist': ['One']}, {'when': '2031-05-10'}):
                with self.subTest(change=change):
                    self.assertFalse(jc.verify_started_task(db, 'T', {**fields, **change}, self.INBOX))
            self.assertFalse(jc.verify_started_task(db, 'T', {'title': 'x', 'when': '2031-05-09'}, self.INBOX))

    def test_checklist_without_a_start_stays_in_the_inbox(self):
        fields = {'title': 'x', 'checklist': ['One']}
        self.add('T', title='x', start=0)
        self.add('Moved', title='x', start=1)
        self.tick('T', 'One')
        self.tick('Moved', 'One')
        with self.db() as db:
            self.assertTrue(jc.verify_started_task(db, 'T', fields, self.INBOX))
            self.assertFalse(jc.verify_started_task(db, 'Moved', fields, self.INBOX))

    def test_under_a_heading_the_link_names_it_and_the_place_must_match(self):
        project = {'kind': 'project', 'id': 'P'}
        fields = {'title': 'x', 'when': '2031-05-09', 'checklist': ['One']}
        attributes = jc.task_data(fields, project, 'HA')[0]['attributes']
        self.assertEqual((attributes['list-id'], attributes['heading-id']), ('P', 'HA'))
        self.assertNotIn('heading-id', jc.task_data(fields, project)[0]['attributes'])
        self.add('T', title='x', heading='HA', start=2, startDate=self.LATER_PACKED)
        self.tick('T', 'One')
        with self.db() as db:
            self.assertTrue(jc.verify_started_task(db, 'T', fields, project, 'HA'))
            for wrong in ('HB', None):
                self.assertFalse(jc.verify_started_task(db, 'T', fields, project, wrong))
            self.assertFalse(jc.verify_started_task(db, 'T', {**fields, 'when': 'evening'}, project, 'HA'))
            self.assertFalse(jc.verify_started_task(db, 'T', {**fields, 'checklist': ['Two']}, project, 'HA'))

    def test_ticked_item_fails(self):
        self.add('T', title='x', start=0)
        self.tick('T', 'One', status=3)
        with self.db() as db:
            self.assertFalse(jc.verify_started_task(db, 'T', {'title': 'x', 'checklist': ['One']}, self.INBOX))

    def test_outline_task_checklist(self):
        request = jc.outline_request({'title': 'P'}, [{'type': 'task', 'title': 'x', 'checklist': ['One']}])
        self.add('P', type=1, title='P')
        self.add('T', title='x', project='P')
        with self.db() as db:
            self.assertFalse(jc.verify_outline(db, 'P', request))
        self.tick('T', 'One')
        with self.db() as db:
            self.assertTrue(jc.verify_outline(db, 'P', request))

    def test_outline_order_ignores_separately_numbered_later_tasks(self):
        # Things numbers scheduled and Someday tasks in their own section, so both sections start at 0.
        request = jc.outline_request({'title': 'P'}, [
            {'type': 'task', 'title': 'Dated', 'when': '2031-05-09'}, {'type': 'task', 'title': 'First'},
            {'type': 'task', 'title': 'Someday', 'when': 'someday'}, {'type': 'task', 'title': 'Second'}])
        self.add('P', type=1, title='P')
        self.add('First', title='First', project='P')
        self.add('Second', title='Second', project='P')
        self.add('Someday', title='Someday', project='P', start=2)
        with self.db() as db:
            self.assertFalse(jc.verify_outline(db, 'P', request))
        self.add('Dated', title='Dated', project='P', start=2, startDate=self.LATER_PACKED)
        with self.db() as db:
            self.assertTrue(jc.verify_outline(db, 'P', request))
            swapped = {**request, 'items': [request['items'][i] for i in (0, 3, 2, 1)]}
            self.assertFalse(jc.verify_outline(db, 'P', swapped))
        self.add('Extra', title='Dated', project='P', start=2, startDate=self.LATER_PACKED)
        with self.db() as db:
            self.assertFalse(jc.verify_outline(db, 'P', request))

    def test_service_creates_once_and_reports_a_mismatch(self):
        from things3_everywhere.model import Task
        from things3_everywhere.safety import WritePolicy
        from things3_everywhere.service import ThingsService
        path = self.path

        class Adapter:
            sent = []

            def prepare_creation(self, destination, fields):
                assert not {'when', 'checklist'} & set(fields)
                return {**destination, 'name': 'Inbox'}

            def create_json(self, data, capability, check):
                check()
                self.sent.append((data, capability))
                return 'T'

            def get_task(self, id, **_):
                return Task('T', 'x', '', [], None, 'open')
        service = ThingsService(Adapter(), WritePolicy(True))
        fields = {'title': 'x', 'when': '2031-05-09', 'checklist': ['One']}
        self.add('T', title='x', start=2, startDate=self.LATER_PACKED)
        with patch.object(service, '_native', return_value=NativeObserver(path)):
            with self.assertRaises(BridgeError) as caught:
                service.create_task(fields, 'execute')
            self.assertEqual((caught.exception.code, caught.exception.affected_id), ('WRITE_UNVERIFIED', 'T'))
            self.tick('T', 'One')
            self.assertEqual(service.create_task(fields, 'execute')['outcome'], 'verified')
            with self.assertRaises(BridgeError):
                service.create_task({**fields, 'when': '2031-05-05'}, 'execute')
        self.assertEqual([capability for _, capability in Adapter.sent], ['create_tasks'] * 2)

    def test_approval_wording(self):
        fields = {'title': 'Pack', 'when': '2031-05-09', 'checklist': ['a', 'b']}
        self.assertEqual(assistant.describe(None, 'things_create_task', {'fields': fields}, {}),
                         'Create task "Pack" (starts 2031-05-09; 2 checklist items)')
        self.assertEqual(assistant.describe(None, 'things_create_task', {'fields': {'title': 'Pack', 'checklist': ['a']}}, {}),
                         'Create task "Pack" in Inbox (1 checklist item)')


class TransportTests(unittest.TestCase):
    """The json transport sends once, through the opener, and returns the callback's single ID."""

    def make(self, event='success', opener_out=b'dispatched'):
        sent = []

        class Receiver:
            def __init__(self, **_):
                self.attempt = None

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def address(self, nonce):
                return ADDRESS

            def attach(self, attempt):
                self.attempt = attempt

            def wait(self):
                query = '?x-things-ids=%5B%22AbCdEfGhIjKlMnOpQrStUv%22%5D' if event == 'success' else ''
                self.attempt.receive(ADDRESS.path(event) + query, ADDRESS.authority)
                return self.attempt.result

        def run(args, *, input, env, **_):
            sent.append((json.loads(input)['url'], env['THINGS_ALLOW_WRITES']))
            return subprocess.CompletedProcess(args, 0, opener_out, b'')

        class Policy:
            dispatched = []

            def require(self, execution, *, creation=None):
                pass

            def dispatch(self, capability):
                self.dispatched.append(capability)
        policy = Policy()
        return jc.JSONTransport(policy, run=run, receiver_factory=Receiver), sent, policy

    def test_one_dispatch_and_id(self):
        transport, sent, policy = self.make()
        checks = []
        result = transport.create([{'type': 'to-do', 'attributes': {'title': 'x', 'when': 'evening'}}], 'create_tasks',
                                  lambda: checks.append(1))
        self.assertEqual(result, 'AbCdEfGhIjKlMnOpQrStUv')
        self.assertEqual(len(sent), 1)
        self.assertTrue(sent[0][0].startswith('things:///json?'))
        self.assertEqual((policy.dispatched, len(checks)), (['create_tasks'], 2))

    def test_failed_check_sends_nothing(self):
        transport, sent, _ = self.make()

        def refuse():
            raise BridgeError('PROJECT_NAME_EXISTS', 'clash')
        with self.assertRaises(BridgeError) as caught:
            transport.create([{'type': 'to-do', 'attributes': {'title': 'x'}}], 'create_tasks', refuse)
        self.assertEqual((caught.exception.code, sent), ('PROJECT_NAME_EXISTS', []))

    def test_error_callback_is_uncertain_and_not_retried(self):
        transport, sent, _ = self.make(event='error')
        with self.assertRaises(BridgeError) as caught:
            transport.create([{'type': 'to-do', 'attributes': {'title': 'x'}}], 'create_tasks', lambda: None)
        self.assertEqual((caught.exception.code, len(sent)), ('WRITE_UNCERTAIN', 1))

    def test_opener_accepts_only_the_links_the_bridge_builds(self):
        opener = Path(jc.__file__).with_name('open_add_url.applescript').read_text()
        self.assertIn('"things:///json?"', opener)
        self.assertIn('"things:///add?"', opener)
        from things3_everywhere import link_edits
        self.assertEqual(opener.count('"things:///'), 4)
        for command in link_edits.COMMANDS:
            self.assertIn(f'"things:///{command}?"', opener)

    def test_only_a_link_that_was_sent_can_be_settled_by_reading(self):
        from types import SimpleNamespace
        from things3_everywhere import link_edits, link_token
        service = SimpleNamespace(adapter=None, policy=None)
        for outcome, returned in (('unknown', True), ('not_attempted', False)):
            error = BridgeError('X', 'x', outcome=outcome)
            with patch.object(link_token, 'read', lambda: 'synthetic-token'), patch.object(link_edits.LinkTransport, 'create', side_effect=error):
                if returned:
                    self.assertEqual(link_edits.send(service, 'json', {}, 'edit_tasks', None).outcome, 'unknown')
                else:
                    with self.assertRaises(BridgeError):
                        link_edits.send(service, 'json', {}, 'edit_tasks', None)

    def test_token_links_are_checked_and_never_shown(self):
        from things3_everywhere import link_edits
        data = {'command': 'json', 'parameters': {'auth-token': 'synthetic-token', 'data': '[]'}}
        prepared = link_edits.prepare_link(data, ADDRESS)
        self.assertNotIn('synthetic-token', repr(prepared))
        link_edits.LinkAttempt(prepared, ttl=60)
        other = link_edits.prepare_link({**data, 'command': 'update'}, ADDRESS)
        with self.assertRaises(BridgeError):
            link_edits.LinkAttempt(link_edits.PreparedLink(prepared.data_json, ADDRESS, other.url), ttl=60)
        with self.assertRaises(BridgeError):
            link_edits.prepare_link({**data, 'command': 'add'}, ADDRESS)


if __name__ == '__main__':
    unittest.main()
