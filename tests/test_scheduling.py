"""Synthetic activation observations; native instrumentation never addresses Things."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter, parse_task
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.model import Task
from things3_everywhere.safety import WritePolicy
from things3_everywhere.scheduling import activation_value
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT, dictionary_summary
from things3_everywhere.workspace import WorkspaceReads
from test_projections import handler

ACTIVATION_SUFFIX = ' Optional include_activation_date observes AppleScript activation_date only; it does not establish UI Start/When or reminders. Default omits the property at source; missing values are explicit and unavailable reads fail.'


def normalize_activation_definitions(definitions):
    from test_scheduled_creation import normalize_scheduled_definitions
    normalize_scheduled_definitions(definitions)
    for definition in definitions:
        if definition['name'] in {'things_get_task', 'things_get_tasks', 'things_query_tasks'}:
            assert definition['inputSchema']['properties'].pop('include_activation_date')['default'] is False
            assert definition['description'].endswith(ACTIVATION_SUFFIX)
            definition['description'] = definition['description'][:-len(ACTIVATION_SUFFIX)]


class SchedulingTransport:
    def __init__(self):
        self.calls = []
        self.note_reads = 0
        self.activation_reads = 0
        self.values = {'task-a': '2032-02-29T23:15:42-05:00', 'task-b': None, 'task-c': '2032-03-01T00:00:00+08:00'}
        self.statuses = {'task-a': 'open', 'task-b': 'open', 'task-c': 'completed'}
        self.error = None
        self.bad_id = False
        self.malformed = False

    def row(self, id, request, *, workspace=False):
        if workspace:
            row = [id, id + ' synthetic', self.statuses[id], ['Tag'], '2032-03-03', 'project-a', None, 1]
            if 'history' in request:
                row.append({field: '2032-03-02T00:00:00+08:00' for field in request['history']['fields']})
        else:
            row = [id, id + ' synthetic']
            if request.get('include_notes', True):
                self.note_reads += 1
                row.append('Private synthetic notes 雪\nsecond line')
            row.extend([self.statuses[id], ['Tag'], '2032-03-03'])
        if request.get('include_activation_date'):
            self.activation_reads += 1
            row.append(self.values[id])
        if self.bad_id:
            row[0] = 'task-other'
        if self.malformed:
            row.append('unexpected')
        return row

    def run(self, argv, **kwargs):
        assert kwargs['env']['THINGS_ALLOW_WRITES'] == 'false'
        request = json.loads(kwargs['input'])
        self.calls.append(deepcopy(request))
        operation = request['operation']
        assert operation in {'get', 'get_task_parent', 'get_tasks', 'workspace_tasks', 'workspace_notes'}
        if self.error is not None:
            response = {'ok': False, 'error_number': self.error}
        elif operation == 'get_tasks':
            entries = []
            for id in request['ids']:
                if id == 'missing':
                    entries.append({'id': id, 'outcome': 'not_found', 'error_code': 'NOT_FOUND'})
                    continue
                entry = {'id': id, 'outcome': 'found', 'kind': 'to do', 'row': self.row(id, request)}
                if request['include_parent']:
                    entry['parent_context'] = {'project_id': 'project-a', 'area_id': None}
                entries.append(entry)
            response = {'ok': True, 'results': entries}
        elif operation == 'workspace_tasks':
            scope = request['scope']
            ids = list(self.values)
            if scope == {'kind': 'builtin', 'id': 'Logbook'}:
                ids = ['task-c']
            response = {'ok': True, 'rows': [self.row(id, request, workspace=True) for id in ids]}
        elif operation == 'workspace_notes':
            self.note_reads += len(request['ids'])
            response = {'ok': True, 'rows': [[id, 'needle synthetic note'] for id in request['ids']]}
        else:
            response = {'ok': True, 'row': self.row(request['id'], request)}
            if operation == 'get_task_parent':
                response['parent_context'] = {'project_id': 'project-a', 'area_id': None}
        return subprocess.CompletedProcess(argv, 0, json.dumps(response).encode(), b'PRIVATE_ERROR')


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = SchedulingTransport()
        self.run = Mock(side_effect=self.fixture.run)
        self.transport = AppleScriptTransport(run=self.run, preflight=lambda: {'activation_date_present': True, 'lifecycle_dates_present': True})
        self.adapter = ThingsAppleScriptAdapter(transport=self.transport)
        self.service = ThingsService(self.adapter)
        self.scope = {'kind': 'project', 'id': 'project-a'}

    def call(self, name='get_task', **args):
        return dispatch(self.service, 'things_' + name, args)

    def task(self, **args):
        body, failed = self.call(id='task-a', include_notes=False, **args)
        self.assertFalse(failed, body)
        return body['task']

    def query(self, **args):
        return self.service.query_tasks(self.scope, **args)

    def code(self, code, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_default_response_and_source_are_unchanged(self):
        task = self.task()
        self.assertEqual(set(task), {'id', 'title', 'tags', 'deadline', 'status', 'recurrence'})
        self.assertNotIn('include_activation_date', self.fixture.calls[-1])
        self.assertEqual(self.fixture.activation_reads, 0)
        self.assertEqual(self.fixture.note_reads, 0)

    def test_explicit_false_has_same_source_and_result_as_omitted(self):
        before = self.task()
        self.assertEqual(before, self.task(include_activation_date=False))
        self.assertEqual(self.fixture.calls[0], self.fixture.calls[1])

    def test_readable_observation_retains_datetime_and_offset(self):
        task = self.task(include_activation_date=True)
        self.assertEqual(task['activation_date'], self.fixture.values['task-a'])
        self.assertEqual(task['activation_date_state'], 'available')
        self.assertEqual(self.fixture.activation_reads, 1)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.fixture.note_reads, 0)

    def test_missing_is_explicit_and_never_deadline_fallback(self):
        self.fixture.values['task-a'] = None
        task = self.task(include_activation_date=True)
        self.assertIsNone(task['activation_date'])
        self.assertEqual(task['activation_date_state'], 'missing')
        self.assertEqual(task['deadline'], '2032-03-03')

    def test_deadline_and_activation_are_independent(self):
        task = self.task(include_activation_date=True)
        self.assertNotEqual(task['deadline'], task['activation_date'][:10])
        self.assertNotIn('start_date', task)
        self.assertNotIn('when', task)

    def test_completed_observation_has_no_open_task_or_recurrence_gate(self):
        self.fixture.statuses['task-a'] = 'completed'
        task = self.task(include_activation_date=True)
        self.assertEqual(task['status'], 'completed')
        self.assertEqual(task['recurrence'], 'unknown')
        self.assertEqual(task['activation_date_state'], 'available')

    def test_singular_notes_default_is_preserved_independently(self):
        body, failed = self.call(id='task-a', include_activation_date=True)
        self.assertFalse(failed)
        self.assertIn('notes', body['task'])
        self.assertEqual(self.fixture.note_reads, 1)
        self.assertEqual(self.fixture.activation_reads, 1)

    def test_optional_parent_with_both_projections_uses_one_operation(self):
        body, failed = self.call(id='task-a', include_notes=False, include_parent=True, include_activation_date=True)
        self.assertFalse(failed)
        self.assertEqual(body['parent_context'], {'project_id': 'project-a', 'area_id': None})
        self.assertEqual(body['task']['id'], 'task-a')
        self.assertEqual(self.fixture.calls[-1]['operation'], 'get_task_parent')
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.fixture.note_reads, 0)

    def test_mismatched_singular_identity_is_rejected(self):
        self.fixture.bad_id = True
        body, failed = self.call(id='task-a', include_notes=False, include_activation_date=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_malformed_dates_are_not_missing(self):
        for value in ('', 'PRIVATE', '2032-02-30T00:00:00+08:00', '2032-01-01',
                      '2032-01-01T00:00:00', '2032-01-01T24:00:00+08:00',
                      '2032-01-01T00:00:00+25:00', '2032-01-01T00:00:00+08:99', True, 0, [], {}):
            with self.subTest(value=value):
                self.fixture.values['task-a'] = value
                body, failed = self.call(id='task-a', include_notes=False, include_activation_date=True)
                self.assertTrue(failed)
                self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
                self.assertNotIn('PRIVATE', json.dumps(body))

    def test_extra_or_missing_projection_column_is_rejected(self):
        self.fixture.malformed = True
        body, failed = self.call(id='task-a', include_notes=False, include_activation_date=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.code('INVALID_RESPONSE', lambda: parse_task(['task-a', 'Title', 'open', [], None],
                                                         include_notes=False, include_activation_date=True))

    def test_unavailable_property_errors_are_not_empty_success(self):
        for number, expected in ((-1728, 'PROPERTY_UNAVAILABLE'), (-1708, 'UNSUPPORTED_INTERFACE'),
                                 (-1712, 'TIMEOUT'), (-1743, 'PERMISSION_DENIED'), (7120, 'INVALID_RESPONSE')):
            self.fixture.error = number
            for name, args in (('get_task', {'id': 'task-a'}), ('get_tasks', {'ids': ['task-a', 'task-b']}),
                               ('query_tasks', {'scope': self.scope})):
                with self.subTest(number=number, name=name):
                    body, failed = self.call(name, include_activation_date=True, **args)
                    self.assertTrue(failed)
                    self.assertEqual(body['error']['code'], expected)
                    self.assertNotIn('PRIVATE', json.dumps(body))
                    self.assertNotIn('tasks', body)

    def test_unsupported_dictionary_fails_only_requested_projection(self):
        self.transport.preflight = lambda: {'activation_date_present': False}
        self.task()
        count = self.run.call_count
        body, failed = self.call(id='task-a', include_activation_date=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'UNSUPPORTED_INTERFACE')
        self.assertEqual(self.run.call_count, count)

    def test_projection_boolean_validation_precedes_transport(self):
        for value in (0, 1, 'true', None, []):
            for name, args in (('get_task', {'id': 'task-a'}), ('get_tasks', {'ids': ['task-a']}),
                               ('query_tasks', {'scope': self.scope})):
                body, failed = self.call(name, include_activation_date=value, **args)
                self.assertTrue(failed)
                self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.run.assert_not_called()

    def test_internal_projection_is_restricted_to_authorized_read_operations(self):
        for operation in ('today', 'search', 'selected_tasks', 'prepare_show', 'create'):
            self.code('INVALID_INPUT', lambda: self.transport.call(operation, {'include_activation_date': True}))
        self.run.assert_not_called()

    def test_batch_mixed_availability_missing_id_and_caller_order(self):
        body = self.service.get_tasks(['task-b', 'missing', 'task-a'], include_activation_date=True, include_parent=True)
        self.assertEqual([r['id'] for r in body['results']], ['task-b', 'missing', 'task-a'])
        self.assertEqual(body['results'][0]['task']['activation_date_state'], 'missing')
        self.assertEqual(body['results'][1]['outcome'], 'not_found')
        self.assertEqual(body['results'][2]['task']['activation_date'], self.fixture.values['task-a'])
        self.assertNotIn('notes', body['results'][2]['task'])
        self.assertEqual(self.fixture.activation_reads, 2)
        self.assertEqual(self.fixture.note_reads, 0)
        self.assertEqual(self.run.call_count, 1)

    def test_batch_default_does_not_request_activation(self):
        body = self.service.get_tasks(['task-a', 'task-b'])
        self.assertTrue(all('activation_date' not in r['task'] for r in body['results']))
        self.assertEqual(self.fixture.activation_reads, 0)

    def test_batch_malformed_observation_aborts_all_results(self):
        self.fixture.values['task-b'] = 'PRIVATE_MALFORMED'
        body, failed = self.call('get_tasks', ids=['task-a', 'task-b'], include_activation_date=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.assertNotIn('results', body)
        self.assertNotIn('PRIVATE', json.dumps(body))

    def test_workspace_default_does_not_read_activation(self):
        body = self.query()
        self.assertEqual(body['matched_count'], 3)
        self.assertTrue(all('activation_date' not in r for r in body['tasks']))
        self.assertEqual(self.fixture.activation_reads, 0)

    def test_workspace_bounded_projection_and_missing_states(self):
        body = self.query(include_activation_date=True)
        self.assertEqual(body['scanned_count'], 3)
        self.assertEqual([r['activation_date_state'] for r in body['tasks']], ['available', 'missing', 'available'])
        self.assertEqual(self.fixture.activation_reads, 3)
        self.assertEqual(self.fixture.note_reads, 0)
        self.assertFalse(body['truncated'])

    def test_projection_preserves_filter_sort_and_page_membership(self):
        args = {'filters': {'status': 'open', 'tags_all': ['Tag'], 'deadline_from': '2032-03-01'},
                'sort': 'title_desc', 'page_size': 1}
        before = self.query(**args)
        after = self.query(**args, include_activation_date=True)
        self.assertEqual(before['matched_count'], after['matched_count'])
        self.assertEqual([r['id'] for r in before['tasks']], [r['id'] for r in after['tasks']])
        self.assertEqual(after['tasks'][0]['id'], 'task-b')
        self.assertEqual(after['tasks'][0]['activation_date_state'], 'missing')

    def test_notes_search_still_precedes_pagination_and_output_is_independent(self):
        body = self.query(include_activation_date=True, filters={'notes_contains': 'needle'}, page_size=1)
        self.assertEqual(body['notes_search']['searched_count'], 3)
        self.assertEqual(body['matched_count'], 3)
        self.assertNotIn('notes', body['tasks'][0])
        self.assertEqual(self.fixture.note_reads, 3)

    def test_activation_projection_participates_in_cursor_request_binding(self):
        body = self.query(include_activation_date=True, page_size=1)
        self.code('CURSOR_INCOMPATIBLE', lambda: self.query(page_size=1, cursor=body['next_cursor']))
        continued = self.query(include_activation_date=True, page_size=1, cursor=body['next_cursor'])
        self.assertEqual(continued['tasks'][0]['id'], 'task-b')
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(include_activation_date=True, page_size=1, cursor=body['next_cursor']))

    def test_changed_activation_invalidates_cursor_even_without_modified_stamp_change(self):
        body = self.query(include_activation_date=True, page_size=1)
        self.fixture.values['task-b'] = '2032-03-01T00:00:00+08:00'
        self.code('COLLECTION_CHANGED', lambda: self.query(include_activation_date=True, page_size=1, cursor=body['next_cursor']))

    def test_same_local_day_time_change_invalidates_cursor(self):
        body = self.query(include_activation_date=True, page_size=1)
        self.fixture.values['task-a'] = '2032-02-29T23:15:43-05:00'
        self.code('COLLECTION_CHANGED', lambda: self.query(include_activation_date=True, page_size=1, cursor=body['next_cursor']))

    def test_cursor_state_contains_no_task_or_activation_contents(self):
        self.query(include_activation_date=True, page_size=1)
        state = json.dumps(self.service.workspace._cursors)
        self.assertNotIn('task-a', state)
        self.assertNotIn(self.fixture.values['task-a'], state)
        self.assertNotIn('synthetic', state)

    def test_lifecycle_projection_remains_separate(self):
        body = self.service.query_tasks({'kind': 'builtin', 'id': 'Logbook'}, filters={'status': 'completed'},
                                        include_lifecycle_dates=True, include_activation_date=True)
        task = body['tasks'][0]
        self.assertEqual(task['status'], 'completed')
        self.assertEqual(task['completion_date'], '2032-03-02')
        self.assertEqual(task['activation_date'], self.fixture.values['task-c'])
        self.assertEqual(task['field_availability']['completion_date'], 'available')

    def test_start_filters_and_activation_sort_remain_unsupported(self):
        for key in ('activation_from', 'activation_before', 'start_date'):
            body, failed = self.call('query_tasks', scope=self.scope, filters={key: '2032-03-01'})
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        body, failed = self.call('query_tasks', scope=self.scope, sort='activation_asc')
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.run.assert_not_called()

    def test_calendar_boundaries_and_offsets_are_preserved_without_date_truncation(self):
        values = ('2032-02-29T23:59:59-05:00', '2032-03-01T00:00:00+08:00',
                  '2031-12-31T23:59:59-12:00', '2032-01-01T00:00:00+14:00',
                  '2032-03-14T01:59:59-05:00', '2032-03-14T03:00:00-04:00',
                  '2032-11-07T01:30:00-04:00', '2032-11-07T01:30:00-05:00')
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(activation_value(value)['activation_date'], value)
                self.assertIsNotNone(datetime.fromisoformat(value).utcoffset())

    def test_unfetched_and_conflicting_model_states_are_rejected(self):
        task = Task('task-a', 'Title', None, [], None, 'open')
        self.code('INVALID_RESPONSE', lambda: task.public(include_notes=False, include_activation_date=True))
        self.code('INVALID_RESPONSE', lambda: replace(task, activation_date_state='available').public(
            include_notes=False, include_activation_date=True))

    def test_dictionary_checks_exact_public_readonly_task_property(self):
        def summary(property):
            xml = '<dictionary><suite><class name="to do" code="tstk">' + property + '</class></suite></dictionary>'
            run = Mock(return_value=subprocess.CompletedProcess([], 0, xml.encode(), b''))
            return dictionary_summary(Path('/synthetic.app'), run=run)['activation_date_present']
        good = '<property name="activation date" code="actd" type="date" access="r"/>'
        self.assertTrue(summary(good))
        for bad in ('', good.replace('access="r"', 'access="rw"'), good.replace('date" access', 'text" access'),
                    good.replace('actd', 'xxxx'), good.replace('/>', ' hidden="yes"/>')):
            self.assertFalse(summary(bad))

    def test_tool_inventory_and_operation_descriptor_are_honest(self):
        self.assertEqual(len(TOOL_DEFINITIONS), 35)
        model = operation_capabilities(WritePolicy(False))
        descriptor = model['operations']['read.activation_date']
        self.assertEqual(descriptor['authorization'], 'read_only')
        for tool in ('things_get_task', 'things_get_tasks', 'things_query_tasks'):
            self.assertIn('read.activation_date', model['tools'][tool])
        for key in ('ui_start_equivalence', 'automatic_day_rollover_verified', 'reminders', 'filtering', 'mutations', 'recurrence_prerequisite'):
            self.assertFalse(descriptor['constraints'][key])


@unittest.skipUnless(sys.platform == 'darwin', 'AppleScript requires macOS')
class NativeSchedulingTests(unittest.TestCase):
    def native(self, body):
        source = SCRIPT.read_text()
        projected = handler(source, 'projectedTaskRow').replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        replacements = {'id of t': 'item 1 of t', 'name of t': 'item 2 of t', 'notes of t': 'my observedNotes(t)',
                        'status of t': 'item 4 of t', 'name of tags of t': 'item 5 of t',
                        'my dateText(due date of t)': 'item 6 of t'}
        for old in sorted(replacements, key=len, reverse=True):
            projected = projected.replace(old, replacements[old])
        scheduling = handler(source, 'schedulingTaskRow').replace(
            'tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of t',
            'set observedActivation to my recordedActivation(t)')
        script = '''use framework "Foundation"
use scripting additions
property notesCount : 0
property activationCount : 0
property failActivation : false
on observedNotes(t)
    set notesCount to notesCount + 1
    return item 3 of t
end observedNotes
on recordedActivation(t)
    set activationCount to activationCount + 1
    if failActivation then error number -1728
    return item 7 of t
end recordedActivation
''' + '\n'.join((projected, scheduling, handler(source, 'dateTimeText'), handler(source, 'activationRequested'))) + '''
on run
    set n to current application's NSNull's |null|()
    set d to current date
    set day of d to 1
    set year of d to 2032
    set month of d to 2
    set day of d to 29
    set time of d to 23 * hours + 15 * minutes + 42
    set fixture to {"task-a", "Synthetic", "Private synthetic notes", "completed", {"Tag"}, "2032-03-03", d}
''' + body + '\nend run'
        self.assertNotIn('tell application', script)
        self.assertNotIn('activation date of', script)
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    def test_optional_property_vocabulary_compiles_without_things_dictionary(self):
        import tempfile
        source = handler(SCRIPT.read_text(), 'schedulingTaskRow')
        self.assertIn('«property actd»', source)
        source = source.replace('tell application id "com.culturedcode.ThingsMac"', 'tell application "Finder"')
        self.assertNotIn('com.culturedcode.ThingsMac', source)
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(['/usr/bin/osacompile', '-o', str(Path(tmp) / 'optional.scpt'), '-e', source],
                                    capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_source_activation_is_lazy_and_independent_from_notes(self):
        self.native('''
    set r to my schedulingTaskRow(fixture, false, false)
    if notesCount is not 0 or activationCount is not 0 or (count of r) is not 5 then error "unrequested read"
    set r to my schedulingTaskRow(fixture, false, true)
    if notesCount is not 0 or activationCount is not 1 or (count of r) is not 6 then error "projection read count"
    if item 6 of r does not start with "2032-02-29T23:15:42" then error "local timestamp lost"
    if item 5 of r is not "2032-03-03" then error "deadline changed"
    set r to my schedulingTaskRow(fixture, true, true)
    if notesCount is not 1 or activationCount is not 2 or (count of r) is not 7 then error "combined projection"
    return "PASS"
''')

    def test_missing_date_is_null_and_non_date_fails(self):
        self.native('''
    set item 7 of fixture to missing value
    set r to my schedulingTaskRow(fixture, false, true)
    if item 6 of r is not n then error "missing is not null"
    set item 7 of fixture to "PRIVATE_MALFORMED"
    set observed to 0
    try
        set r to my schedulingTaskRow(fixture, false, true)
    on error number code
        set observed to code
    end try
    if observed is not 7120 then error "malformed converted to missing"
    return "PASS"
''')

    def test_property_failure_propagates_and_default_does_not_probe(self):
        self.native('''
    set failActivation to true
    set r to my schedulingTaskRow(fixture, false, false)
    if activationCount is not 0 then error "unrequested probe"
    set observed to 0
    try
        set r to my schedulingTaskRow(fixture, false, true)
    on error number code
        set observed to code
    end try
    if observed is not -1728 then error "property failure swallowed"
    if activationCount is not 1 then error "property retried"
    return "PASS"
''')


@unittest.skipUnless(sys.platform == 'darwin', 'AppleScript requires macOS')
class NativeWorkspaceSchedulingTests(unittest.TestCase):
    def native(self, body, *, changed_column=None):
        source = SCRIPT.with_name('workspace.applescript').read_text()
        branch = source.split('else if operation is "workspace_tasks" then\n', 1)[1].split(
            '\n                else\n                    repeat with candidate in candidates', 1)[0]
        branch = branch.replace('tell application id "com.culturedcode.ThingsMac" to set isProject to exists project id itemID',
                                'set isProject to false')
        branch = branch.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('                    end tell', '')
        if changed_column:
            marker = f'if ({changed_column} of scopeCandidates) is not'
            self.assertEqual(branch.count(marker), 1)
            changed = '{«class tslt», «class tslt»}' if changed_column == 'class' else '{"changed", missing value}'
            branch = branch.replace(marker, f'if ({changed}) is not')
        replacements = {
            'id of scopeCandidates': '{"task-a", "task-b"}',
            'name of scopeCandidates': '{"First", "Second"}',
            'status of scopeCandidates': '{"open", "completed"}',
            'name of tags of scopeCandidates': '{{}, {}}',
            'due date of scopeCandidates': '{missing value, missing value}',
            'id of project of scopeCandidates': '{missing value, missing value}',
            'id of area of scopeCandidates': '{missing value, missing value}',
            'modification date of scopeCandidates': '{d, d}',
            'class of scopeCandidates': '{«class tstk», «class tslt»}',
            '«property actd» of scopeCandidates': 'my recordedActivations()',
            'completion date of scopeCandidates': '{d, d}',
            'cancellation date of scopeCandidates': '{missing value, missing value}',
        }
        for old in sorted(replacements, key=len, reverse=True):
            branch = branch.replace(old, replacements[old])
        script = '''use framework "Foundation"
use scripting additions
property activationReads : 0
property activationValues : {}
property changeOnSecondRead : false
on recordedActivations()
    set activationReads to activationReads + 1
    if changeOnSecondRead and activationReads is 2 then return {missing value, missing value}
    return activationValues
end recordedActivations
''' + '\n'.join(handler(source, name) for name in ('dateText', 'dateTimeText', 'activationDateText', 'taskCandidate')) + '''
on run
    set d to current date
    set day of d to 1
    set year of d to 2032
    set month of d to 2
    set day of d to 29
    set time of d to 23 * hours + 15 * minutes + 42
    set activationValues to {d, missing value}
    set nullValue to current application's NSNull's |null|()
    set directArea to false
    set checkedIDs to missing value
    set history to missing value
    set rows to current application's NSMutableArray's array()
''' + body.replace('NATIVE_BRANCH', branch) + '\nend run'
        self.assertNotIn('tell application', script)
        self.assertNotIn(' of scopeCandidates', script)
        self.assertNotIn('notes of', script)
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    def test_builtin_bulk_projection_and_source_omission(self):
        self.native('''
    repeat with requested in {false, true}
        set activationReads to 0
        set rows to current application's NSMutableArray's array()
        set includeActivation to contents of requested
NATIVE_BRANCH
        if (rows's |count|() as integer) is not 2 then error "wrong membership"
        set firstRow to (rows's objectAtIndex:0) as list
        if includeActivation then
            if activationReads is not 2 then error "wrong bulk read count"
            if (count of firstRow) is not 9 then error "missing projection"
            if item 9 of firstRow does not start with "2032-02-29T23:15:42" then error "wrong observed time"
            set secondRow to (rows's objectAtIndex:1) as list
            if item 9 of secondRow is not missing value then error "missing date changed"
        else
            if activationReads is not 0 then error "unrequested property read"
            if (count of firstRow) is not 8 then error "default output changed"
        end if
    end repeat
    return "PASS"
''')

    def test_bulk_changed_activation_rejects_non_atomic_scan(self):
        self.native('''
    set includeActivation to true
    set changeOnSecondRead to true
    set observed to 0
    try
NATIVE_BRANCH
    on error number code
        set observed to code
    end try
    if observed is not 7114 then error "changed activation accepted"
    return "PASS"
''')

    def test_scoped_bulk_rejects_reordering_or_case_changes_before_property_reads(self):
        self.native('''
    set includeActivation to true
    repeat with ids in {{"task-b", "task-a"}, {"Task-a", "task-b"}, {"task-a"}}
        set checkedIDs to contents of ids
        set observed to 0
        try
NATIVE_BRANCH
        on error number code
            set observed to code
        end try
        if observed is not 7114 or activationReads is not 0 then error "unverified scope projected"
    end repeat
    set checkedIDs to {"task-a", "task-b"}
NATIVE_BRANCH
    if (rows's |count|() as integer) is not 2 or activationReads is not 2 then error "missing projection"
    return "PASS"
''')

    def test_scoped_bulk_rejects_relationship_and_kind_drift_after_projection(self):
        for column in ('id of project', 'id of area', 'class'):
            with self.subTest(column=column):
                self.native('''
    set checkedIDs to {"task-a", "task-b"}
    set includeActivation to false
    set observed to 0
    try
NATIVE_BRANCH
    on error number code
        set observed to code
    end try
    if observed is not 7114 then error "changed scope accepted"
    return "PASS"
''', changed_column=column)

    def test_bulk_misaligned_property_column_rejects_scan(self):
        self.native('''
    set includeActivation to true
    set activationValues to {d}
    set observed to 0
    try
NATIVE_BRANCH
    on error number code
        set observed to code
    end try
    if observed is not 7114 then error "misaligned activation column accepted"
    return "PASS"
''')


class SchedulingProtocolTests(unittest.TestCase):
    def test_all_seventeen_tranche23_definitions_preserved_except_authorized_projection(self):
        from hashlib import sha256
        definitions = deepcopy(TOOL_DEFINITIONS)
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        normalize_activation_definitions(definitions)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         'a8f2133170f6853b6a253e0993b5be9d9422693439dc745f6124ff806a6005fa')

    def test_synthetic_scheduling_sdk_checker_is_counts_only(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, str(root / 'scripts/check_scheduling.py'), '--fake'],
                                cwd=root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['checks']['diagnostics']['tools'], 35)
        self.assertTrue(report['checks']['detail_batch_agreement']['exact_ids'])
        self.assertEqual(report['checks']['semantic_controls']['ui_when_equivalence'], 'INCOMPLETE')
        self.assertEqual(result.stderr, '')
        for private in ('task-0000', 'synthetic-a', 'Private synthetic', 'p1.'):
            self.assertNotIn(private, result.stdout)
