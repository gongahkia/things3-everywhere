from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from applescript_test_support import app_free_handlers

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.workspace import WorkspaceReads, checked_rows, MAX_BYTES
from workspace_fixture import WorkspaceFixture

SCOPE = {'kind': 'builtin', 'id': 'Inbox'}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.adapter = WorkspaceFixture()
        self.reads = WorkspaceReads(self.adapter)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_exhaustion_over_100_is_exact_deterministic_and_bounded(self):
        ids = []
        cursor = None
        while True:
            p = self.reads.tasks(SCOPE, page_size=25, cursor=cursor)
            self.assertLessEqual(p['count'], 25)
            self.assertFalse(p['truncated'])
            ids.extend(r['id'] for r in p['tasks'])
            if not p['has_more']:
                self.assertIsNone(p['next_cursor'])
                break
            cursor = p['next_cursor']
        self.assertEqual(ids, sorted(r[0] for r in self.adapter.rows))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.reads._cursors, {})
        self.assertEqual(self.adapter.notes_calls, [])

    def test_all_collections_typed_duplicate_names_and_relationships(self):
        for kind in ('builtin', 'project', 'area', 'tag'):
            p = self.reads.collections(kind)
            self.assertTrue(all(r['kind'] == kind for r in p['collections']))
        projects = self.reads.collections('project')['collections']
        self.assertEqual(projects[0]['name'], projects[1]['name'])
        self.assertNotEqual(projects[0]['id'], projects[1]['id'])
        self.assertEqual(projects[0]['area_id'], 'area-a')
        self.assertIsNone(projects[1]['area_id'])
        self.assertEqual(self.reads.collections('tag')['collections'][0]['parent_tag_id'], 'tag-parent')

    def test_all_task_scopes_and_explicit_history(self):
        for name in ('Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday', 'Logbook'):
            self.reads.tasks({'kind': 'builtin', 'id': name})
        self.adapter.rows[0][5] = 'project-a'
        project = self.reads.tasks({'kind': 'project', 'id': 'project-a'})
        self.assertEqual(project['count'], 1)
        area = self.reads.tasks({'kind': 'area', 'id': 'area-a'})
        self.assertEqual(area['matched_count'], 204)
        self.adapter.rows[0][2] = 'completed'
        active = self.reads.tasks(SCOPE)
        logged = self.reads.tasks({'kind': 'builtin', 'id': 'Logbook'})
        self.assertEqual(active['matched_count'], 204)
        self.assertEqual(logged['count'], 1)
        self.code('INVALID_INPUT', lambda: self.reads.tasks({'kind': 'builtin', 'id': 'Trash'}))
        self.code('NOT_FOUND', lambda: self.reads.tasks({'kind': 'area', 'id': 'absent'}))
        self.code('ITEM_KIND_UNSUPPORTED', lambda: self.reads.tasks({'kind': 'project', 'id': 'area-a'}))

    def test_container_scopes_exclude_logged_and_trashed_children(self):
        for row in self.adapter.rows[:3]:
            row[5] = 'project-a'
        self.adapter.rows[1][2] = 'completed'
        self.adapter.logged_ids.add(self.adapter.rows[1][0])
        self.adapter.trashed_ids.add(self.adapter.rows[2][0])
        p = self.reads.tasks({'kind': 'project', 'id': 'project-a'})
        self.assertEqual([r['id'] for r in p['tasks']], ['task-0000'])
        for row in self.adapter.rows[:3]:
            row[5] = None
        p = self.reads.tasks({'kind': 'area', 'id': 'area-a'}, page_size=100)
        self.assertEqual(p['matched_count'], 203)
        self.assertNotIn('task-0001', [r['id'] for r in p['tasks']])
        self.assertNotIn('task-0002', [r['id'] for r in p['tasks']])

    def test_filters_before_paging_exact_unicode_and_deadline_boundaries(self):
        self.adapter.rows[0][1] = 'Needle 雪 "\\\n'
        filters = {'title_contains': 'Needle 雪', 'status': 'open', 'tags_all': ['Direct'],
                   'deadline_from': '2032-02-29', 'deadline_through': '2032-02-29'}
        p = self.reads.tasks(SCOPE, filters, page_size=1)
        self.assertEqual(p['count'], 1)
        self.assertEqual(p['tasks'][0]['id'], 'task-0000')
        self.assertFalse(p['has_more'])
        self.assertEqual(self.reads.tasks(SCOPE, {'tags_all': ['Parent']})['count'], 0)
        self.assertEqual(self.reads.tasks(SCOPE, {'title_contains': 'needle'})['count'], 0)
        self.adapter.rows[0][4] = None
        self.assertEqual(self.reads.tasks(SCOPE, {'deadline_through': '2032-02-29'})['matched_count'], 204)

    def test_filtered_multi_page_never_skips_matches(self):
        for i, row in enumerate(self.adapter.rows):
            row[3] = ['Direct'] if i % 2 else []
        result, cursor = [], None
        while True:
            p = self.reads.tasks(SCOPE, {'tags_all': ['Direct']}, page_size=7, cursor=cursor)
            result.extend(r['id'] for r in p['tasks'])
            cursor = p['next_cursor']
            if cursor is None:
                break
        self.assertEqual(result, [r[0] for i, r in enumerate(self.adapter.rows) if i % 2])

    def test_invalid_dates_ids_filters_and_argument_shapes(self):
        for filters in ({'deadline_from': '2031-02-29'}, {'deadline_from': '2032-01-02', 'deadline_through': '2032-01-01'},
                        {'deadline_from': '2032-01-01T00:00:00'}, {'status': 'trash'}, {'tags_all': ['x', 'x']},
                        {'title_contains': '\x00'}, {'start_date': '2032-01-01'}, []):
            self.code('INVALID_INPUT', lambda: self.reads.tasks(SCOPE, filters))
        for scope in ({}, {'kind': 'area', 'id': 'PRIVATE "'}, {'kind': 'tag', 'id': 'x'}, None):
            self.code('INVALID_INPUT', lambda: self.reads.tasks(scope))
        for size in (0, 101, True):
            self.code('INVALID_INPUT', lambda: self.reads.tasks(SCOPE, page_size=size))

    def test_projection_notes_only_for_current_page_and_not_empty_placeholder(self):
        p = self.reads.tasks(SCOPE, page_size=3)
        self.assertEqual(p['notes_state'], 'not_requested')
        self.assertNotIn('notes', json.dumps(p['tasks']))
        self.assertEqual(self.adapter.notes_calls, [])
        p = self.reads.tasks(SCOPE, page_size=3, include_notes=True)
        self.assertEqual(len(self.adapter.notes_calls[0]), 3)
        self.assertTrue(all('notes' in r for r in p['tasks']))
        self.assertNotIn('start_date', p['tasks'][0])

    def test_cursor_binding_malformed_expiry_restart_and_capacity(self):
        now = 0
        self.reads.clock = lambda: now
        p = self.reads.tasks(SCOPE)
        token = p['next_cursor']
        for args in ({'page_size': 24}, {'filters': {'status': 'open'}}, {'include_notes': True}):
            self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.tasks(SCOPE, cursor=token, **args))
        self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.collections('project', cursor=token))
        self.code('CURSOR_INVALID', lambda: self.reads.tasks(SCOPE, cursor='PRIVATE'))
        self.code('CURSOR_INSTANCE_MISMATCH', lambda: WorkspaceReads(self.adapter).tasks(SCOPE, cursor=token))
        for _ in range(7):
            self.reads.tasks(SCOPE)
        self.code('CURSOR_LIMIT', lambda: self.reads.tasks(SCOPE))
        self.assertEqual(len(self.reads._cursors), 8)
        self.assertNotIn('Duplicate', json.dumps(self.reads._cursors))
        now = 300
        self.code('CURSOR_UNAVAILABLE', lambda: self.reads.tasks(SCOPE, cursor=token))
        self.assertEqual(self.reads._cursors, {})

    def test_insert_delete_summary_or_note_stamp_changes_invalidate_cursor(self):
        for change in ('delete', 'insert', 'title', 'tags', 'stamp'):
            adapter = WorkspaceFixture()
            reads = WorkspaceReads(adapter)
            token = reads.tasks(SCOPE)['next_cursor']
            if change == 'delete':
                adapter.rows.pop()
            elif change == 'insert':
                adapter.rows.append(['new', 'N', 'open', [], None, None, None, 0])
            else:
                adapter.rows[0][{'title': 1, 'tags': 3, 'stamp': 7}[change]] = {'title': 'Changed', 'tags': [], 'stamp': 999}[change]
            self.code('COLLECTION_CHANGED', lambda: reads.tasks(SCOPE, cursor=token))
            self.assertEqual(reads._cursors, {})

    def test_notes_race_is_error_without_partial_page(self):
        def notes(scope, ids):
            self.adapter.rows[0][7] += 1
            return {id: 'N' for id in ids}
        self.adapter.workspace_notes = notes
        self.code('COLLECTION_CHANGED', lambda: self.reads.tasks(SCOPE, include_notes=True))

    def test_scan_and_byte_caps_and_empty_success(self):
        self.code('SNAPSHOT_LIMIT', lambda: WorkspaceReads(WorkspaceFixture(501)).tasks(SCOPE))
        self.adapter.rows = []
        p = self.reads.tasks(SCOPE)
        self.assertEqual(p['count'], 0)
        self.assertFalse(p['has_more'])
        rows = WorkspaceFixture(101).rows
        for row in rows:
            row[1] = 'x' * 20000
        self.code('SNAPSHOT_LIMIT', lambda: checked_rows({'rows': rows}, 'task'))

    def test_malformed_conflicting_unavailable_records_fail_closed(self):
        row = WorkspaceFixture(1).rows[0]
        for response in ({}, {'rows': [row[:-1]]}, {'rows': [[*row[:4], 'bad-date', *row[5:]]]},
                         {'rows': [[*row[:5], 'bad id', *row[6:]]]}, {'rows': [[*row[:3], None, *row[4:]]]}):
            self.code('INVALID_RESPONSE', lambda: checked_rows(response, 'task'))
        self.code('IDENTITY_CONFLICT', lambda: checked_rows({'rows': [row, row]}, 'task'))
        self.code('INVALID_RESPONSE', lambda: checked_rows({'rows': [['project', 'p', 'N', None, 'open', None]]}, 'area'))
        self.assertIsNone(checked_rows({'rows': [row]}, 'task')[0]['project_id'])

    def test_service_schema_operational_errors_and_no_mutation_dispatch(self):
        s = ThingsService(self.adapter)
        for code in ('PERMISSION_DENIED', 'TIMEOUT', 'SCOPE_UNAVAILABLE', 'SNAPSHOT_LIMIT'):
            self.adapter.workspace_scan = Mock(side_effect=BridgeError(code, 'Safe failure.'))
            body, error = dispatch(s, 'things_query_tasks', {'scope': SCOPE})
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], code)
        self.adapter.workspace_scan = Mock(side_effect=RuntimeError('PRIVATE'))
        body, error = dispatch(s, 'things_query_tasks', {'scope': SCOPE})
        self.assertNotIn('PRIVATE', json.dumps(body))
        self.assertTrue(error)
        body, error = dispatch(s, 'things_query_tasks', {'scope': SCOPE, 'execute': True})
        self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.assertEqual(len(TOOL_DEFINITIONS), 35)

    def test_transport_projection_structured_input_errors_and_privacy(self):
        for number, expected in ((7110, 'SCOPE_UNAVAILABLE'), (7111, 'SNAPSHOT_LIMIT'),
                                 (-1743, 'PERMISSION_DENIED'), (-1712, 'TIMEOUT'), (7113, 'PROPERTY_LIMIT')):
            run = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps(
                {'ok': False, 'error_number': number, 'private': 'PRIVATE'}).encode(), b''))
            t = AppleScriptTransport(run=run, preflight=lambda: None)
            self.code(expected, lambda: t.call('workspace_tasks', {'scope': SCOPE}))
            args, kwargs = run.call_args
            self.assertEqual(Path(args[0][1]).name, 'workspace.applescript')
            self.assertEqual(json.loads(kwargs['input'])['scope'], SCOPE)
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"ok":true,"rows":[]}', b''))
        a = ThingsAppleScriptAdapter(transport=AppleScriptTransport(run=run, preflight=lambda: None))
        self.assertEqual(a.workspace_scan({'operation': 'tasks', 'scope': SCOPE}), [])
        self.assertNotIn('include_notes', json.loads(run.call_args.kwargs['input']))
        self.assertEqual(a.workspace_notes(SCOPE, ['task-a']), {})

    def test_read_script_bounded_project_exclusion_and_summary_has_no_notes(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        summary = source.split('on summaryRow(t)')[1].split('end summaryRow')[0]
        self.assertNotIn('notes of', summary)
        self.assertIn('exists project id itemID', summary)
        self.assertIn('taskCandidate', summary)
        self.assertIn('to dos of container', source)
        self.assertIn('set matches to to dos whose id is targetID', source)
        self.assertIn('set t to my activeTask(contents of candidate)', source)
        self.assertNotIn('activate', source)
        bulk = source.split('if operation is "workspace_tasks" then')[1].split('                else\n                    repeat with candidate')[0]
        self.assertNotIn('notes of', bulk)
        self.assertNotIn('properties of', source)
        for command in ('make new', 'delete ', 'show ', 'schedule ', 'do shell script', '_private_'):
            self.assertNotIn(command, source)
        guard = source.split('on bulkEligible(')[1].split('end bulkEligible')[0]
        for check in ('my activeTaskID(itemID)', 'exists project id itemID', 'taskCandidate(class of activeReference'):
            self.assertIn(check, guard)
        for field in ('name of', 'notes of', 'tags of', 'due date', '«property actd»'):
            self.assertNotIn(field, guard)
        self.assertLess(source.index('if candidateCount > 500'), source.index('set candidateIDs to id of scopeCandidates'))
        self.assertLess(source.index('if my bulkEligible('), source.index('set allTitles to'))
        self.assertLess(bulk.index('if allIDs is not checkedIDs'), bulk.index('set allTitles to'))
        self.assertLess(bulk.index('set allDates to'), bulk.index('set allTitles to'))
        for column in ('id', 'id of project', 'id of area', 'modification date', 'class'):
            self.assertIn(f'if ({column} of scopeCandidates) is not', bulk)

    def test_project_benchmark_tracks_both_projection_paths_without_native_access(self):
        from scripts.benchmark_projects import instrument, SCRIPT
        source = SCRIPT.read_text()
        for summary in (True, False):
            profiled = instrument(source, summary=summary)
            self.assertEqual(profiled.count('my recordTime("task_enumeration"'), 1)
            self.assertEqual(profiled.count('my recordTime("bulk_properties"'), 1)
            self.assertEqual(profiled.count('my recordTime("task_properties"'), 1)
            membership = profiled.split('on activeTaskID(targetID)')[1].split('end activeTaskID')[0]
            label = 'count_active_membership' if summary else 'active_membership'
            self.assertIn(f'my recordTime("{label}"', membership)

    def test_project_measurements_release_only_their_own_cursors(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import local
        from scripts.benchmark_projects import measured_query

        class Projects:
            def workspace_scan(self, request):
                project = request['scope']['id']
                return checked_rows({'rows': [[f'{project}-{i}', 'PRIVATE', 'open', [], None, project, None, i]
                                              for i in range(2)]}, 'task')

        service = ThingsService(Projects())
        service._measurements = local()
        scope = {'kind': 'project', 'id': 'unrelated'}
        other = service.query_tasks(scope, page_size=1)['next_cursor']
        projects = [{'id': f'project-{i}'} for i in range(2 * WorkspaceReads.CAPACITY)]
        for workers in (1, 7):
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(lambda project: measured_query(service, project), projects))
            self.assertEqual([r['open_count'] for r in results], [2] * len(projects))
            self.assertEqual(list(service.workspace._cursors), [other])
            for private in ('PRIVATE', 'project-', 'p1.'):
                self.assertNotIn(private, json.dumps(results))
        self.assertFalse(service.query_tasks(scope, page_size=1, cursor=other)['has_more'])

    def test_benchmark_compares_project_ids_even_when_counts_match(self):
        from threading import local
        from scripts.benchmark_projects import measured_summary

        service = ThingsService(WorkspaceFixture(0))
        service._measurements = local()
        expected = [('project-a', 0), ('project-b', 0)]
        report = measured_summary(service, expected_projects=expected)
        self.assertEqual(report['open_counts'], [0, 0])
        self.assertNotIn('project-a', json.dumps(report))
        for changed in ([('PRIVATE', 0), expected[1]], [('project-a', 1), expected[1]], expected[:1]):
            with self.assertRaisesRegex(RuntimeError, 'comparison rejected') as caught:
                measured_summary(service, expected_projects=changed)
            self.assertNotIn('PRIVATE', str(caught.exception))

    @unittest.skipUnless(sys.platform == 'darwin', 'AppleScript helper tests require macOS')
    def test_bulk_guard_rejects_inactive_children_wrappers_and_conflicting_identity(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        guard = source[source.index('on bulkEligible('):source.index('end bulkEligible') + len('end bulkEligible')]
        guard = guard.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('end tell', '')
        guard = guard.replace('exists project id itemID', 'itemID is "wrapper"')
        guard = guard.replace('class of activeReference', 'activeReference')
        self.assertNotIn('application id', guard)
        script = app_free_handlers(source, 'taskCandidate') + guard + '''
on activeTaskID(itemID)
    if itemID is "absent" then return missing value
    if itemID is "wrong-kind" then return «class tspt»
    if itemID is "duplicate" then error number 7112
    return «class tstk»
end activeTaskID
on run
    if not my bulkEligible({"a", "b"}, 2) then error "ordinary children rejected"
    if my bulkEligible({"a", "absent"}, 2) then error "inactive accepted"
    if my bulkEligible({"wrapper", "b"}, 2) then error "wrapper accepted"
    repeat with example in {{"wrong-kind", 2, 7104}, {"duplicate", 2, 7112}, {"b", 3, 7114}}
        set observed to 0
        try
            my bulkEligible({"a", item 1 of example}, item 2 of example)
        on error number code
            set observed to code
        end try
        if observed is not (item 3 of example) then error "missing identity guard"
    end repeat
    return "PASS"
end run
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    @unittest.skipUnless(sys.platform == 'darwin', 'AppleScript helper tests require macOS')
    def test_builtin_names_and_project_exclusion(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        # Execute only the guards called by this synthetic probe.
        helpers = app_free_handlers(source, 'requireBuiltinNames', 'taskCandidate')
        synthetic = helpers + '''
on run
    my requireBuiltinNames({"Inbox", "Today", "Anytime", "Upcoming", "Someday", "Logbook"})
    set testResult to {my taskCandidate(«class tstk», false), my taskCandidate(«class tslt», false), my taskCandidate(«class tslt», true)}
    try
        my requireBuiltinNames({"Eingang", "Heute"})
        error "locale guard failed"
    on error number n
        if n is not 7110 then error number n
    end try
    try
        my taskCandidate(«class tspt», false)
        error "kind guard failed"
    on error number n
        if n is not 7104 then error number n
    end try
    return testResult
end run
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=synthetic, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'true, true, false')

    def test_cursor_positions_are_single_use_and_collection_changes_detected(self):
        first = self.reads.tasks(SCOPE)
        token = first['next_cursor']
        second = self.reads.tasks(SCOPE, cursor=token)
        self.assertNotEqual(token, second['next_cursor'])
        self.code('CURSOR_UNAVAILABLE', lambda: self.reads.tasks(SCOPE, cursor=token))
        cursor = self.reads.collections('project', page_size=1)['next_cursor']
        original = self.adapter.workspace_scan
        def changed(request):
            rows = original(request)
            if request['operation'] == 'collections':
                rows[0]['area_id'] = None
            return rows
        self.adapter.workspace_scan = changed
        self.code('COLLECTION_CHANGED', lambda: self.reads.collections('project', page_size=1, cursor=cursor))

    def test_missing_stamp_and_optional_property_errors_are_distinct(self):
        self.adapter.rows[0][7] = None
        p = self.reads.tasks(SCOPE)
        self.assertNotIn('modification_stamp', p['tasks'][0])
        self.assertNotIn('notes', p['tasks'][0])
        self.assertIsNone(p['tasks'][0]['project_id'])
        row = deepcopy(self.adapter.rows[0])
        row[7] = float('nan')
        self.code('INVALID_RESPONSE', lambda: checked_rows({'rows': [row]}, 'task'))
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"ok":false,"error_number":-1728}', b''))
        transport = AppleScriptTransport(run=run, preflight=lambda: None)
        self.code('PROPERTY_UNAVAILABLE', lambda: transport.call('workspace_tasks', {'scope': SCOPE}))
        self.code('NOT_FOUND', lambda: transport.call('get', {'id': 'task-a'}))

    def test_conflicting_parent_metadata_and_page_note_records_rejected(self):
        transport = Mock()
        adapter = ThingsAppleScriptAdapter(transport=transport)
        row = WorkspaceFixture(1).rows[0]
        transport.call.return_value = {'rows': [row]}
        self.code('IDENTITY_CONFLICT', lambda: adapter.workspace_scan(
            {'operation': 'tasks', 'scope': {'kind': 'project', 'id': 'project-a'}}))
        for rows in ([['task-a', 'N'], ['task-a', 'N']], [['other', 'N']], [['task-a', None]], [['task-a', 'N' * 20001]]):
            transport.call.return_value = {'rows': rows}
            self.code('INVALID_RESPONSE', lambda: adapter.workspace_notes(SCOPE, ['task-a']))

    def test_workspace_checker_is_counts_only_over_real_synthetic_stdio(self):
        result = subprocess.run([sys.executable, 'scripts/check_workspace.py', '--fake'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout)
        body = json.loads(result.stdout)
        self.assertEqual(body['status'], 'PASS')
        self.assertEqual(body['checks']['discovery']['tools'], 35)
        self.assertEqual(result.stderr, '')
        for secret in ('task-0000', 'Explicit notes', 'Duplicate', 'project-a', 'p1.'):
            self.assertNotIn(secret, result.stdout)
