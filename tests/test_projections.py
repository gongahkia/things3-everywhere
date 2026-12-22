"""Synthetic projection transport and instrumented production AppleScript readers."""
from copy import deepcopy
import json
import re
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter, parse_task
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT

ROW = ['task-a', 'Synthetic 雪', 'PRIVATE_SYNTHETIC\n雪 "quotes"', 'open', ['Observed'], '2032-02-29']
SUMMARY = ROW[:2] + ROW[3:]
PARENT = {'project_id': 'project-a', 'area_id': None}


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.note_reads = 0
        self.rows = [deepcopy(ROW)]
        self.override = None

        def run(args, **kwargs):
            self.assertEqual(args, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertEqual(kwargs['timeout'], 20)
            request = json.loads(kwargs['input'])
            self.calls.append(request)
            operation = request['operation']
            self.assertIn(operation, ('today', 'inbox', 'search', 'get', 'get_task_parent',
                                      'inspect_task', 'verify_task', 'inspect_creation'))
            include_notes = request.get('include_notes', True)
            rows = []
            for row in self.rows[:request.get('limit', 100)]:
                if include_notes:
                    self.note_reads += 1
                    rows.append(deepcopy(row))
                else:
                    rows.append(deepcopy(row[:2] + row[3:]))
            response = {'ok': True}
            if operation in ('today', 'inbox', 'search'):
                response.update(rows=rows, has_more=len(self.rows) > request['limit'])
            else:
                response.update(row=rows[0], kind='to do')
                if operation == 'get_task_parent':
                    response['parent_context'] = PARENT
                if operation == 'verify_task':
                    response['rows'] = rows
                if operation == 'inspect_creation':
                    response['placement'] = {'project_id': None, 'area_id': None, 'inbox': True, 'inbox_matches': 1}
            if self.override is not None:
                response = self.override
            return subprocess.CompletedProcess(args, 0, json.dumps(response).encode(), b'PRIVATE_DIAGNOSTIC')

        self.run = Mock(side_effect=run)
        self.transport = AppleScriptTransport(run=self.run, preflight=lambda: None)
        self.adapter = ThingsAppleScriptAdapter(transport=self.transport)
        self.service = ThingsService(self.adapter)

    def tool(self, name, **args):
        body, error = dispatch(self.service, 'things_' + name, args)
        self.assertFalse(error, body)
        return body

    def lists(self, name, include_notes):
        args = {'query': 'Synthetic'} if name == 'search' else {}
        body = self.tool(name, include_notes=include_notes, **args)
        self.assertEqual(self.calls[-1]['include_notes'], include_notes)
        self.assertEqual(body['tasks'][0], parse_task(ROW).public(include_notes=include_notes))
        self.assertEqual(self.note_reads, int(include_notes))
        self.assertEqual(len(self.calls), 1)

    def test_today_without_notes(self):
        self.lists('today', False)

    def test_today_with_notes(self):
        self.lists('today', True)

    def test_inbox_without_notes(self):
        self.lists('inbox', False)

    def test_inbox_with_notes(self):
        self.lists('inbox', True)

    def test_search_without_notes(self):
        self.lists('search', False)

    def test_search_with_notes(self):
        self.lists('search', True)

    def test_convenience_defaults_omit_source_notes(self):
        for name in ('today', 'inbox', 'search'):
            body = self.tool(name, **({'query': 'Synthetic'} if name == 'search' else {}))
            self.assertEqual(body['limit'], 50)
            self.assertNotIn('notes', body['tasks'][0])
        self.assertEqual(self.note_reads, 0)
        self.assertEqual(len(self.calls), 3)

    def test_task_default_and_explicit_full_notes(self):
        for args in ({}, {'include_notes': True}):
            self.assertEqual(self.tool('get_task', id='task-a', **args)['task'], parse_task(ROW).public())
            self.assertTrue(self.calls[-1]['include_notes'])
        self.assertEqual(self.note_reads, 2)

    def test_task_excludes_notes_at_source(self):
        body = self.tool('get_task', id='task-a', include_notes=False)
        self.assertEqual(body, {'task': parse_task(ROW).public(include_notes=False)})
        self.assertEqual(self.calls, [{'operation': 'get', 'id': 'task-a', 'include_notes': False}])
        self.assertEqual(self.note_reads, 0)

    def test_parent_and_notes_projection_use_one_call(self):
        body = self.tool('get_task', id='task-a', include_parent=True, include_notes=False)
        self.assertEqual(body['parent_context'], PARENT)
        self.assertEqual(body['task'], parse_task(ROW).public(include_notes=False))
        self.assertEqual(self.note_reads, 0)
        self.assertEqual(self.calls, [{'operation': 'get_task_parent', 'id': 'task-a', 'include_notes': False}])

    def test_omitted_empty_and_content_are_distinct(self):
        projected = parse_task(SUMMARY, include_notes=False)
        empty = parse_task([*ROW[:2], '', *ROW[3:]])
        full = parse_task(ROW)
        self.assertIsNone(projected.notes)
        self.assertEqual(empty.notes, '')
        self.assertEqual(full.notes, ROW[2])
        self.assertNotIn('notes', projected.public(include_notes=False))
        self.assertEqual(empty.public()['notes'], '')
        with self.assertRaises(BridgeError) as caught:
            projected.public()
        self.assertEqual(caught.exception.code, 'INVALID_RESPONSE')

    def test_strict_full_and_projected_row_shapes(self):
        for notes in (True, False):
            valid = ROW if notes else SUMMARY
            self.assertEqual(parse_task(valid, include_notes=notes).id, 'task-a')
            invalid = [None, [], valid[:-1], [*valid, 'extra'], SUMMARY if notes else ROW]
            for row in invalid:
                with self.subTest(notes=notes, row=row), self.assertRaises(BridgeError):
                    parse_task(row, include_notes=notes)
        with self.assertRaises(BridgeError):
            parse_task([*ROW[:2], None, *ROW[3:]])

    def test_invalid_property_types_and_identity(self):
        for notes in (True, False):
            base = ROW if notes else SUMMARY
            positions = {0: ['bad id', None, 2], 1: [None, 2],
                         3 if notes else 2: ['invalid', None, []],
                         4 if notes else 3: [None, 'tags', [None]],
                         5 if notes else 4: ['', 'not-a-date', 2]}
            if notes:
                positions[2] = [None, 2, []]
            for index, values in positions.items():
                for value in values:
                    row = deepcopy(base); row[index] = value
                    with self.subTest(notes=notes, index=index, value=value), self.assertRaises(BridgeError):
                        parse_task(row, include_notes=notes)

    def test_bad_projection_arguments_never_dispatch(self):
        for value in (None, 0, 1, 'false', [], {}):
            for name, args in [('today', {}), ('inbox', {}), ('search', {'query': 'Synthetic'}),
                               ('get_task', {'id': 'task-a'})]:
                body, error = dispatch(self.service, 'things_' + name, {**args, 'include_notes': value})
                self.assertTrue(error)
                self.assertEqual(body['error']['code'], 'INVALID_INPUT')
            with self.assertRaises(BridgeError):
                self.adapter.get_task('task-a', include_notes=value)
            with self.assertRaises(BridgeError):
                self.transport.call('get', {'id': 'task-a', 'include_notes': value})
            with self.assertRaises(BridgeError):
                parse_task(SUMMARY, include_notes=value)
        self.run.assert_not_called()

    def test_unknown_projection_properties_rejected(self):
        for extra in ({'properties': ['notes']}, {'projection': 'notes of t'}, {'include_parent': 'true'}):
            self.assertTrue(dispatch(self.service, 'things_get_task', {'id': 'task-a', **extra})[1])
        self.run.assert_not_called()

    def test_full_snapshot_operations_reject_projection(self):
        for operation in ('inspect_task', 'verify_task', 'inspect_creation', 'show_task',
                          'workspace_tasks', 'workspace_notes', 'prepare_creation', 'create'):
            with self.subTest(operation=operation), self.assertRaises(BridgeError) as caught:
                self.transport.call(operation, {'id': 'task-a', 'include_notes': False})
            self.assertEqual(caught.exception.code, 'INVALID_INPUT')
        self.run.assert_not_called()

    def test_missing_requested_notes_is_error_not_empty(self):
        self.override = {'ok': True, 'row': SUMMARY}
        body, error = dispatch(self.service, 'things_get_task', {'id': 'task-a'})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.assertNotIn('PRIVATE', json.dumps(body))

    def test_unrequested_notes_from_malformed_backend_rejected(self):
        self.override = {'ok': True, 'row': ROW}
        body, error = dispatch(self.service, 'things_get_task', {'id': 'task-a', 'include_notes': False})
        self.assertTrue(error)
        self.assertNotIn('PRIVATE', json.dumps(body))

    def test_wrong_exact_id_rejected_with_or_without_parent(self):
        for parent in (False, True):
            body, error = dispatch(self.service, 'things_get_task',
                                   {'id': 'other', 'include_notes': False, 'include_parent': parent})
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_projected_permission_timeout_partial_and_missing_results(self):
        for response, code in [({'ok': False, 'error_number': -1743}, 'PERMISSION_DENIED'),
                               ({'ok': False, 'error_number': -1712}, 'TIMEOUT'),
                               ({'ok': False, 'error_number': -1728}, 'NOT_FOUND'),
                               ({'ok': False, 'error_number': 7106}, 'TASK_LOOKUP_AMBIGUOUS'),
                               ({'ok': True}, 'INVALID_RESPONSE'),
                               ({'ok': True, 'rows': [SUMMARY, ['private']], 'has_more': False}, 'INVALID_RESPONSE')]:
            self.override = {**response, 'message': ROW[2]}
            name = 'things_today' if 'rows' in response else 'things_get_task'
            args = {} if name == 'things_today' else {'id': 'task-a'}
            body, error = dispatch(self.service, name, {**args, 'include_notes': False})
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], code)
            self.assertNotIn('PRIVATE', json.dumps(body))

    def test_process_timeout_single_attempt(self):
        self.run.side_effect = subprocess.TimeoutExpired('PRIVATE', 20)
        body, error = dispatch(self.service, 'things_today', {})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'TIMEOUT')
        self.assertNotIn('PRIVATE', json.dumps(body))
        self.run.assert_called_once()

    def test_oversized_response_rejected_without_private_diagnostics(self):
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([], 0, b'PRIVATE' * 600000, b'PRIVATE')
        body, error = dispatch(self.service, 'things_today', {})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.assertNotIn('PRIVATE', json.dumps(body))

    def test_legacy_100_result_limit_independent_of_500_candidates(self):
        self.rows = [[f'task-{n:04}', *ROW[1:]] for n in range(601)]
        for name in ('today', 'inbox', 'search'):
            args = {'query': 'Synthetic'} if name == 'search' else {}
            page = self.tool(name, limit=100, **args)
            self.assertEqual(page['count'], 100)
            self.assertTrue(page['has_more'])
            self.assertEqual(len(page['tasks']), 100)
        self.assertEqual(self.note_reads, 0)
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(c['operation'] in ('today', 'inbox', 'search') for c in self.calls))

    def test_synthetic_response_size_and_invocation_comparison(self):
        self.rows = [[f'task-{n:04}', *ROW[1:2], '雪' * 20000, *ROW[3:]] for n in range(25)]
        without = self.tool('today')
        self.assertEqual(self.note_reads, 0)
        with_notes = self.tool('today', include_notes=True)
        self.assertEqual(self.note_reads, 25)
        self.assertEqual(len(self.calls), 2)
        self.assertLess(len(json.dumps(without)), len(json.dumps(with_notes)))
        self.assertEqual(without['tasks'], [{k: v for k, v in t.items() if k != 'notes'} for t in with_notes['tasks']])

    def test_manual_full_snapshots_and_notes_conflict(self):
        prepared = self.service.prepare_manual_change('task-a', 'rename', 'New title')
        self.assertEqual(prepared['outcome'], 'prepared')
        self.assertEqual(self.note_reads, 1)
        self.rows[0][2] = 'Changed synthetic notes'
        result = self.service.verify_manual_change(prepared['session_id'])
        self.assertEqual(result['reason'], 'UNEXPECTED_FIELDS_CHANGED')
        self.assertIn('notes', result['unexpected_fields'])
        self.assertEqual(self.note_reads, 2)
        self.assertEqual([c['operation'] for c in self.calls], ['inspect_task', 'verify_task'])
        self.assertTrue(all('include_notes' not in c for c in self.calls))
        self.assertEqual(self.service.verify_manual_change(prepared['session_id'])['reason'], 'SESSION_CONSUMED')

    def test_existing_previews_do_not_fetch_original_notes(self):
        for fields in ({'title': 'New'}, {'notes': 'Proposed notes'}, {'tags': []}, {'deadline': '2032-02-29'}):
            result = self.service.update_task('task-a', fields)
            self.assertEqual(result['outcome'], 'preview')
            self.assertEqual(result['fields'], fields)
            self.assertEqual(result['execution_blockers'], ['READ_ONLY', 'RECURRENCE_UNSAFE'])
        result = self.service.complete_task('task-a')
        self.assertEqual(result['outcome'], 'preview')
        self.assertEqual(result['execution_blockers'], ['READ_ONLY', 'RECURRENCE_UNSAFE'])
        self.assertEqual(self.note_reads, 0)
        self.assertEqual(len(self.calls), 5)
        self.assertTrue(all(c == {'operation': 'get', 'id': 'task-a', 'include_notes': False} for c in self.calls))

    def test_manual_never_accepts_unfetched_snapshot(self):
        self.override = {'ok': True, 'kind': 'to do', 'row': SUMMARY}
        result = self.service.prepare_manual_change('task-a', 'rename', 'New title')
        self.assertEqual(result['outcome'], 'unavailable')
        self.assertEqual(result['reason'], 'INVALID_RESPONSE')
        self.assertFalse(self.service.handoffs._sessions)

    def test_creation_exact_notes_and_default_verification_remain_full(self):
        destination = {'kind': 'builtin', 'id': 'Inbox'}
        for notes in ('', ROW[2]):
            self.rows[0][2] = notes
            actual = self.service._verify_written_task('task-a', {'notes': notes}, destination=destination)
            self.assertTrue(actual['content_verified'])
            self.assertEqual(actual['task']['notes'], notes)
            self.assertEqual(self.calls[-1]['operation'], 'inspect_creation')
            self.assertNotIn('include_notes', self.calls[-1])
        self.rows[0][2] = 'Mismatch'
        with self.assertRaises(BridgeError) as caught:
            self.service._verify_written_task('task-a', {'notes': ''}, destination=destination)
        self.assertEqual(caught.exception.code, 'WRITE_UNVERIFIED')
        self.assertEqual(self.note_reads, 3)
        self.override = {'ok': True, 'kind': 'to do', 'row': SUMMARY}
        with self.assertRaises(BridgeError) as caught:
            self.service._verify_written_task('task-a', {'notes': ''}, destination=destination)
        self.assertEqual(caught.exception.code, 'WRITE_UNVERIFIED')
        self.assertEqual(caught.exception.verification_code, 'INVALID_RESPONSE')

    def test_capabilities_describe_projection_without_permission_change(self):
        for enabled in (False, True):
            model = operation_capabilities(WritePolicy(enabled))
            self.assertEqual(len(model['operations']), 75)
            for name in ('today', 'inbox', 'search', 'task'):
                operation = model['operations']['read.' + name]
                self.assertEqual(operation['authorization'], 'read_only')
                self.assertEqual(operation['constraints']['notes_fetch'], 'only_when_include_notes_true')
                self.assertEqual(operation['constraints']['notes_output_default'], name == 'task')
            self.assertTrue(model['operations']['read.task_parents']['constraints']['combined_notes_projection'])


