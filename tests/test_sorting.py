import json
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.workspace import WorkspaceReads, SORT_MODES, native_history_value
from lifecycle_fixture import LifecycleTransport, LOGBOOK, WINDOW
from workspace_fixture import WorkspaceFixture
from test_notes_search import NotesFixture


SCOPE = {'kind': 'builtin', 'id': 'Today'}


class SortingTests(unittest.TestCase):
    def setUp(self):
        self.adapter = WorkspaceFixture(6)
        for row, title, deadline in zip(self.adapter.rows,
                ('雪', 'a', 'A', 'a', 'é', 'e\u0301'),
                (None, '2032-02-02', '2032-02-01', '2032-02-02', None, '2032-02-03')):
            row[1], row[4] = title, deadline
        self.adapter.rows.reverse()
        self.reads = WorkspaceReads(self.adapter)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def query(self, **kwargs):
        return self.reads.tasks(SCOPE, **kwargs)

    def ids(self, page):
        return [r['id'] for r in page['tasks']]

    def test_default_and_explicit_default_preserve_output(self):
        implicit = self.query()
        explicit = self.query(sort='stable_id_asc')
        self.assertEqual(implicit, explicit)
        self.assertEqual(self.ids(implicit), [f'task-{i:04}' for i in range(6)])
        self.assertEqual(implicit['ordering'], 'stable_id_ascending')
        self.assertEqual(set(implicit), {'tasks', 'count', 'page_size', 'has_more', 'next_cursor',
            'matched_count', 'scanned_count', 'scan_cap', 'truncated', 'ordering', 'consistency',
            'cursor_ttl_seconds', 'notes_state', 'limitations'})

    def test_explicit_default_can_continue_omitted_default(self):
        p = self.query(page_size=1)
        q = self.query(page_size=1, cursor=p['next_cursor'], sort='stable_id_asc')
        self.assertEqual(self.ids(q), ['task-0001'])

    def test_title_ascending_unicode_case_sensitive_no_normalization(self):
        p = self.query(sort='title_asc')
        self.assertEqual(self.ids(p), ['task-0002', 'task-0001', 'task-0003', 'task-0005', 'task-0004', 'task-0000'])
        self.assertEqual([t['title'] for t in p['tasks']], ['A', 'a', 'a', 'e\u0301', 'é', '雪'])
        self.assertEqual(p['ordering'], 'title_asc')

    def test_title_descending_keeps_same_title_ids_ascending(self):
        p = self.query(sort='title_desc')
        self.assertEqual(self.ids(p), ['task-0000', 'task-0004', 'task-0005', 'task-0001', 'task-0003', 'task-0002'])

    def test_deadline_ascending_missing_last_and_equal_dates_id_ascending(self):
        self.assertEqual(self.ids(self.query(sort='deadline_asc')),
                         ['task-0002', 'task-0001', 'task-0003', 'task-0005', 'task-0000', 'task-0004'])

    def test_deadline_descending_missing_still_last_and_ties_id_ascending(self):
        self.assertEqual(self.ids(self.query(sort='deadline_desc')),
                         ['task-0005', 'task-0001', 'task-0003', 'task-0002', 'task-0000', 'task-0004'])

    def test_all_missing_dates_keep_stable_id_order_in_both_directions(self):
        for row in self.adapter.rows:
            row[4] = None
        for sort in ('deadline_asc', 'deadline_desc'):
            self.assertEqual(self.ids(self.query(sort=sort)), [f'task-{i:04}' for i in range(6)])

    def test_sorting_happens_before_page_even_beyond_original_first_25(self):
        adapter = WorkspaceFixture(80)
        adapter.rows[-1][4] = '2000-01-01'
        p = WorkspaceReads(adapter).tasks(SCOPE, sort='deadline_asc')
        self.assertEqual(p['tasks'][0]['id'], 'task-0079')
        self.assertEqual((p['matched_count'], p['page_size']), (80, 25))

    def test_summary_filters_and_deadline_range_precede_sort_and_paging(self):
        p = self.query(filters={'status': 'open', 'tags_all': ['Direct'], 'title_contains': 'a',
            'deadline_from': '2032-02-02', 'deadline_through': '2032-02-02'}, sort='title_desc', page_size=1)
        self.assertEqual((p['scanned_count'], p['matched_count'], p['count']), (6, 2, 1))
        self.assertEqual(self.ids(p), ['task-0001'])
        q = self.query(filters={'status': 'open', 'tags_all': ['Direct'], 'title_contains': 'a',
            'deadline_from': '2032-02-02', 'deadline_through': '2032-02-02'}, sort='title_desc',
            page_size=1, cursor=p['next_cursor'])
        self.assertEqual(self.ids(q), ['task-0003'])

    def test_all_modes_walk_small_pages_without_duplicates_or_skips(self):
        for sort in SORT_MODES[:5]:
            with self.subTest(sort=sort):
                expected = self.ids(self.query(sort=sort))
                for size in (1, 2, 3):
                    actual, cursor = [], None
                    while True:
                        p = self.query(sort=sort, page_size=size, cursor=cursor)
                        actual.extend(self.ids(p))
                        cursor = p['next_cursor']
                        if cursor is None:
                            break
                    self.assertEqual(actual, expected)
                    self.assertEqual(len(actual), len(set(actual)))

    def test_sort_mismatch_preserves_original_cursor_until_valid_use(self):
        p = self.query(sort='deadline_asc', page_size=1)
        for sort in ('title_asc', 'deadline_desc', 'stable_id_asc'):
            self.code('CURSOR_INCOMPATIBLE', lambda: self.query(sort=sort, page_size=1, cursor=p['next_cursor']))
        q = self.query(sort='deadline_asc', page_size=1, cursor=p['next_cursor'])
        self.assertEqual(self.ids(q), ['task-0001'])

    def test_sorted_cursor_is_single_use_expiring_and_process_local(self):
        now = 0
        self.reads.clock = lambda: now
        args = dict(sort='title_desc', page_size=1)
        p = self.query(**args)
        self.code('CURSOR_INSTANCE_MISMATCH', lambda: WorkspaceReads(self.adapter).tasks(SCOPE, **args, cursor=p['next_cursor']))
        q = self.query(**args, cursor=p['next_cursor'])
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(**args, cursor=p['next_cursor']))
        now = 300
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(**args, cursor=q['next_cursor']))

    def test_title_deadline_insertion_and_deletion_invalidate_sorted_walks(self):
        for change in ('title', 'deadline', 'insert', 'delete'):
            self.setUp()
            args = dict(sort='deadline_desc' if change == 'deadline' else 'title_asc', page_size=1)
            p = self.query(**args)
            if change == 'delete':
                self.adapter.rows.pop()
            elif change == 'insert':
                self.adapter.rows.append(['new', 'A', 'open', [], None, None, None, None])
            else:
                self.adapter.rows[-1][1 if change == 'title' else 4] = 'Changed' if change == 'title' else '2033-01-01'
            self.code('COLLECTION_CHANGED', lambda: self.query(**args, cursor=p['next_cursor']))
            self.assertEqual(self.reads._cursors, {})

    def test_no_notes_or_lifecycle_reads_for_title_and_deadline_sort(self):
        for sort in SORT_MODES[:5]:
            p = self.query(sort=sort)
            self.assertNotIn('notes', json.dumps(p['tasks']))
            self.assertNotIn('field_availability', json.dumps(p['tasks']))
        self.assertEqual(self.adapter.notes_calls, [])
        self.assertTrue(all('history' not in r and r['scope'] == SCOPE for r in self.adapter.scan_calls))

    def test_notes_projection_only_fetches_sorted_page(self):
        p = self.query(sort='deadline_asc', include_notes=True, page_size=1)
        self.assertEqual(self.adapter.notes_calls, [['task-0002']])
        self.assertEqual(p['notes_state'], 'requested')

    def test_notes_search_before_sort_reuses_notes_and_keeps_candidate_digest(self):
        adapter = NotesFixture(80)
        adapter.rows[50][1], adapter.rows[79][1] = 'Z', 'A'
        for index in (50, 79):
            adapter.notes[f'task-{index:04}'] = 'PRIVATE needle'
        reads = WorkspaceReads(adapter)
        args = dict(filters={'notes_contains': 'needle'}, sort='title_asc', page_size=1, include_notes=True)
        p = reads.tasks(SCOPE, **args)
        self.assertEqual(self.ids(p), ['task-0079'])
        self.assertEqual((p['matched_count'], p['notes_search']['searched_count']), (2, 80))
        self.assertEqual(len(adapter.notes_calls), 1)
        state = json.dumps(reads._cursors)
        self.assertNotIn('PRIVATE', state)
        self.assertNotIn('task-0079', state)
        self.assertNotIn('"tasks"', state.replace('"operation": "tasks"', ''))
        adapter.notes['task-0000'] = 'PRIVATE changed nonmatch'
        self.code('COLLECTION_CHANGED', lambda: reads.tasks(SCOPE, **args, cursor=p['next_cursor']))

    def test_sort_does_not_bypass_scope_notes_candidate_or_text_budgets(self):
        self.code('SNAPSHOT_LIMIT', lambda: WorkspaceReads(WorkspaceFixture(501)).tasks(SCOPE, sort='title_asc'))
        adapter = NotesFixture(101)
        reads = WorkspaceReads(adapter)
        self.code('NOTES_SEARCH_LIMIT', lambda: reads.tasks(SCOPE, {'notes_contains': 'needle'}, sort='title_desc'))
        self.assertEqual(adapter.notes_calls, [])
        adapter.rows.pop()
        adapter.notes['task-0000'] = 'x' * 20001
        self.code('PROPERTY_LIMIT', lambda: reads.tasks(SCOPE, {'notes_contains': 'needle'}, sort='title_asc'))
        adapter.notes = {r[0]: '雪' * 2000 for r in adapter.rows}
        self.code('NOTES_SEARCH_LIMIT', lambda: reads.tasks(SCOPE, {'notes_contains': 'needle'}, sort='deadline_desc'))

    def test_notes_search_sorted_pages_preserve_all_matching_ids(self):
        adapter = NotesFixture(80)
        adapter.rows[50][1], adapter.rows[79][1] = 'Z', 'A'
        adapter.notes['task-0050'] = adapter.notes['task-0079'] = 'PRIVATE needle'
        reads = WorkspaceReads(adapter)
        args = dict(filters={'notes_contains': 'needle', 'status': 'open'}, sort='title_asc', page_size=1)
        first = reads.tasks(SCOPE, **args)
        last = reads.tasks(SCOPE, **args, cursor=first['next_cursor'])
        self.assertEqual(self.ids(first) + self.ids(last), ['task-0079', 'task-0050'])
        self.assertIsNone(last['next_cursor'])
        self.assertEqual([len(ids) for ids in adapter.notes_calls], [80, 80])
        self.assertNotIn('PRIVATE', json.dumps(first) + json.dumps(last))

    def test_default_contract_matches_saved_legacy_shape_for_all_old_arguments(self):
        p = self.query(filters={'status': 'open'}, include_notes=True, page_size=2)
        self.assertEqual(self.ids(p), ['task-0000', 'task-0001'])
        self.assertEqual(p['ordering'], 'stable_id_ascending')
        self.assertEqual(p['notes_state'], 'requested')
        self.assertEqual(set(p['tasks'][0]), {'kind', 'id', 'title', 'status', 'tags', 'deadline',
                                           'project_id', 'area_id', 'notes'})

    def test_invalid_sort_modes_fail_before_read_at_service_and_dispatch(self):
        service = ThingsService(self.adapter)
        for sort in ('native', '', 'completed', None, True, [], {}):
            self.code('INVALID_INPUT', lambda: service.query_tasks(SCOPE, sort=sort))
            body, error = dispatch(service, 'things_query_tasks', {'scope': SCOPE, 'sort': sort})
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.assertEqual(self.adapter.scan_calls, [])

    def test_schema_forwarding_and_task_free_capabilities(self):
        definition = next(d for d in TOOL_DEFINITIONS if d['name'] == 'things_query_tasks')
        schema = definition['inputSchema']['properties']['sort']
        self.assertEqual(schema['enum'], list(SORT_MODES))
        self.assertEqual(schema['type'], 'string')
        self.assertEqual(schema['default'], 'stable_id_asc')
        service = ThingsService(self.adapter)
        p, error = dispatch(service, 'things_query_tasks', {'scope': SCOPE, 'sort': 'title_desc'})
        self.assertFalse(error)
        self.assertEqual(self.ids(p), ['task-0000', 'task-0004', 'task-0005', 'task-0001', 'task-0003', 'task-0002'])
        capabilities = operation_capabilities(WritePolicy(False))
        desc = capabilities['operations']['query.sort']
        self.assertEqual(desc['constraints']['modes'], list(SORT_MODES))
        self.assertEqual(desc['authorization'], 'read_only')
        self.assertEqual(len(capabilities['tools']), 24)

    def test_project_and_area_sorting_preserve_direct_membership(self):
        for row in self.adapter.rows[:2]:
            row[5] = 'project-a'
        project = self.reads.tasks({'kind': 'project', 'id': 'project-a'}, sort='title_desc')
        area = self.reads.tasks({'kind': 'area', 'id': 'area-a'}, sort='title_asc')
        self.assertEqual(project['matched_count'], 2)
        self.assertEqual(area['matched_count'], 4)
        self.assertTrue(set(self.ids(project)).isdisjoint(self.ids(area)))

    def test_retrieval_failures_are_sanitized_without_partial_results(self):
        self.adapter.workspace_scan = Mock(side_effect=BridgeError('PROPERTY_UNAVAILABLE', 'Safe failure.'))
        body, error = dispatch(ThingsService(self.adapter), 'things_query_tasks', {'scope': SCOPE, 'sort': 'title_asc'})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'PROPERTY_UNAVAILABLE')
        self.assertNotIn('tasks', body)

    def test_sorted_walk_capacity_and_page_size_limits_unchanged(self):
        for _ in range(8):
            self.query(sort='title_asc', page_size=1)
        self.code('CURSOR_LIMIT', lambda: self.query(sort='deadline_asc', page_size=1))
        for size in (0, 101, True):
            self.code('INVALID_INPUT', lambda: self.query(sort='title_asc', page_size=size))


