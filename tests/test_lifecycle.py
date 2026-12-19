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
from things3_everywhere.tools import dispatch, TOOL_DEFINITIONS
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.workspace import WorkspaceReads, checked_rows, history_value
from lifecycle_fixture import LifecycleTransport, LOGBOOK, WINDOW


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.transport = LifecycleTransport()
        self.adapter = ThingsAppleScriptAdapter(transport=self.transport)
        self.reads = WorkspaceReads(self.adapter)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def query(self, filters=None, **kwargs):
        return self.reads.tasks(LOGBOOK, WINDOW if filters is None else filters, **kwargs)

    def test_completed_date_uses_neither_creation_nor_deadline(self):
        # no creation property is requested; the unrelated deadline is in 1999.
        p = self.query()
        self.assertEqual(p['matched_count'], 3)
        self.assertTrue(all(d.startswith('2001-') for d in self.transport.creation_dates.values()))
        self.assertEqual(p['tasks'][0]['completion_date'], '2032-03-14')
        self.assertNotIn('creation_date', json.dumps(self.transport.calls))
        self.assertNotIn('cancellation_date', p['tasks'][0])
        self.assertEqual(p['tasks'][0]['field_availability'],
                         {'completion_date': 'available', 'cancellation_date': 'not_requested'})

    def test_cancellation_requires_canceled_status_even_when_properties_equal(self):
        self.transport.rows[1][2] = 'canceled'
        self.transport.rows[2][2] = 'open'
        self.assertEqual(self.query()['matched_count'], 1)
        filters = {'status': 'canceled', 'canceled_from': '2032-03-14', 'canceled_before': '2032-03-15'}
        p = self.query(filters)
        self.assertEqual([r['id'] for r in p['tasks']], ['history-0001'])
        self.assertEqual(p['tasks'][0]['cancellation_date'], '2032-03-14')
        self.assertNotIn('completion_date', p['tasks'][0])

    def test_missing_dates_never_become_matches(self):
        for status, field in (('completed', 'completion_date'), ('canceled', 'cancellation_date')):
            for r in self.transport.rows:
                r[2] = status
                self.transport.dates[r[0]][field] = None
            filters = {'status': status, status + '_from': '2032-03-14', status + '_before': '2032-03-15'}
            self.assertEqual(self.query(filters)['matched_count'], 0)
            p = self.query({'status': status}, include_lifecycle_dates=True)
            self.assertIsNone(p['tasks'][0][field])
            self.assertEqual(p['tasks'][0]['field_availability'][field], 'missing')

    def test_reopened_and_unlogged_completed_items_are_excluded(self):
        self.transport.rows[0][2] = 'open'
        self.transport.unlogged.add('history-0001')
        p = self.query()
        self.assertEqual([r['id'] for r in p['tasks']], ['history-0002'])
        self.assertEqual(p['history']['coverage'], 'logbook_only')
        self.assertFalse(p['history']['unlogged_completed_included'])

    def test_projection_distinguishes_missing_not_applicable_and_not_requested(self):
        self.transport.rows[1][2] = 'canceled'
        self.transport.rows[2][2] = 'open'
        p = self.query({}, include_lifecycle_dates=True)
        self.assertEqual(p['tasks'][0]['field_availability']['cancellation_date'], 'not_applicable')
        self.assertNotIn('completion_date', p['tasks'][1])
        self.assertEqual(set(p['tasks'][2]['field_availability'].values()), {'not_applicable'})
        self.assertNotIn('_lifecycle_observation', json.dumps(p))
        self.assertNotIn('T12:34', json.dumps(p))

    def test_legacy_queries_do_not_request_or_project_lifecycle_or_notes(self):
        p = self.query({})
        self.assertNotIn('history', p)
        self.assertNotIn('history', self.transport.calls[0][1])
        for r in p['tasks']:
            self.assertNotIn('field_availability', r)
            self.assertNotIn('completion_date', r)
            self.assertNotIn('notes', r)
        self.assertEqual([op for op, _ in self.transport.calls], ['workspace_tasks'])

    def test_half_open_one_day_window(self):
        for id, date in zip(self.transport.dates, ('2032-03-14T00:00:00+08:00',
                                                  '2032-03-14T23:59:59+08:00', '2032-03-15T00:00:00+08:00')):
            self.transport.dates[id]['completion_date'] = date
        p = self.query()
        self.assertEqual([r['id'] for r in p['tasks']], ['history-0000', 'history-0001'])

    def test_month_year_and_leap_day_windows(self):
        for start, end in (('2031-12-31', '2032-01-01'), ('2032-02-29', '2032-03-01'),
                           ('2032-01-31', '2032-02-01')):
            self.transport.dates['history-0000']['completion_date'] = start + 'T00:00:00-05:00'
            p = self.query({'status': 'completed', 'completed_from': start, 'completed_before': end})
            self.assertEqual(p['matched_count'], 1)

    def test_local_dates_are_not_utc_dates(self):
        self.transport.dates['history-0000']['completion_date'] = '2032-03-14T00:00:00+14:00'
        self.transport.dates['history-0001']['completion_date'] = '2032-03-14T23:59:59-12:00'
        self.assertEqual(self.query()['matched_count'], 3)

    def test_invalid_missing_reversed_and_mixed_dates_fail_before_reads(self):
        bad = ({'completed_from': '2032-03-14'}, {'completed_before': '2032-03-15'},
               {**WINDOW, 'status': 'canceled'}, {**WINDOW, 'status': 'open'},
               {k: v for k, v in WINDOW.items() if k != 'status'},
               {**WINDOW, 'completed_before': '2032-03-14'}, {**WINDOW, 'completed_before': '2032-03-13'},
               {**WINDOW, 'canceled_from': '2032-03-14', 'canceled_before': '2032-03-15'})
        for filters in bad:
            self.code('INVALID_INPUT', lambda: self.query(filters))
        for value in ('2031-02-29', '2032-02-30', '2032-13-01', '2032-01-00', '0000-01-01',
                      '2032-3-14', '2032-03-14T00:00:00Z', '', None, True, [], '２０３２-03-14'):
            self.code('INVALID_INPUT', lambda: self.query({**WINDOW, 'completed_from': value}))
        self.assertEqual(self.transport.calls, [])

    def test_history_requires_logbook_and_never_accesses_trash(self):
        for scope in ({'kind': 'builtin', 'id': 'Today'}, {'kind': 'project', 'id': 'project-a'},
                      {'kind': 'area', 'id': 'area-a'}, {'kind': 'builtin', 'id': 'Trash'}):
            self.code('INVALID_INPUT', lambda: self.reads.tasks(scope, WINDOW))
            self.code('INVALID_INPUT', lambda: self.reads.tasks(scope, include_lifecycle_dates=True))
            self.code('INVALID_INPUT', lambda: self.reads.tasks(scope, {'project_id': 'project-a'}))
        self.transport.trashed.add('history-0000')
        self.assertEqual(self.query()['matched_count'], 2)

    def test_exact_project_and_direct_area_distinguish_inherited_membership(self):
        self.transport.rows[0][5:7] = ['project-a', 'area-a']
        self.transport.rows[1][6] = 'area-a'
        self.assertEqual([r['id'] for r in self.query({**WINDOW, 'project_id': 'project-a'})['tasks']], ['history-0000'])
        self.assertEqual([r['id'] for r in self.query({**WINDOW, 'direct_area_id': 'area-a'})['tasks']], ['history-0001'])
        self.assertEqual(self.query({**WINDOW, 'project_id': 'PROJECT-a'})['matched_count'], 0)
        for filters in ({**WINDOW, 'project_id': 'bad id'}, {**WINDOW, 'direct_area_id': None},
                        {**WINDOW, 'project_id': 'p', 'direct_area_id': 'a'}):
            self.code('INVALID_INPUT', lambda: self.query(filters))

    def test_missing_historical_parent_does_not_invent_assignment(self):
        p = self.query({**WINDOW, 'project_id': 'absent'})
        self.assertEqual(p['matched_count'], 0)
        self.assertEqual(p['history']['parent_semantics'], 'observed_current_relationships_not_original_assignment')
        self.assertIn('Missing parents', p['limitations'][-1])

    def test_project_wrappers_selected_to_dos_and_unsupported_classes(self):
        self.transport.projects.add('history-0000')
        self.transport.classes['history-0000'] = 'tslt'
        self.transport.classes['history-0001'] = 'tslt'
        self.assertEqual(self.query()['matched_count'], 2)
        self.transport.classes['history-0002'] = 'tsaa'
        self.code('ITEM_KIND_UNSUPPORTED', self.query)

    def test_duplicate_membership_fails_and_notes_mismatched_id_fails(self):
        self.transport.rows.append(deepcopy(self.transport.rows[0]))
        self.code('IDENTITY_CONFLICT', self.query)
        self.transport.rows.pop()
        original = self.transport.call
        def call(operation, payload):
            return {'rows': [['wrong-id', 'PRIVATE']]} if operation == 'workspace_notes' else original(operation, payload)
        self.transport.call = call
        self.code('INVALID_RESPONSE', lambda: self.query(include_notes=True))

    def test_limits_499_500_501_and_no_incorrect_empty_success(self):
        for count in (499, 500, 501):
            t = LifecycleTransport(count)
            reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=t))
            if count > 500:
                self.code('SNAPSHOT_LIMIT', lambda: reads.tasks(LOGBOOK, {**WINDOW, 'title_contains': 'absent'}))
                self.assertEqual(t.materialized, [])
            else:
                p = reads.tasks(LOGBOOK, WINDOW)
                self.assertEqual(p['scanned_count'], count)
                self.assertEqual(p['matched_count'], count)

    def test_selective_native_filter_precedes_cap_and_other_filters(self):
        t = LifecycleTransport(600)
        for r in t.rows[:599]:
            t.dates[r[0]]['completion_date'] = '2031-01-01T00:00:00+08:00'
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=t))
        p = reads.tasks(LOGBOOK, WINDOW)
        self.assertEqual((p['scanned_count'], p['matched_count']), (1, 1))
        self.assertEqual(t.materialized, [1])
        self.code('SNAPSHOT_LIMIT', lambda: reads.tasks(LOGBOOK, {'status': 'completed'}))
        # notes lookup uses exact requested IDs, without materializing the full history.
        p = reads.tasks(LOGBOOK, {**WINDOW, 'notes_contains': 'needle'}, include_notes=True)
        self.assertEqual(p['notes_search']['searched_count'], 1)
        self.assertIn('notes', p['tasks'][0])

    def test_exact_logbook_project_is_forwarded_and_narrows_before_the_cap(self):
        t = LifecycleTransport(600)
        t.rows[-1][5] = 'project-only'
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=t))
        for filters in ({'project_id': 'project-only'}, {**WINDOW, 'project_id': 'project-only'}):
            page = reads.tasks(LOGBOOK, filters)
            self.assertEqual([task['id'] for task in page['tasks']], ['history-0599'])
            self.assertEqual(page['scanned_count'], 1)
            self.assertEqual(t.calls[-1][1]['logbook_project_id'], 'project-only')
        self.code('SNAPSHOT_LIMIT', lambda: reads.tasks(LOGBOOK, WINDOW))

    def test_logbook_project_conflict_in_native_read_fails_closed(self):
        def conflicted(operation, payload):
            return {'rows': [self.transport.rows[0]]}
        self.transport.call = conflicted
        self.code('IDENTITY_CONFLICT', lambda: self.query({'project_id': 'different'}))

    def test_filter_before_pagination_stable_ids_no_duplicate_or_skipped_matches(self):
        self.transport.rows.reverse()
        self.transport.rows[1][1] = 'other'
        args = {**WINDOW, 'title_contains': 'Synthetic'}
        first = self.query(args, page_size=1)
        second = self.query(args, page_size=1, cursor=first['next_cursor'])
        self.assertEqual([r['id'] for r in first['tasks'] + second['tasks']], ['history-0000', 'history-0002'])
        self.assertFalse(second['has_more'])
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(args, page_size=1, cursor=first['next_cursor']))

    def test_lifecycle_same_day_time_or_offset_change_invalidates_cursor(self):
        for value in ('2032-03-14T12:34:57+08:00', '2032-03-14T12:34:56+07:00', '2032-03-15T00:00:00+08:00', None):
            self.transport.dates['history-0000']['completion_date'] = '2032-03-14T12:34:56+08:00'
            token = self.query(page_size=1)['next_cursor']
            self.transport.dates['history-0000']['completion_date'] = value
            self.code('COLLECTION_CHANGED', lambda: self.query(page_size=1, cursor=token))
            self.assertEqual(self.reads._cursors, {})

    def test_reopen_cancel_insert_or_parent_change_invalidates_cursor(self):
        for change in ('open', 'canceled', 'parent', 'delete'):
            self.setUp()
            token = self.query(page_size=1)['next_cursor']
            if change == 'parent':
                self.transport.rows[0][5] = 'project-a'
            elif change == 'delete':
                self.transport.rows.pop()
            else:
                self.transport.rows[0][2] = change
            self.code('COLLECTION_CHANGED', lambda: self.query(page_size=1, cursor=token))

    def test_invalid_expired_reused_and_incompatible_history_cursors(self):
        now = 0
        self.reads.clock = lambda: now
        token = self.query(page_size=1)['next_cursor']
        self.code('CURSOR_INVALID', lambda: self.query(page_size=1, cursor='bad'))
        self.code('CURSOR_INCOMPATIBLE', lambda: self.query(page_size=1, include_lifecycle_dates=True, cursor=token))
        self.code('CURSOR_INCOMPATIBLE', lambda: self.query({**WINDOW, 'completed_before': '2032-03-16'}, page_size=1, cursor=token))
        self.code('CURSOR_INSTANCE_MISMATCH', lambda: WorkspaceReads(self.adapter).tasks(LOGBOOK, WINDOW, page_size=1, cursor=token))
        now = 300
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(page_size=1, cursor=token))

    def test_notes_search_and_date_limits_apply_together(self):
        t = LifecycleTransport(101)
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=t))
        self.code('NOTES_SEARCH_LIMIT', lambda: reads.tasks(LOGBOOK, {**WINDOW, 'notes_contains': 'needle'}))
        self.assertFalse(any(op == 'workspace_notes' for op, _ in t.calls))
        t.rows.pop()
        for id in t.notes:
            t.notes[id] = '雪' * 2000
        self.code('NOTES_SEARCH_LIMIT', lambda: reads.tasks(LOGBOOK, {**WINDOW, 'notes_contains': '雪'}))

    def test_note_only_change_and_lifecycle_change_during_notes_invalidate(self):
        filters = {**WINDOW, 'notes_contains': 'needle'}
        token = self.query(filters, page_size=1)['next_cursor']
        self.transport.notes['history-0002'] += ' changed'
        self.code('COLLECTION_CHANGED', lambda: self.query(filters, page_size=1, cursor=token))
        original = self.transport.call
        def call(operation, payload):
            result = original(operation, payload)
            if operation == 'workspace_notes':
                self.transport.dates['history-0000']['completion_date'] = '2032-03-15T12:00:00+08:00'
            return result
        self.transport.call = call
        self.code('COLLECTION_CHANGED', lambda: self.query(filters))

    def test_no_notes_retrieval_default_and_matched_page_only_when_requested(self):
        self.query()
        self.assertFalse(any(op == 'workspace_notes' for op, _ in self.transport.calls))
        self.transport.calls.clear()
        p = self.query(page_size=1, include_notes=True)
        notes_calls = [payload for op, payload in self.transport.calls if op == 'workspace_notes']
        self.assertEqual(notes_calls[0]['ids'], [p['tasks'][0]['id']])
        self.assertEqual(len(notes_calls), 1)

    def test_malformed_lifecycle_responses_fail_without_partial_records(self):
        row = self.transport.rows[0]
        for value in ({}, {'completion_date': 'bad'}, {'completion_date': '2032-02-30T00:00:00+08:00'},
                      {'completion_date': '2032-03-14T00:00:00'}, {'completion_date': True},
                      {'completion_date': '2032-03-14T00:00:00+08:00', 'private': 'PRIVATE'}):
            self.code('INVALID_RESPONSE', lambda: checked_rows({'rows': [row + [value]]}, 'task', ['completion_date']))
        self.code('INVALID_RESPONSE', lambda: checked_rows({'rows': [row]}, 'task', ['completion_date']))

    def test_schema_and_dispatch_keep_seventeen_tools_and_no_mutation_arguments(self):
        service = ThingsService(self.adapter)
        body, failed = dispatch(service, 'things_query_tasks', {'scope': LOGBOOK, 'filters': WINDOW})
        self.assertFalse(failed)
        self.assertEqual(body['tasks'][0]['completion_date'], '2032-03-14')
        for extra in ({'execute': True}, {'include_lifecycle_dates': 'true'}, {'filters': {**WINDOW, 'creation_from': '1999-01-01'}}):
            _, failed = dispatch(service, 'things_query_tasks', {'scope': LOGBOOK, 'filters': WINDOW, **extra})
            self.assertTrue(failed)
        self.assertEqual(len(TOOL_DEFINITIONS), 26)
        self.assertTrue(all(op.startswith('workspace_') for op, _ in self.transport.calls))

    def test_transport_validates_history_and_retains_sanitized_property_errors(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"ok":true,"rows":[]}', b''))
        t = AppleScriptTransport(run=run, preflight=lambda: None)
        history = history_value(LOGBOOK, WINDOW)
        t.call('workspace_tasks', {'scope': LOGBOOK, 'history': history})
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['history'], history)
        run.reset_mock()
        for value in ({}, {**history, 'fields': ['private']}, {**history, 'window': {'status': 'open'}},
                      {**history, 'window': {**history['window'], 'field': 'cancellation_date'}},
                      {**history, 'window': {**history['window'], 'before': '2031-01-01'}}):
            self.code('INVALID_INPUT', lambda: t.call('workspace_tasks', {'scope': LOGBOOK, 'history': value}))
        run.assert_not_called()
        for number, code in ((-1728, 'PROPERTY_UNAVAILABLE'), (-1708, 'UNSUPPORTED_INTERFACE'),
                             (-1712, 'TIMEOUT'), (-1743, 'PERMISSION_DENIED'), (7111, 'SNAPSHOT_LIMIT')):
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps({'ok': False, 'error_number': number}).encode(), b'PRIVATE')
            self.code(code, lambda: t.call('workspace_tasks', {'scope': LOGBOOK, 'history': history}))