def handler(source, name):
    return source[source.index('on ' + name + '('):source.index('end ' + name) + len('end ' + name)]


@unittest.skipUnless(sys.platform == 'darwin', 'Requires AppleScript and Foundation')
class NativeProjectionTests(unittest.TestCase):
    def native(self, body):
        source = SCRIPT.read_text()
        projected = handler(source, 'projectedTaskRow')
        projected = projected.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        replacements = {'id of t': 'item 1 of t', 'name of t': 'item 2 of t',
                        'notes of t': 'my observedNotes(t)', 'status of t': 'item 4 of t',
                        'name of tags of t': 'item 5 of t', 'my dateText(due date of t)': 'item 6 of t'}
        for original in sorted(replacements, key=len, reverse=True):
            projected = projected.replace(original, replacements[original])
        parent = handler(source, 'taskParent').replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        parent = parent.replace('my nullableID(project of t)', 'item 7 of t').replace('my nullableID(area of t)', 'item 8 of t')
        collection = handler(source, 'collectionDetails') + '\n' + handler(source, 'containerDetails')
        collection = collection.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        properties = {
            'id of targetCollection': 'item 1 of targetCollection',
            'name of targetCollection': 'item 2 of targetCollection',
            'notes of targetCollection': 'my observedNotes(targetCollection)',
            'status of targetCollection': 'item 4 of targetCollection',
            'name of tags of targetCollection': 'item 5 of targetCollection',
            'tags of targetCollection': 'item 5 of targetCollection',
            'my dateText(due date of targetCollection)': 'item 6 of targetCollection',
            'my nullableID(area of targetCollection)': 'item 7 of targetCollection',
        }
        for original in sorted(properties, key=len, reverse=True):
            collection = collection.replace(original, properties[original])
        scheduling = handler(source, 'schedulingTaskRow').replace(
            'tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of t',
            'set observedActivation to missing value')
        script = '''use framework "Foundation"
property noteReads : 0
property taskRows : {}
property failNotes : false
on observedNotes(t)
    set noteReads to noteReads + 1
    if failNotes then error number -1728
    return item 3 of t
end observedNotes
on handoffTasks(targetID, allowLogbook)
    return taskRows
end handoffTasks
on scopedContainer(scope)
    return item 1 of taskRows
end scopedContainer
''' + projected + '\n' + scheduling + '\n' + handler(source, 'activationRequested') + '\n' + parent + '\n' + collection + '\n' + handler(source, 'taskRow') + '\n' + handler(source, 'taskNotesRequested') + '\n' + handler(source, 'jsonText') + '''
on run
    set n to current application's NSNull's |null|()
    set fixture to {"task-a", "Synthetic", "Private synthetic notes", "open", {"Tag"}, n, "project-a", n}
    set taskRows to {fixture}
''' + body + '\nend run'
        self.assertNotIn('tell application', script)
        self.assertNotIn('notes of', script)
        process = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stdout.strip(), 'PASS')

    def test_production_row_branch_counts_actual_notes_expression(self):
        self.native('''
    set withoutNotes to my projectedTaskRow(fixture, false)
    if noteReads is not 0 or (count of withoutNotes) is not 5 then error "excluded notes read"
    set withNotes to my projectedTaskRow(fixture, true)
    if noteReads is not 1 or (count of withNotes) is not 6 then error "requested notes missing"
    if item 3 of withNotes is not item 3 of fixture then error "wrong notes"
    set fullSnapshot to my taskRow(fixture)
    if noteReads is not 2 then error "snapshot did not fetch notes"
    return "PASS"
''')

    def test_project_notes_opt_in_and_area_properties_unchanged(self):
        self.native('''
    repeat with collectionKind in {"project", "area"}
        repeat with requested in {false, true}
            set noteReads to 0
            set request to current application's NSMutableDictionary's dictionary()
            request's setObject:(contents of collectionKind) forKey:"kind"
            request's setObject:"task-a" forKey:"id"
            request's setObject:(contents of requested) forKey:"include_notes"
            set d to my collectionDetails(request)
            if (contents of collectionKind) is "project" and (contents of requested) then
                if noteReads is not 1 then error "requested project notes absent"
                if (d's objectForKey:"notes") as text is not item 3 of fixture then error "notes differ"
            else
                if noteReads is not 0 then error "unrequested collection notes read"
                if (d's objectForKey:"notes") is not missing value then error "unrequested notes returned"
            end if
            if (contents of collectionKind) is "area" and (d's |count|() as integer) is not 4 then error "area properties changed"
        end repeat
    end repeat
    return "PASS"
''')

    def test_unavailable_notes_only_fail_requested_reads(self):
        self.native('''
    set failNotes to true
    set projected to my projectedTaskRow(fixture, false)
    if noteReads is not 0 then error "excluded failing property accessed"
    set observedError to 0
    try
        set fullRow to my taskRow(fixture)
    on error number n
        set observedError to n
    end try
    if observedError is not -1728 or noteReads is not 1 then error "read failure hidden as empty"
    return "PASS"
''')

    def detail_branch(self):
        source = SCRIPT.read_text()
        branch = source.split('else if operation is "get" or operation is "get_task_parent" then\n', 1)[1]
        branch = branch.split('            else\n                set includeNotes', 1)[0]
        branch = re.sub(r'                tell application id "com.culturedcode.ThingsMac".*?                end tell\n', '', branch, count=1, flags=re.S)
        return branch

    def test_production_detail_and_parent_paths_no_secondary_notes_reads(self):
        self.native('''
    repeat with op in {"get", "get_task_parent"}
        repeat with requested in {false, true}
            set noteReads to 0
            set operation to contents of op
            set request to current application's NSMutableDictionary's dictionary()
            request's setObject:"task-a" forKey:"id"
            request's setObject:(contents of requested) forKey:"include_notes"
            set response to current application's NSMutableDictionary's dictionary()
''' + self.detail_branch() + '''
            if (contents of requested) then
                if noteReads is not 1 then error "redundant full notes read"
            else
                if noteReads is not 0 then error "secondary notes read"
            end if
            if operation is "get_task_parent" then
                set p to response's objectForKey:"parent_context"
                if (p's objectForKey:"project_id") as text is not "project-a" then error "missing parent"
            end if
        end repeat
    end repeat
    return "PASS"
''')

    def test_projected_duplicate_records_fail_closed_without_notes(self):
        self.native('''
    set taskRows to {fixture, fixture}
    set request to current application's NSMutableDictionary's dictionary()
    request's setObject:"task-a" forKey:"id"
    request's setObject:false forKey:"include_notes"
    set operation to "get_task_parent"
    set response to current application's NSMutableDictionary's dictionary()
    set observedError to 0
    try
''' + self.detail_branch() + '''
    on error number n
        set observedError to n
    end try
    if observedError is not 7106 or noteReads is not 0 then error "duplicate ambiguity not rejected"
    return "PASS"
''')

    def test_full_duplicate_equality_and_conflicts_are_preserved(self):
        self.native('''
    repeat with variation in {"identical", "notes", "parent"}
        copy fixture to otherFixture
        if (contents of variation) is "notes" then set item 3 of otherFixture to "Changed synthetic notes"
        if (contents of variation) is "parent" then set item 7 of otherFixture to "project-b"
        set taskRows to {fixture, otherFixture}
        set request to current application's NSMutableDictionary's dictionary()
        request's setObject:"task-a" forKey:"id"
        request's setObject:true forKey:"include_notes"
        set operation to "get_task_parent"
        set response to current application's NSMutableDictionary's dictionary()
        set observedError to 0
        set noteReads to 0
        try
''' + self.detail_branch() + '''
        on error number n
            set observedError to n
        end try
        if noteReads is not 2 then error "duplicate read count wrong"
        if (contents of variation) is "identical" then
            if observedError is not 0 then error "equal duplicate rejected"
        else
            if observedError is not 7106 then error "conflicting duplicate accepted"
        end if
    end repeat
    return "PASS"
''')

    def test_production_convenience_loop_100_limit_with_over_500_candidates(self):
        source = SCRIPT.read_text()
        branch = '                set includeNotes' + source.split('            else\n                set includeNotes', 1)[1]
        branch = branch.split('            end if\n        end timeout', 1)[0]
        branch = re.sub(r'                tell application id "com.culturedcode.ThingsMac".*?                end tell\n', '                set candidates to taskRows\n', branch, count=1, flags=re.S)
        # each operation/projection pair models one request with its own subprocess budget.
        for operation in ('today', 'inbox', 'search'):
            for requested in (False, True):
                with self.subTest(operation=operation, include_notes=requested):
                    self.native('''
    set taskRows to {}
    repeat 601 times
        set end of taskRows to fixture
    end repeat
    set noteReads to 0
    set operation to ''' + json.dumps(operation) + '''
    set requested to ''' + str(requested).lower() + '''
    set request to current application's NSMutableDictionary's dictionary()
    request's setObject:100 forKey:"limit"
    request's setObject:requested forKey:"include_notes"
    set response to current application's NSMutableDictionary's dictionary()
''' + branch + '''
    if (rows's |count|() as integer) is not 100 then error "limit changed"
    if not ((response's objectForKey:"has_more") as boolean) then error "truncation missing"
    if requested then
        if noteReads is not 100 then error "requested notes count wrong"
    else
        if noteReads is not 0 then error "excluded notes read"
    end if
    return "PASS"
''')