class LifecycleSortingTests(unittest.TestCase):
    def setUp(self):
        self.transport = LifecycleTransport(5)
        for row, date in zip(self.transport.rows, (None, '2032-03-15T12:00:00+08:00',
                '2032-03-14T23:00:00+08:00', '2032-03-14T00:00:00+08:00', None)):
            self.transport.dates[row[0]]['completion_date'] = date
            self.transport.dates[row[0]]['cancellation_date'] = date
        self.reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=self.transport))

    code = SortingTests.code
    ids = SortingTests.ids

    def query(self, status='completed', **kwargs):
        return self.reads.tasks(LOGBOOK, {'status': status}, **kwargs)

    def test_completed_ascending_uses_local_date_then_id_not_time(self):
        p = self.query(sort='completed_asc')
        self.assertEqual(self.ids(p), ['history-0002', 'history-0003', 'history-0001', 'history-0000', 'history-0004'])
        self.assertEqual(p['history']['date_precision'], 'local_calendar_date')

    def test_completed_descending_keeps_missing_last_and_same_day_ids_ascending(self):
        p = self.query(sort='completed_desc')
        self.assertEqual(self.ids(p), ['history-0001', 'history-0002', 'history-0003', 'history-0000', 'history-0004'])

    def test_canceled_both_directions_use_only_cancellation_property(self):
        for row in self.transport.rows:
            row[2] = 'canceled'
            self.transport.dates[row[0]]['completion_date'] = '2099-01-01T00:00:00+08:00'
        for sort, expected in (('canceled_asc', [2, 3, 1, 0, 4]), ('canceled_desc', [1, 2, 3, 0, 4])):
            p = self.query('canceled', sort=sort)
            self.assertEqual(self.ids(p), [f'history-{i:04}' for i in expected])
        self.assertTrue(all(payload['history'] == {'fields': ['cancellation_date'], 'window': None}
                            for _, payload in self.transport.calls))

    def test_sort_only_projection_hidden_but_minimal_field_read_and_digested(self):
        p = self.query(sort='completed_asc', page_size=1)
        self.assertEqual(self.transport.calls, [('workspace_tasks', {
            'scope': LOGBOOK, 'history': {'fields': ['completion_date'], 'window': None}})])
        for key in ('completion_date', 'cancellation_date', 'field_availability', '_lifecycle_observation', 'modification_stamp', 'notes'):
            self.assertNotIn(key, p['tasks'][0])
        state = self.reads._cursors[p['next_cursor']]
        self.assertEqual(set(state), {'request', 'digest', 'offset', 'expires'})
        self.assertNotIn('T23:', json.dumps(state))
        self.assertNotIn('Synthetic work', json.dumps(state))

    def test_requested_projection_and_window_keep_established_date_output(self):
        p = self.query(sort='completed_desc', include_lifecycle_dates=True)
        self.assertEqual(p['tasks'][0]['completion_date'], '2032-03-15')
        self.assertEqual(p['tasks'][-1]['field_availability']['completion_date'], 'missing')
        self.assertNotIn('cancellation_date', p['tasks'][0])
        p = self.reads.tasks(LOGBOOK, WINDOW, sort='completed_desc')
        self.assertEqual(self.ids(p), ['history-0002', 'history-0003'])
        self.assertEqual(p['tasks'][0]['completion_date'], '2032-03-14')
        self.assertEqual(p['tasks'][0]['field_availability']['cancellation_date'], 'not_requested')

    def test_lifecycle_sort_requires_explicit_logbook_and_matching_status_before_io(self):
        for sort in SORT_MODES[5:]:
            for scope in (SCOPE, {'kind': 'project', 'id': 'project-a'}, {'kind': 'area', 'id': 'area-a'}):
                self.code('INVALID_INPUT', lambda: self.reads.tasks(scope, {'status': sort.split('_')[0]}, sort=sort))
            for filters in ({}, {'status': 'open'}, {'status': 'canceled' if sort.startswith('completed') else 'completed'}):
                self.code('INVALID_INPUT', lambda: self.reads.tasks(LOGBOOK, filters, sort=sort))
        self.assertEqual(self.transport.calls, [])

    def test_internal_single_field_projection_validated_at_transport_boundary(self):
        for field in ('completion_date', 'cancellation_date'):
            value = {'fields': [field], 'window': None}
            self.assertEqual(native_history_value(LOGBOOK, value), value)
            self.code('INVALID_INPUT', lambda: native_history_value(SCOPE, value))
        for value in ({'fields': [], 'window': None}, {'fields': ['creation_date'], 'window': None},
                {'fields': ['completion_date', 'completion_date'], 'window': None},
                {'fields': ['completion_date'], 'window': {'status': 'canceled', 'field': 'cancellation_date', 'from': '2032-01-01', 'before': '2032-01-02'}}):
            self.code('INVALID_INPUT', lambda: native_history_value(LOGBOOK, value))

    def test_failed_missing_and_malformed_lifecycle_properties_are_distinct(self):
        for payload, expected in (({'ok': False, 'error_number': -1728}, 'PROPERTY_UNAVAILABLE'),
                                  ({'ok': True, 'rows': [self.transport.rows[0]]}, 'INVALID_RESPONSE')):
            run = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps(payload).encode(), b''))
            transport = AppleScriptTransport(run=run, preflight=lambda: {'lifecycle_dates_present': True})
            reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=transport))
            self.code(expected, lambda: reads.tasks(LOGBOOK, {'status': 'completed'}, sort='completed_asc'))
        self.transport.dates['history-0000']['completion_date'] = 'bad-date'
        self.code('INVALID_RESPONSE', lambda: self.query(sort='completed_asc'))

    def test_lifecycle_sort_requires_dictionary_support(self):
        run = Mock()
        transport = AppleScriptTransport(run=run, preflight=lambda: {'lifecycle_dates_present': False})
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=transport))
        self.code('UNSUPPORTED_INTERFACE', lambda: reads.tasks(LOGBOOK, {'status': 'completed'}, sort='completed_desc'))
        run.assert_not_called()

    def test_completion_and_cancellation_changes_invalidate_even_same_day(self):
        for status, field in (('completed', 'completion_date'), ('canceled', 'cancellation_date')):
            for value in ('2032-03-15T13:00:00+08:00', '2032-03-16T00:00:00+08:00', None):
                self.setUp()
                for row in self.transport.rows:
                    row[2] = status
                args = dict(sort=status + '_asc', page_size=1)
                p = self.query(status, **args)
                self.transport.dates['history-0001'][field] = value
                self.code('COLLECTION_CHANGED', lambda: self.query(status, **args, cursor=p['next_cursor']))

    def test_all_lifecycle_modes_multiple_pages_have_no_duplicates_or_skips(self):
        for status in ('completed', 'canceled'):
            for row in self.transport.rows:
                row[2] = status
            for direction in ('asc', 'desc'):
                args = dict(sort=status + '_' + direction)
                expected = self.ids(self.query(status, **args))
                actual, cursor = [], None
                while True:
                    p = self.query(status, **args, page_size=2, cursor=cursor)
                    actual.extend(self.ids(p))
                    cursor = p['next_cursor']
                    if cursor is None:
                        break
                self.assertEqual(actual, expected)
                self.assertEqual(len(actual), len(set(actual)))

    def test_native_window_candidate_cap_preserved_with_sorting_and_notes(self):
        t = LifecycleTransport(600)
        for row in t.rows[:599]:
            t.dates[row[0]]['completion_date'] = '2031-01-01T00:00:00+08:00'
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=t))
        p = reads.tasks(LOGBOOK, {**WINDOW, 'notes_contains': 'needle'}, sort='completed_desc')
        self.assertEqual((p['scanned_count'], p['matched_count']), (1, 1))
        self.assertEqual(t.materialized, [1, 1])
        self.code('SNAPSHOT_LIMIT', lambda: reads.tasks(LOGBOOK, {'status': 'completed', 'title_contains': 'absent'}, sort='completed_asc'))

    def test_lifecycle_sort_excludes_unlogged_and_wrapped_projects(self):
        self.transport.unlogged.add('history-0001')
        self.transport.projects.add('history-0002')
        self.transport.classes['history-0002'] = 'tslt'
        self.transport.classes['history-0003'] = 'tslt'
        p = self.query(sort='completed_asc')
        self.assertEqual(self.ids(p), ['history-0003', 'history-0000', 'history-0004'])
        self.assertFalse(p['history']['unlogged_completed_included'])
        self.assertTrue(all(op == 'workspace_tasks' and payload['scope'] == LOGBOOK for op, payload in self.transport.calls))

    def test_synthetic_sorting_sdk_checker_is_counts_only(self):
        result = subprocess.run([sys.executable, 'scripts/check_sorting.py', '--fake'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['schema_version'], 'tranche37d.0')
        self.assertEqual(report['tools'], 24)
        for private in ('history-0000', 'task-0000', 'PRIVATE', 'needle', 'Synthetic work', 'p1.'):
            self.assertNotIn(private, result.stdout + result.stderr)
