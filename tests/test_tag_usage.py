from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
import sys
from unittest.mock import Mock, patch

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.workspace import WorkspaceReads, checked_rows
from tag_usage_fixture import TagUsageFixture
from tag_native_fixture import native_tag
from lifecycle_fixture import LifecycleTransport

SCOPE = {'kind': 'builtin', 'id': 'Inbox'}
AREA = {'kind': 'area', 'id': 'area-a'}
PROJECT = {'kind': 'project', 'id': 'project-a'}
LOGBOOK = {'kind': 'builtin', 'id': 'Logbook'}


class TagUsageTests(unittest.TestCase):
    def setUp(self):
        self.adapter = TagUsageFixture()
        self.reads = WorkspaceReads(self.adapter)

    def use(self, **kwargs):
        return self.reads.tag_usage('tag-a', SCOPE, **kwargs)

    def code(self, expected, call):
        with self.assertRaises(BridgeError) as caught:
            call()
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_summary_exact_identity_and_complete_counts_without_contents(self):
        result = self.use()
        self.assertEqual(result['tag'], {**self.adapter.native.tags['tag-a'], 'class_code': 'tstg',
                                        'typed_matches': 1, 'membership': 'application_tags'})
        self.assertEqual(result['observations'], {'candidate_tasks': 5, 'observed_tag_matches': 5,
            'matching_tasks': 5, 'returned_items': 0, 'matching_by_status': {'open': 5, 'completed': 0, 'canceled': 0}})
        self.assertTrue(result['coverage']['scope_complete'])
        self.assertFalse(result['coverage']['global_complete'])
        self.assertFalse(result['has_more'])
        for key in ('items', 'tasks', 'collections', 'title', 'notes'):
            self.assertNotIn(key, result)
        self.assertNotIn('task-0000', json.dumps(result))
        self.assertNotIn('Duplicate', json.dumps(result))
        self.assertEqual(self.adapter.tag_calls, ['tag-a', 'tag-a'])
        self.assertEqual(len(self.adapter.scan_calls), 2)
        self.assertEqual(self.adapter.notes_calls, [])
        self.assertEqual(self.adapter.native.dispatches, 0)
        self.assertEqual(self.reads._cursors, {})

    def test_item_projection_minimal_explicit_and_bounded(self):
        p = self.use(include_items=True, page_size=2)
        self.assertEqual(p['items'], [{'id': 'task-0000', 'status': 'open'}, {'id': 'task-0001', 'status': 'open'}])
        self.assertEqual((p['count'], p['matched_count'], p['scanned_count']), (2, 5, 5))
        self.assertEqual(p['observations']['returned_items'], 2)
        self.assertTrue(p['has_more'])
        self.assertEqual(self.adapter.notes_calls, [])

    def test_no_match_is_complete_and_not_a_fictional_empty_scan(self):
        for row in self.adapter.rows:
            row[3] = []
        p = self.use()
        self.assertEqual((p['scanned_count'], p['matched_count']), (5, 0))
        self.assertTrue(p['coverage']['candidate_scan_complete'])
        self.assertEqual(p['observations']['observed_tag_matches'], 0)

    def test_one_and_multiple_tag_combinations_use_exact_observed_names(self):
        self.adapter.rows[0][3] = ['Direct', 'Other', 'Direct']
        for row in self.adapter.rows[1:]:
            row[3] = ['direct', 'Parent']
        p = self.use()
        self.assertEqual(p['matched_count'], 1)
        self.adapter.rows[1][3] = ['Direct', 'Parent']
        self.assertEqual(self.use()['matched_count'], 2)

    def test_empty_scopes_success(self):
        self.adapter.rows = []
        for scope in (SCOPE, AREA, PROJECT, LOGBOOK):
            p = self.reads.tag_usage('tag-a', scope)
            self.assertEqual(p['observations']['candidate_tasks'], 0)
            self.assertEqual(p['matched_count'], 0)
            self.assertTrue(p['coverage']['scope_complete'])

    def test_area_excludes_project_children_even_in_same_area(self):
        self.adapter.rows[0][5] = 'project-a'
        p = self.reads.tag_usage('tag-a', AREA)
        q = self.reads.tag_usage('tag-a', PROJECT)
        self.assertEqual((p['matched_count'], q['matched_count']), (4, 1))
        self.assertEqual(p['coverage']['area_tasks'], 'direct_only')

    def test_overlapping_builtins_are_separate_observations(self):
        inbox = self.use()
        today = self.reads.tag_usage('tag-a', {'kind': 'builtin', 'id': 'Today'})
        self.assertEqual(inbox['matched_count'], today['matched_count'])
        self.assertFalse(today['coverage']['global_complete'])
        self.assertEqual(today['coverage']['builtin_views'], 'may_overlap')

    def test_explicit_logbook_excludes_unlogged_completed(self):
        for i, row in enumerate(self.adapter.rows):
            row[2] = 'completed' if i % 2 else 'canceled'
        self.adapter.logged_ids = {'task-0000', 'task-0001'}
        p = self.reads.tag_usage('tag-a', LOGBOOK)
        self.assertEqual(p['observations']['matching_by_status'], {'open': 0, 'completed': 1, 'canceled': 1})
        self.assertEqual(p['matched_count'], 2)
        self.assertEqual(self.use()['matched_count'], 0)

    def test_status_filters_count_candidates_and_filtered_matches_separately(self):
        self.adapter.rows[0][2] = 'completed'
        self.adapter.rows[1][2] = 'canceled'
        self.adapter.logged_ids = {'task-0000', 'task-0001'}
        p = self.reads.tag_usage('tag-a', AREA, filters={'status': 'completed'})
        self.assertEqual((p['scanned_count'], p['matched_count'], p['observations']['observed_tag_matches']), (3, 0, 3))
        # container scopes exclude logged children even when a status filter requests them.
        self.adapter.logged_ids.clear()
        p = self.reads.tag_usage('tag-a', AREA, filters={'status': 'completed'})
        self.assertEqual((p['scanned_count'], p['matched_count'], p['observations']['observed_tag_matches']), (5, 1, 5))

    def test_deadline_filters_reuse_inclusive_matching(self):
        self.adapter.rows[0][4] = None
        p = self.use(filters={'deadline_from': '2032-02-29', 'deadline_through': '2032-02-29'})
        self.assertEqual((p['scanned_count'], p['matched_count']), (5, 4))

    def test_logbook_completed_and_canceled_windows_reuse_native_selection(self):
        transport = LifecycleTransport(6)
        adapter = ThingsAppleScriptAdapter(transport=transport)
        self.adapter.workspace_scan = adapter.workspace_scan
        self.adapter.native.tags['tag-a']['name'] = 'History'
        reads = WorkspaceReads(self.adapter)
        for status in ('completed', 'canceled'):
            transport.rows[0][2] = status
            field = 'completion_date' if status == 'completed' else 'cancellation_date'
            for row in transport.rows:
                row[3] = ['History']
                transport.dates[row[0]][field] = '2032-02-29T12:00:00+08:00'
            p = reads.tag_usage('tag-a', LOGBOOK, filters={'status': status,
                status + '_from': '2032-02-29', status + '_before': '2032-03-01'})
            self.assertTrue(p['coverage']['scope_complete'])
            self.assertEqual(p['coverage']['selection'], 'native_date_window')
            self.assertTrue(p['history']['native_date_window'])
            self.assertGreater(p['matched_count'], 0)
            self.assertEqual(p['observations']['matching_by_status'][status], p['matched_count'])
        self.assertEqual(self.adapter.notes_calls, [])

    def test_unknown_tag_rejected_before_any_scope_read(self):
        self.code('NOT_FOUND', lambda: self.reads.tag_usage('unknown', SCOPE))
        self.assertEqual(self.adapter.scan_calls, [])

    def test_wrong_kind_and_duplicate_native_membership_rejected(self):
        for change in ({'class_code': 'tstk'}, {'class_code': 'tspt'}, {'class_code': 'tsaa'},
                       {'typed_matches': 2}, {'typed_matches': True}, {'membership': 'other'}):
            tag = self.adapter.native.tags['tag-a']
            self.adapter.native.override = {'ok': True, 'tag': tag, 'class_code': 'tstg',
                                           'typed_matches': 1, 'membership': 'application_tags', **change}
            self.code('INVALID_RESPONSE', self.use)
        self.assertEqual(self.adapter.scan_calls, [])

    def test_unknown_and_wrong_kind_scopes_are_not_zero_counts(self):
        self.code('NOT_FOUND', lambda: self.reads.tag_usage('tag-a', {'kind': 'area', 'id': 'missing'}))
        self.code('ITEM_KIND_UNSUPPORTED', lambda: self.reads.tag_usage('tag-a', {'kind': 'project', 'id': 'area-a'}))
        self.code('INVALID_INPUT', lambda: self.reads.tag_usage('tag-a', {'kind': 'builtin', 'id': 'all'}))

    def test_conflicting_names_rejected_before_task_scan(self):
        for name in ('Direct', 'DIRECT', 'Ｄｉｒｅｃｔ'):
            self.adapter.native.tags['other'] = {'kind': 'tag', 'id': 'other', 'name': name, 'parent_tag_id': None}
            self.code('TAG_NAME_AMBIGUOUS', self.use)
        self.assertEqual(self.adapter.scan_calls, [])

    def test_unicode_name_preserved_exactly(self):
        value = 'Cafe\u0301 雪 🐢'
        self.adapter.native.tags['tag-a']['name'] = value
        self.adapter.rows[0][3] = [value]
        p = self.use(expected_tag_name=value)
        self.assertEqual(p['tag']['name'], value)
        self.assertEqual(p['matched_count'], 1)

    def test_expected_name_detects_rename_without_a_cache(self):
        self.code('TAG_CHANGED', lambda: self.use(expected_tag_name='Before'))
        self.assertEqual(self.adapter.scan_calls, [])
        self.assertEqual(self.use(expected_tag_name='Direct')['matched_count'], 5)

    def test_tag_rename_during_read_rejects_whole_summary(self):
        def rename(adapter, number):
            if number == 2:
                adapter.native.tags['tag-a']['name'] = 'After'
        self.adapter.tag_hook = rename
        self.code('COLLECTION_CHANGED', self.use)

    def test_scope_change_during_read_rejects_whole_summary(self):
        self.adapter.scan_hook = lambda adapter, number: adapter.rows[0].__setitem__(3, [])
        self.code('COLLECTION_CHANGED', self.use)

    def test_exact_500_boundary_and_over_limit(self):
        for count in (500, 501):
            reads = WorkspaceReads(TagUsageFixture(count))
            if count == 500:
                self.assertEqual(reads.tag_usage('tag-a', SCOPE)['matched_count'], 500)
            else:
                self.code('SNAPSHOT_LIMIT', lambda: reads.tag_usage('tag-a', SCOPE))

    def test_summary_budget_and_oversized_response_fail_without_partial_counts(self):
        for row in self.adapter.rows:
            row[1] = 'x' * 20000
        with patch('things3_everywhere.workspace.MAX_BYTES', 50000):
            self.code('SNAPSHOT_LIMIT', self.use)
        self.adapter.rows = []
        with patch('things3_everywhere.workspace.MAX_BYTES', 500):
            self.code('SNAPSHOT_LIMIT', self.use)
        self.assertEqual(self.reads._cursors, {})

    def test_duplicate_candidate_ids_rejected(self):
        self.adapter.rows.append(deepcopy(self.adapter.rows[0]))
        self.code('IDENTITY_CONFLICT', self.use)

    def test_paginated_totals_are_scope_counts_not_page_counts(self):
        cursor = None
        ids = []
        while True:
            p = self.use(include_items=True, page_size=2, cursor=cursor)
            self.assertEqual(p['matched_count'], 5)
            self.assertEqual(p['observations']['matching_tasks'], 5)
            self.assertEqual(p['count'], len(p['items']))
            ids.extend(item['id'] for item in p['items'])
            cursor = p['next_cursor']
            if cursor is None:
                break
        self.assertEqual(ids, sorted({row[0] for row in self.adapter.rows}))
        self.assertEqual(len(ids), 5)
        self.assertEqual(self.reads._cursors, {})

    def test_cursor_request_binding_and_cross_tool_rejection(self):
        token = self.use(include_items=True, page_size=1)['next_cursor']
        for change in ({'page_size': 2}, {'filters': {'status': 'open'}}, {'expected_tag_name': 'Direct'}):
            self.code('CURSOR_INCOMPATIBLE', lambda: self.use(include_items=True, page_size=change.get('page_size', 1),
                cursor=token, **{k: v for k, v in change.items() if k != 'page_size'}))
        self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.tasks(SCOPE, page_size=1, cursor=token))
        self.code('INVALID_INPUT', lambda: self.use(cursor=token))

    def test_cursor_expiry_instance_and_replay(self):
        now = 0
        self.reads.clock = lambda: now
        token = self.use(include_items=True, page_size=1)['next_cursor']
        self.code('CURSOR_INSTANCE_MISMATCH', lambda: WorkspaceReads(self.adapter).tag_usage('tag-a', SCOPE,
            include_items=True, page_size=1, cursor=token))
        self.use(include_items=True, page_size=1, cursor=token)
        self.code('CURSOR_UNAVAILABLE', lambda: self.use(include_items=True, page_size=1, cursor=token))
        token = self.use(include_items=True, page_size=1)['next_cursor']
        now = 300
        self.code('CURSOR_UNAVAILABLE', lambda: self.use(include_items=True, page_size=1, cursor=token))

    def test_cursor_rename_parent_and_scope_changes_invalidate(self):
        for change in ('name', 'parent', 'ancestor', 'task', 'membership'):
            adapter = TagUsageFixture()
            reads = WorkspaceReads(adapter)
            token = reads.tag_usage('tag-a', SCOPE, include_items=True, page_size=1)['next_cursor']
            if change == 'name': adapter.native.tags['tag-a']['name'] = 'Renamed'
            elif change == 'parent': adapter.native.tags['tag-a']['parent_tag_id'] = None
            elif change == 'ancestor': adapter.native.tags['tag-parent']['name'] = 'Ancestor'
            elif change == 'task': adapter.rows[0][3] = []
            else: adapter.rows.pop()
            self.code('COLLECTION_CHANGED', lambda: reads.tag_usage('tag-a', SCOPE, include_items=True, page_size=1, cursor=token))
            self.assertEqual(reads._cursors, {})

    def test_property_failure_not_empty_result_or_empty_parent(self):
        self.adapter.native.override = {'ok': False, 'error_number': -1728}
        self.code('PROPERTY_UNAVAILABLE', self.use)
        self.assertEqual(self.adapter.scan_calls, [])

    def test_failed_continuation_consumes_cursor_without_partial_response(self):
        token = self.use(include_items=True, page_size=1)['next_cursor']
        self.adapter.native.override = {'ok': False, 'error_number': -1743}
        self.code('PERMISSION_DENIED', lambda: self.use(include_items=True, page_size=1, cursor=token))
        self.assertEqual(self.reads._cursors, {})

    def test_malformed_native_response_and_missing_public_fields(self):
        good = self.adapter.native.adapter.transport.call('inspect_tag_usage', {'id': 'tag-a'})
        for key in ('tag', 'class_code', 'typed_matches', 'membership', 'rows', 'preflight'):
            body = deepcopy(good)
            body.pop(key)
            self.adapter.native.override = body
            self.code('INVALID_RESPONSE', self.use)
        for key in ('name', 'parent_tag_id', 'id'):
            body = deepcopy(good)
            body['tag'].pop(key)
            self.adapter.native.override = body
            self.code('INVALID_RESPONSE', self.use)

    def test_conflicting_typed_and_collection_observation_rejected(self):
        good = self.adapter.native.adapter.transport.call('inspect_tag_usage', {'id': 'tag-a'})
        good['rows'][0][2] = 'Different'
        self.adapter.native.override = good
        self.code('INVALID_RESPONSE', self.use)

    def test_parent_hierarchy_is_observed_without_expanding_matches(self):
        p = self.reads.tag_usage('tag-parent', SCOPE)
        self.assertEqual(p['matched_count'], 0)
        self.assertEqual(self.use()['tag']['parent_tag_id'], 'tag-parent')
        self.assertEqual(p['hierarchy'], 'observed_parent_no_match_expansion')
        self.assertEqual(p['provenance'], 'direct_inherited_unestablished')

    def test_container_tag_observations_do_not_imply_task_tag_inheritance(self):
        self.adapter.rows[0][5] = 'project-a'
        self.adapter.rows[0][3] = []
        p = self.reads.tag_usage('tag-a', PROJECT)
        self.assertEqual((p['scanned_count'], p['matched_count']), (1, 0))
        self.assertEqual(p['tag_semantics'], 'observed_native_tag_set')
        self.assertEqual(p['provenance'], 'direct_inherited_unestablished')
        # existing collection readers provide a separate observed tag set; it is never merged here.
        self.assertNotIn('direct_assignment', json.dumps(p))

    def test_no_note_dependency_or_unrequested_expansion(self):
        self.adapter.workspace_notes = Mock(side_effect=AssertionError('No notes'))
        self.use()
        self.use(include_items=True)
        self.adapter.workspace_notes.assert_not_called()
        self.assertTrue(all(r['operation'] == 'tasks' for r in self.adapter.scan_calls))
        self.assertTrue(all('notes_search_limits' not in r and 'include_notes' not in r for r in self.adapter.scan_calls))
        self.assertTrue(all(r['operation'] == 'inspect_tag_usage' for r in self.adapter.native.calls))

    def test_input_validation_before_native_reads(self):
        invalid = [{'include_items': 1}, {'page_size': 0}, {'page_size': 101}, {'filters': {'notes_contains': 'x'}},
                   {'filters': {'tags_all': ['Direct']}}, {'filters': {'status': 'deleted'}},
                   {'filters': {'completed_from': '2032-01-01'}}, {'expected_tag_name': '\x00'}]
        for args in invalid:
            self.code('INVALID_INPUT', lambda: self.use(**args))
        self.assertEqual(self.adapter.tag_calls, [])

    def test_history_filters_require_explicit_logbook(self):
        for filters in ({'completed_from': '2032-01-01', 'completed_before': '2032-02-01', 'status': 'completed'},
                        {'project_id': 'project-a'}, {'direct_area_id': 'area-a'}):
            self.code('INVALID_INPUT', lambda: self.use(filters=filters))
        self.assertEqual(self.adapter.tag_calls, [])

    def test_service_schema_rejects_notes_title_raw_and_write_parameters(self):
        service = ThingsService(self.adapter)
        for extra in ({'include_notes': True}, {'notes_contains': 'x'}, {'execution': 'execute'},
                      {'scope': 'all'}, {'include_titles': True}, {'raw': 'PRIVATE'}):
            body, error = dispatch(service, 'things_tag_usage', {'tag_id': 'tag-a', 'scope': SCOPE, **extra})
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.assertEqual(self.adapter.tag_calls, [])
        body, error = dispatch(service, 'things_tag_usage', {'tag_id': 'tag-a', 'scope': SCOPE})
        self.assertFalse(error)
        self.assertEqual(body['matched_count'], 5)

    def test_public_schema_is_read_only_with_required_exact_id_and_scope(self):
        tool = next(t for t in TOOL_DEFINITIONS if t['name'] == 'things_tag_usage')
        self.assertEqual(tool['inputSchema']['required'], ['tag_id', 'scope'])
        self.assertFalse(tool['inputSchema']['additionalProperties'])
        self.assertFalse(tool['inputSchema']['properties']['include_items']['default'])
        self.assertTrue(tool['annotations']['readOnlyHint'])
        self.assertFalse(tool['annotations']['destructiveHint'])

    def test_existing_21_public_contracts_are_byte_equivalent(self):
        from hashlib import sha256
        from contract_fixture import before_ux
        definitions = [t for t in before_ux(TOOL_DEFINITIONS) if t['name'] != 'things_tag_usage']
        self.assertEqual(len(definitions), 21)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         'fe4315dbc96a828b27157a9b699669a1e4305dcaaec646fd6804a14223a73216')

    def test_compact_shared_batch_metadata_preserves_original_constraints(self):
        from things3_everywhere.capabilities import operation_capabilities
        from things3_everywhere.safety import WritePolicy
        ops = operation_capabilities(WritePolicy())['operations']
        self.assertEqual(ops['create.batch_sequential']['constraints'], {'shared_contract': 'create.batch_preview'})
        constraints = ops[ops['create.batch_sequential']['constraints']['shared_contract']]['constraints']
        self.assertEqual(constraints['maximum_tasks'], 5)
        self.assertFalse(constraints['retry'])
        self.assertFalse(constraints['rollback'])
        self.assertEqual(constraints['stop'], 'first_nonverified_result')

    def test_cli_summary_omits_item_ids_and_tag_names(self):
        from things3_everywhere.cli import summarize
        p = summarize(self.use(include_items=True))
        self.assertNotIn('Direct', json.dumps(p))
        self.assertNotIn('task-0000', json.dumps(p))
        self.assertNotIn('tag-a', json.dumps(p))
        self.assertEqual(p['observations']['matching_tasks'], 5)

    def test_serialized_mcp_budget_covers_both_response_copies(self):
        import anyio
        from mcp import types
        from things3_everywhere.server import build_server
        service = Mock()
        service.tag_usage.return_value = {'tag': {'name': '\x01' * 500000}}
        server = build_server(service)
        request = types.CallToolRequest(params=types.CallToolRequestParams(name='things_tag_usage',
            arguments={'tag_id': 'tag-a', 'scope': SCOPE}))
        result = anyio.run(server.request_handlers[types.CallToolRequest], request).root
        self.assertTrue(result.isError)
        self.assertEqual(result.structuredContent['error']['code'], 'SNAPSHOT_LIMIT')
        self.assertNotIn('observations', result.structuredContent)
        self.assertEqual(json.loads(result.content[0].text), result.structuredContent)

    def test_synthetic_checker_counts_only_and_read_only(self):
        result = subprocess.run([sys.executable, 'scripts/check_tag_usage.py', '--fake'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)['status'], 'PASS')
        self.assertEqual(result.stderr, '')
        for value in ('Direct', 'task-0000', 'tag-a', 'PRIVATE', 'p1.'):
            self.assertNotIn(value, result.stdout)

    def test_cursor_capacity_has_no_task_content_and_summary_allocates_no_walk(self):
        for _ in range(8):
            self.use(include_items=True, page_size=1)
        self.assertEqual(self.use()['matched_count'], 5)
        self.code('CURSOR_LIMIT', lambda: self.use(include_items=True, page_size=1))
        self.assertEqual(len(self.reads._cursors), 8)
        for value in ('Duplicate', 'Direct', 'task-0000', 'hierarchy_digest'):
            self.assertNotIn(value, json.dumps(self.reads._cursors))

    def test_no_callback_navigation_or_write_even_under_enabled_policy(self):
        from things3_everywhere.safety import WritePolicy
        service = ThingsService(self.adapter, WritePolicy(True))
        with patch('things3_everywhere.url_creation.LoopbackCallbacks', side_effect=AssertionError('No callback')), \
                patch('socket.socket.bind', side_effect=AssertionError('No listener')):
            p = service.tag_usage('tag-a', SCOPE)
        self.assertFalse(p['mutated'])
        self.assertFalse(p['ui_action_attempted'])
        self.assertEqual(self.adapter.native.dispatches, 0)

    def test_historical_parent_filters_remain_observed_current_relationships(self):
        transport = LifecycleTransport(3)
        transport.rows[0][5] = 'project-a'
        transport.rows[1][6] = 'area-a'
        for row in transport.rows:
            row[3] = ['Direct']
        self.adapter.workspace_scan = ThingsAppleScriptAdapter(transport=transport).workspace_scan
        for filters in ({'project_id': 'project-a'}, {'direct_area_id': 'area-a'}):
            p = self.reads.tag_usage('tag-a', LOGBOOK, filters=filters)
            self.assertEqual(p['matched_count'], 1)
            self.assertEqual(p['history']['parent_semantics'], 'observed_current_relationships_not_original_assignment')

    def test_project_containers_and_unlogged_history_excluded_by_existing_reader(self):
        transport = LifecycleTransport(4)
        for row in transport.rows:
            row[3] = ['Direct']
        transport.projects.add(transport.rows[0][0])
        transport.unlogged.add(transport.rows[1][0])
        self.adapter.workspace_scan = ThingsAppleScriptAdapter(transport=transport).workspace_scan
        p = self.reads.tag_usage('tag-a', LOGBOOK)
        self.assertEqual(p['matched_count'], 2)
        self.assertTrue(p['coverage']['scope_complete'])

    def test_scope_identity_conflict_is_rejected_by_shared_adapter(self):
        transport = Mock()
        row = deepcopy(self.adapter.rows[0])
        row[5] = 'project-a'
        transport.call.return_value = {'rows': [row]}
        self.adapter.workspace_scan = ThingsAppleScriptAdapter(transport=transport).workspace_scan
        self.code('IDENTITY_CONFLICT', lambda: self.reads.tag_usage('tag-a', AREA))

    def test_renamed_tag_with_expected_name_retires_continuation(self):
        token = self.use(include_items=True, page_size=1, expected_tag_name='Direct')['next_cursor']
        self.adapter.native.tags['tag-a']['name'] = 'Renamed'
        self.code('TAG_CHANGED', lambda: self.use(include_items=True, page_size=1,
            expected_tag_name='Direct', cursor=token))
        self.assertEqual(self.reads._cursors, {})