@unittest.skipUnless(sys.platform == 'darwin', 'Foundation calendar tests require macOS')
class NativeLifecycleDates(unittest.TestCase):
    def test_local_midnights_span_dst_and_calendar_transitions(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        helpers = app_free_handlers(source, 'jsonText', 'localBoundary', 'dateTimeText')
        script = helpers + '''
on run
    set cal to current application's NSCalendar's calendarWithIdentifier:(current application's NSCalendarIdentifierGregorian)
    cal's setTimeZone:(current application's NSTimeZone's timeZoneWithName:"America/New_York")
    set springSeconds to (my localBoundary("2024-03-11", cal)) - (my localBoundary("2024-03-10", cal))
    set fallSeconds to (my localBoundary("2024-11-04", cal)) - (my localBoundary("2024-11-03", cal))
    set leapSeconds to (my localBoundary("2032-03-01", cal)) - (my localBoundary("2032-02-29", cal))
    set yearSeconds to (my localBoundary("2032-01-01", cal)) - (my localBoundary("2031-12-31", cal))
    set textDate to my dateTimeText(current date)
    return my jsonText({springSeconds, fallSeconds, leapSeconds, yearSeconds, textDate})
end run
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout)
        self.assertEqual(values[:4], [23 * 3600, 25 * 3600, 24 * 3600, 24 * 3600])
        self.assertRegex(values[4], r'T\d\d:\d\d:\d\d[+-]\d\d:\d\d$')


class LifecycleProtocolChecks(unittest.TestCase):
    def test_counts_only_synthetic_mcp_lifecycle_acceptance(self):
        result = subprocess.run([sys.executable, 'scripts/check_lifecycle.py', '--fake'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['schema_version'], 'tranche37d.0')
        self.assertEqual(report['checks']['completion']['pages'], 2)
        self.assertEqual(report['checks']['cancellation']['status'], 'PASS')
        self.assertEqual(result.stderr, '')
        for private in ('history-0000', 'needle', 'PRIVATE', 'Synthetic work', 'p1.'):
            self.assertNotIn(private, result.stdout)

    def test_unsupported_dictionary_is_distinct_from_a_missing_observed_date(self):
        t = AppleScriptTransport(run=Mock(), preflight=lambda: {'lifecycle_dates_present': False})
        with self.assertRaises(BridgeError) as error:
            t.call('workspace_tasks', {'scope': LOGBOOK, 'history': history_value(LOGBOOK, WINDOW)})
        self.assertEqual(error.exception.code, 'UNSUPPORTED_INTERFACE')
        t.run.assert_not_called()

    def test_mocked_oversized_response_is_a_limit_error_not_zero_matches(self):
        row = LifecycleTransport(1).rows[0]
        with self.assertRaises(BridgeError) as error:
            checked_rows({'rows': [row] * 501}, 'task')
        self.assertEqual(error.exception.code, 'SNAPSHOT_LIMIT')

    def test_lifecycle_cursor_contains_only_request_and_digests(self):
        reads = WorkspaceReads(ThingsAppleScriptAdapter(transport=LifecycleTransport()))
        p = reads.tasks(LOGBOOK, WINDOW, page_size=1)
        state = reads._cursors[p['next_cursor']]
        self.assertEqual(set(state), {'request', 'digest', 'offset', 'expires'})
        self.assertNotIn('12:34:56', json.dumps(state))
        self.assertNotIn('PRIVATE', json.dumps(state))
