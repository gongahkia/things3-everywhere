from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.project_summary import checked_summary
from things3_everywhere.server import tool_result
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.validation import destination
from things3_everywhere.workspace import WorkspaceReads
from project_summary_fixture import SummaryFixture
from test_service import FakeAdapter


class ProjectSummaryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = SummaryFixture()
        self.reads = WorkspaceReads(self.fixture)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)

    def summary(self, **kwargs):
        return self.reads.collections('project', include_open_counts=True, **kwargs)

    def test_counts_match_complete_scoped_queries_for_all_statuses_and_memberships(self):
        result = self.summary()
        self.assertEqual([p['open_task_count'] for p in result['collections']], [1, 1, 0])
        for project in result['collections']:
            tasks = self.reads.tasks({'kind': 'project', 'id': project['id']}, {'status': 'open'}, page_size=100)
            self.assertFalse(tasks['has_more'])
            self.assertEqual(project['open_task_count'], tasks['matched_count'])
        self.assertTrue(result['open_counts']['complete'])
        self.assertEqual(result['open_counts']['candidate_tasks'], 6)
        self.assertEqual(result['notes_state'], 'not_accessed')
        self.assertFalse(result['mutated'])
        self.assertFalse(result['ui_action_attempted'])
        self.assertEqual(result['consistency'], 'bounded_rescan_non_atomic')
        self.assertEqual(result['collections'][0]['name'], result['collections'][1]['name'])
        public = json.dumps(result)
        for value in ('_count_digest', '_count_candidates', 'Synthetic task', '"logged-only"', '"tags"', '"notes"'):
            self.assertNotIn(value, public)

    def test_empty_workspace_is_complete_zero_not_unsupported(self):
        self.fixture.projects = []
        self.assertEqual(self.summary()['collections'], [])
        self.assertEqual(self.summary()['open_counts']['candidate_tasks'], 0)

    def test_exact_500_and_aggregate_overflow_never_partial(self):
        self.fixture.children['project-a'] = [[f't-{i}', 'open', 'project-a', True, False, 'ordinary'] for i in range(499)]
        self.assertEqual(self.summary()['collections'][0]['open_task_count'], 499)
        self.fixture.children['project-a'].append(['t-499', 'open', 'project-a', True, False, 'ordinary'])
        self.code('SNAPSHOT_LIMIT', self.summary)
        self.fixture.children['project-b'] = []
        self.assertEqual(self.summary()['collections'][0]['open_task_count'], 500)

    def test_project_limit_wrong_kind_and_duplicate_project_ids(self):
        for rows, code in ((self.fixture.projects * 2, 'IDENTITY_CONFLICT'),
                           ([['area', 'project-a', 'Wrong', None, None, None]], 'INVALID_RESPONSE'),
                           ([['project', f'p-{i}', 'P', None, 'open', None] for i in range(501)], 'SNAPSHOT_LIMIT')):
            response = self.fixture.response()
            response['rows'] = rows
            self.code(code, lambda: checked_summary(response))

    def test_child_identity_active_parent_wrapper_and_wrong_kind_guards(self):
        for row, code in ((['open', 'open', 'project-a', True, False, 'ordinary'], 'IDENTITY_CONFLICT'),
                          (['bad', 'open', 'project-b', True, False, 'ordinary'], 'IDENTITY_CONFLICT'),
                          (['bad', 'open', 'project-a', True, False, 'project'], 'ITEM_KIND_UNSUPPORTED'),
                          (['bad', 'open', None, True, True, 'ordinary'], 'ITEM_KIND_UNSUPPORTED'),
                          (['bad', 'unknown', 'project-a', True, False, 'ordinary'], 'INVALID_RESPONSE'),
                          (['bad', 'open', 'project-a', 1, False, 'ordinary'], 'INVALID_RESPONSE')):
            response = self.fixture.response()
            response['project_tasks'][0][1].append(row)
            self.code(code, lambda: checked_summary(response))
        response = self.fixture.response()
        response['project_tasks'][1][1].append(['open', 'open', 'project-b', True, False, 'ordinary'])
        self.code('IDENTITY_CONFLICT', lambda: checked_summary(response))

    def test_missing_duplicate_and_extra_evidence_groups_fail_closed(self):
        for change in ('missing', 'duplicate', 'unknown', 'malformed'):
            response = self.fixture.response()
            if change == 'missing': response['project_tasks'].pop()
            elif change == 'duplicate': response['project_tasks'][1] = deepcopy(response['project_tasks'][0])
            elif change == 'unknown': response['project_tasks'][0][0] = 'not-in-projects'
            else: response['project_tasks'][0][1] = None
            self.code('IDENTITY_CONFLICT' if change in ('duplicate', 'unknown') else 'INVALID_RESPONSE',
                      lambda: checked_summary(response))

    def test_opt_in_only_and_argument_binding(self):
        self.assertNotIn('open_task_count', self.reads.collections('project')['collections'][0])
        for kind in ('builtin', 'tag', 'area'):
            self.code('INVALID_INPUT', lambda: self.reads.collections(kind, include_open_counts=True))
        for flag in (1, None, 'true'):
            self.code('INVALID_INPUT', lambda: self.reads.collections('project', include_open_counts=flag))
        first = self.summary(page_size=1)
        self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.collections('project', page_size=1, cursor=first['next_cursor']))
        second = self.summary(page_size=1, cursor=first['next_cursor'])
        self.assertNotEqual(first['collections'][0]['id'], second['collections'][0]['id'])
        self.code('CURSOR_UNAVAILABLE', lambda: self.summary(page_size=1, cursor=first['next_cursor']))

    def test_changes_outside_returned_page_invalidate_even_if_count_unchanged(self):
        for change in ('status', 'identity', 'membership', 'project_name', 'project_parent', 'projects'):
            self.setUp()
            first = self.summary(page_size=1)
            if change == 'status': self.fixture.children['project-b'][0][1] = 'completed'
            elif change == 'identity': self.fixture.children['project-b'][0][0] = 'different-open'
            elif change == 'membership': self.fixture.children['project-b'][0][3:] = [False, False, 'inactive']
            elif change == 'project_name': self.fixture.projects[-1][2] = 'Renamed'
            elif change == 'project_parent': self.fixture.projects[-1][3] = 'area-other'
            else: self.fixture.projects.pop()
            self.code('COLLECTION_CHANGED', lambda: self.summary(page_size=1, cursor=first['next_cursor']))

    def test_concurrent_summary_and_query_keep_independent_request_state(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda i: self.summary() if i % 2 else self.reads.tasks(
                {'kind': 'project', 'id': 'project-a'}, {'status': 'open'}), range(8)))
        for i, result in enumerate(results):
            self.assertEqual(result['collections'][0]['open_task_count'] if i % 2 else result['matched_count'], 1)

    def test_adapter_transport_fixed_projection_no_notes_or_unrelated_fields(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps(self.fixture.response()).encode(), b''))
        transport = AppleScriptTransport(run=run, preflight=lambda: None)
        adapter = ThingsAppleScriptAdapter(transport=transport)
        result = adapter.workspace_scan({'operation': 'collections', 'kind': 'project', 'include_open_counts': True})
        self.assertEqual(result[0]['open_task_count'], 1)
        self.assertEqual(json.loads(run.call_args.kwargs['input']), {
            'operation': 'workspace_collections', 'kind': 'project', 'include_open_counts': True})
        self.assertEqual(run.call_args.kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
        self.assertEqual(run.call_args.kwargs['timeout'], 20)
        for payload in ({'kind': 'area', 'include_open_counts': True}, {'kind': 'project', 'include_notes': True}):
            self.code('INVALID_INPUT', lambda: transport.call('workspace_collections', payload))

    def test_native_count_projection_is_narrow_bounded_and_change_checked(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        helper = source.split('on projectCountRows(')[1].split('end projectCountRows')[0]
        for forbidden in ('notes of', 'properties of', 'name of', 'tags of', 'due date', 'make new', 'activate'):
            self.assertNotIn(forbidden, helper)
        self.assertLess(helper.index('childCount > remainingCandidates'), helper.index('set childIDs'))
        self.assertIn('my activeTaskID(itemID)', helper)
        self.assertIn('exists project id itemID', helper)
        self.assertIn('my taskCandidate(class of activeReference, isProject)', helper)
        for field in ('id', 'status', 'id of project', 'class', 'modification date'):
            self.assertIn(f'if ({field} of children) is not', helper)
        active = source.split('on activeTaskID(')[1].split('end activeTaskID')[0]
        self.assertIn('set matchedIDs to id of matches', active)
        self.assertIn('if (count of matchedIDs) > 1 then error number 7112', active)
        self.assertIn('if (item 1 of matchedIDs) is not targetID then error number 7105', active)

    def test_six_request_checker_over_synthetic_stdio_is_sanitized(self):
        result = subprocess.run([sys.executable, 'scripts/check_everyday.py', '--fake', '--compare-scoped'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['six_request_mcp_calls'], 6)
        self.assertEqual(report['failed_arguments'], 0)
        self.assertEqual(report['unnecessary_discoveries'], 0)
        self.assertFalse(report['notes_requested'])
        for secret in ('task-0000', 'project-a', 'Duplicate', 'Explicit notes', 'p1.'):
            self.assertNotIn(secret, result.stdout)


class DestinationAndPresentationTests(unittest.TestCase):
    def test_creation_defaults_canonical_ids_and_stable_destinations(self):
        service = ThingsService(FakeAdapter())
        for dest in (None, {'kind': 'builtin', 'id': 'Inbox'}, {'kind': 'project', 'id': 'project-a'},
                     {'kind': 'area', 'id': 'area-a'}):
            args = {'fields': {'title': 'Example task'}, 'execution': 'preview'}
            if dest is not None: args['destination'] = dest
            result, failed = dispatch(service, 'things_create_task', args)
            self.assertFalse(failed, result)
            self.assertEqual(result['normalized_request']['destination'], destination(dest))
            self.assertFalse(result['mutated'])
        self.assertEqual(service.adapter.writes, [])

    def test_native_collection_and_other_builtin_destinations_stay_rejected(self):
        service = ThingsService(FakeAdapter())
        for id in ('TMInboxListSource', 'Today', 'Upcoming', 'Anytime', 'Someday', 'Logbook', 'Trash'):
            result, failed = dispatch(service, 'things_create_task', {
                'fields': {'title': 'Example task'}, 'destination': {'kind': 'builtin', 'id': id}, 'execution': 'preview'})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'INVALID_INPUT')
            self.assertIn('id=Inbox', result['error']['message'])
        self.assertEqual(service.adapter.writes, [])

    def test_builtin_native_scope_and_creation_identity_are_distinct(self):
        from things3_everywhere.workspace import checked_rows
        rows = [['builtin', 'TM' + n, n, None, None, n] for n in ('Inbox', 'Today', 'Upcoming')]
        observed = checked_rows({'rows': rows}, 'builtin')
        by_name = {r['name']: r for r in observed}
        self.assertEqual(by_name['Inbox']['creation_destination'], {'kind': 'builtin', 'id': 'Inbox'})
        self.assertNotEqual(by_name['Inbox']['id'], by_name['Inbox']['scope']['id'])
        self.assertIsNone(by_name['Today']['creation_destination'])
        self.assertIsNone(by_name['Upcoming']['creation_destination'])

    def test_compact_serialization_preserves_both_full_payloads_and_errors(self):
        for body, failed in ((WorkspaceReads(SummaryFixture()).collections('project', include_open_counts=True), False),
                             ({'error': {'code': 'UNCERTAIN', 'outcome': 'unknown', 'affected_id': 'task-a',
                                         'recovery': 'Inspect manually', 'blockers': ['RECURRENCE_UNSAFE']}}, True)):
            result = tool_result(body, failed)
            self.assertEqual(result.structuredContent, body)
            self.assertEqual(json.loads(result.content[0].text), body)
            self.assertEqual(result.isError, failed)
            self.assertLess(len(result.content[0].text), len(json.dumps(body, ensure_ascii=True)))

    def test_tool_description_makes_inbox_default_and_summary_selection_explicit(self):
        definitions = {t['name']: t for t in TOOL_DEFINITIONS}
        self.assertEqual(len(definitions), 24)
        self.assertIn('omitted destination defaults to Inbox', definitions['things_create_task']['description'])
        self.assertIn('no discovery is needed', definitions['things_create_task']['description'])
        self.assertIn('include_open_counts=true', definitions['things_list_collections']['description'])


if __name__ == '__main__':
    unittest.main()