@unittest.skipUnless(sys.platform == 'darwin', 'Native AppleScript requires macOS and the Things dictionary')
class NativeUsageTests(unittest.TestCase):
    def test_usage_resolves_typed_identity_and_complete_collision_evidence_without_writing(self):
        result = native_tag({'operation': 'inspect_tag_usage', 'id': 'existing-tag'}, tags=[{'name': 'Exact 雪'}])
        self.assertTrue(result['ok'])
        self.assertEqual(result['class_code'], 'tstg')
        self.assertEqual(result['preflight'], {'scanned_count': 1, 'exact_name_matches': 1,
            'ambiguous_name_matches': 0, 'complete': True, 'scope': 'application_tags'})
        self.assertEqual(result['synthetic_dispatches'], 0)

    def test_usage_collision_normalization_uses_native_foundation(self):
        for name, other in [('Café', 'Cafe\u0301'), ('Straße', 'STRASSE'), ('Σ', 'ς'), ('Ａ', 'A')]:
            result = native_tag({'operation': 'inspect_tag_usage', 'id': 'existing-tag'},
                tags=[{'name': name}, {'id': 'other', 'name': other}])
            self.assertTrue(result['ok'])
            self.assertEqual(result['preflight']['ambiguous_name_matches'], 1)
            self.assertEqual(result['synthetic_dispatches'], 0)

    def test_unknown_wrong_kind_and_duplicate_typed_membership(self):
        for tags in ([], [{'class_code': 'tstk'}], [{'class_code': 'tspt'}], [{'class_code': 'tsaa'}], [{}, {}]):
            result = native_tag({'operation': 'inspect_tag_usage', 'id': 'existing-tag'}, tags=tags)
            self.assertFalse(result['ok'])
            self.assertEqual(result['synthetic_dispatches'], 0)

    def test_public_name_parent_failures_preserved(self):
        for prop in ('name', 'parent'):
            for error in (-1728, -1708, -1743, -1712):
                result = native_tag({'operation': 'inspect_tag_usage', 'id': 'existing-tag'}, tags=[{}], failures={prop: error})
                self.assertFalse(result['ok'])
                self.assertEqual(result['error_number'], error)
                self.assertEqual(result['synthetic_dispatches'], 0)

    def test_usage_native_fields_are_fixed_read_only(self):
        for request in ({'operation': 'inspect_tag_usage', 'id': 'existing-tag', 'fields': {'title': 'x'}},
                        {'operation': 'inspect_tag_usage', 'id': 'existing-tag', 'execution': 'execute'}):
            result = native_tag(request, tags=[{}], enabled=True)
            self.assertFalse(result['ok'])
            self.assertEqual(result['synthetic_dispatches'], 0)

    def test_usage_hierarchy_500_cap_and_invalid_graphs(self):
        for tags in ([{'id': f'tag-{i}'} for i in range(501)], [{'parent': 'missing'}],
                     [{'parent': 'existing-tag'}]):
            result = native_tag({'operation': 'inspect_tag_usage', 'id': 'existing-tag'}, tags=tags)
            self.assertFalse(result['ok'])
            self.assertEqual(result['synthetic_dispatches'], 0)
