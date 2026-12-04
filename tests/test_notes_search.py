from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.workspace import WorkspaceReads, NOTES_SEARCH_BYTES
from workspace_fixture import WorkspaceFixture


SCOPE = {'kind': 'builtin', 'id': 'Inbox'}
FILTER = {'notes_contains': 'needle'}


class NotesFixture(WorkspaceFixture):
    def __init__(self, count=10):
        super().__init__(count)
        self.notes = {r[0]: 'PRIVATE nonmatching text' for r in self.rows}
        self.scopes_read = []
        self.budgets = []

    def workspace_notes(self, scope, ids, *, byte_limit=None):
        self.notes_calls.append(list(ids))
        self.scopes_read.append(deepcopy(scope))
        self.budgets.append(byte_limit)
        return {id: self.notes[id] for id in ids if id in self.notes}


class NotesSearchTests(unittest.TestCase):
    def setUp(self):
        self.adapter = NotesFixture()
        self.reads = WorkspaceReads(self.adapter)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def query(self, **kwargs):
        return self.reads.tasks(SCOPE, FILTER, **kwargs)

    def test_positive_negative_and_exact_coverage(self):
        self.adapter.notes['task-0004'] = 'PRIVATE needle content'
        p = self.query()
        self.assertEqual([r['id'] for r in p['tasks']], ['task-0004'])
        self.assertEqual((p['scanned_count'], p['matched_count'], p['count']), (10, 1, 1))
        self.assertEqual(p['notes_search']['summary_candidates'], 10)
        self.assertEqual(p['notes_search']['searched_count'], 10)
        self.assertTrue(p['notes_search']['complete'])
        self.assertNotIn('PRIVATE', json.dumps(p))
        self.adapter.notes['task-0004'] = ''
        p = self.query()
        self.assertEqual(p['matched_count'], 0)
        self.assertEqual(p['notes_search']['searched_count'], 10)

    def test_filtering_before_pagination_and_no_duplicates(self):
        self.adapter = NotesFixture(100)
        self.reads = WorkspaceReads(self.adapter)
        for id in ('task-0050', 'task-0099'):
            self.adapter.notes[id] = 'needle'
        first = self.query(page_size=1)
        second = self.query(page_size=1, cursor=first['next_cursor'])
        self.assertEqual(first['tasks'][0]['id'], 'task-0050')
        self.assertEqual(second['tasks'][0]['id'], 'task-0099')
        self.assertEqual(first['matched_count'], 2)
        self.assertIsNone(second['next_cursor'])
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(page_size=1, cursor=first['next_cursor']))

    def test_unicode_punctuation_newlines_and_case_sensitive_substrings(self):
        self.adapter.notes['task-0000'] = 'PRIVATE PostgreSQL\n雪😀 "quotes" \\ 100% &.'
        for phrase in ('PostgreSQL', '\n雪😀', '"quotes" \\ 100% &.'):
            p = self.reads.tasks(SCOPE, {'notes_contains': phrase})
            self.assertEqual(p['matched_count'], 1)
        self.assertEqual(self.reads.tasks(SCOPE, {'notes_contains': 'postgresql'})['matched_count'], 0)

    def test_invalid_filter_values_and_unknown_arguments_fail_before_reads(self):
        for value in ('', '  \n\t', '\u2003', 'x' * 501, '\x00', '\ud800', None, [], {}, 4, True):
            body, failed = dispatch(ThingsService(self.adapter), 'things_query_tasks',
                                    {'scope': SCOPE, 'filters': {'notes_contains': value}})
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        for extra in ({'notes_byte_limit': 2}, {'execute': True}):
            _, failed = dispatch(ThingsService(self.adapter), 'things_query_tasks', {'scope': SCOPE, **extra})
            self.assertTrue(failed)
        self.assertEqual(self.adapter.scan_calls, [])

    def test_summary_prefilters_apply_before_candidate_limit_and_notes_read(self):
        self.adapter = NotesFixture(205)
        self.reads = WorkspaceReads(self.adapter)
        for row in self.adapter.rows:
            row[1] = 'other'
        self.adapter.rows[150][1] = 'specific title'
        self.adapter.notes['task-0150'] = 'needle'
        filters = {**FILTER, 'title_contains': 'specific', 'status': 'open', 'tags_all': ['Direct'],
                   'deadline_from': '2032-02-29', 'deadline_through': '2032-02-29'}
        p = self.reads.tasks(SCOPE, filters)
        self.assertEqual(p['matched_count'], 1)
        self.assertEqual(self.adapter.notes_calls, [['task-0150']])
        self.assertEqual(p['notes_search']['summary_candidates'], 1)
        self.assertEqual(p['scanned_count'], 205)

    def test_scopes_are_explicit_and_area_excludes_project_children(self):
        self.adapter.rows[0][5] = 'project-a'
        self.adapter.notes['task-0000'] = 'needle'
        self.assertEqual(self.reads.tasks({'kind': 'area', 'id': 'area-a'}, FILTER)['matched_count'], 0)
        self.assertNotIn('task-0000', self.adapter.notes_calls[-1])
        self.assertEqual(self.reads.tasks({'kind': 'project', 'id': 'project-a'}, FILTER)['matched_count'], 1)
        for name in ('Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday'):
            self.reads.tasks({'kind': 'builtin', 'id': name}, FILTER)
            self.assertEqual(self.adapter.scopes_read[-1], {'kind': 'builtin', 'id': name})
        self.adapter.rows[0][2] = 'completed'
        self.adapter.logged_ids.add('task-0000')
        self.assertEqual(self.reads.tasks({'kind': 'project', 'id': 'project-a'}, FILTER)['matched_count'], 0)
        self.assertEqual(self.reads.tasks({'kind': 'builtin', 'id': 'Logbook'}, FILTER)['matched_count'], 1)
        self.code('INVALID_INPUT', lambda: self.reads.tasks({'kind': 'builtin', 'id': 'Trash'}, FILTER))

    def test_default_has_no_notes_read_and_old_projection_remains_page_only(self):
        self.reads.tasks(SCOPE, {'title_contains': 'Duplicate'}, page_size=1)
        self.assertEqual(self.adapter.notes_calls, [])
        p = self.reads.tasks(SCOPE, page_size=1, include_notes=True)
        self.assertEqual(len(self.adapter.notes_calls[0]), 1)
        self.assertIsNone(self.adapter.budgets[0])
        self.assertNotIn('notes_search', p)

    def test_search_projection_is_matched_page_only_without_duplicate_note_read(self):
        self.adapter.notes['task-0001'] = 'PRIVATE needle first'
        self.adapter.notes['task-0008'] = 'PRIVATE needle second'
        p = self.query(page_size=1, include_notes=True)
        self.assertEqual(p['tasks'][0]['notes'], 'PRIVATE needle first')
        self.assertNotIn('PRIVATE needle second', json.dumps(p))
        self.assertNotIn('nonmatching', json.dumps(p))
        self.assertEqual(len(self.adapter.notes_calls), 1)
        self.assertEqual(len(self.adapter.scan_calls), 2)
        self.assertEqual(self.adapter.budgets, [NOTES_SEARCH_BYTES])

    def test_cursor_state_holds_digests_not_raw_notes(self):
        for id in ('task-0000', 'task-0001'):
            self.adapter.notes[id] = 'PRIVATE_RAW needle notes'
        self.query(page_size=1)
        stored = json.dumps(self.reads._cursors)
        self.assertNotIn('PRIVATE_RAW', stored)
        self.assertNotIn('nonmatching text', stored)
        state = next(iter(self.reads._cursors.values()))
        self.assertEqual(len(state['digest']), 64)
        self.assertEqual(len(state['summary_digest']), 64)

    def test_candidate_limit_below_at_and_above_100(self):
        for count in (0, 99, 100, 101):
            a = NotesFixture(count)
            r = WorkspaceReads(a)
            if count > 100:
                self.code('NOTES_SEARCH_LIMIT', lambda: r.tasks(SCOPE, FILTER))
                self.assertEqual(a.notes_calls, [])
            else:
                p = r.tasks(SCOPE, FILTER)
                self.assertEqual(p['notes_search']['searched_count'], count)

    def test_scope_scan_cap_is_not_relaxed(self):
        a = NotesFixture(501)
        self.code('SNAPSHOT_LIMIT', lambda: WorkspaceReads(a).tasks(SCOPE, {**FILTER, 'title_contains': 'none'}))
        self.assertEqual(a.notes_calls, [])

    def test_per_note_limit_includes_astral_unicode(self):
        self.adapter.notes['task-0000'] = '😀' * 20000
        self.assertEqual(self.reads.tasks(SCOPE, {'notes_contains': '😀'})['matched_count'], 1)
        self.adapter.notes['task-0000'] += '😀'
        self.code('PROPERTY_LIMIT', lambda: self.query())

    def test_utf8_budget_at_boundary_and_over_for_ascii_and_multibyte(self):
        for char in ('x', '😀'):
            count, remainder = divmod(NOTES_SEARCH_BYTES // len(char.encode()), 20000)
            a = NotesFixture(count + 1)
            a.notes = {id: char * 20000 for id in list(a.notes)[:count]}
            a.notes[f'task-{count:04}'] = char * remainder
            r = WorkspaceReads(a)
            p = r.tasks(SCOPE, {'notes_contains': char})
            self.assertEqual(p['notes_search']['utf8_bytes'], NOTES_SEARCH_BYTES)
            a.notes[f'task-{count:04}'] += char
            self.code('NOTES_SEARCH_LIMIT', lambda: r.tasks(SCOPE, {'notes_contains': char}))

    def test_missing_or_invalid_note_values_never_become_zero_match(self):
        self.adapter.notes.pop('task-0000')
        self.code('COLLECTION_CHANGED', lambda: self.query())
        for value in (None, 1, '\ud800', 'PRIVATE\x00'):
            self.adapter.notes['task-0000'] = value
            self.code('INVALID_RESPONSE', lambda: self.query())

    def test_backend_errors_and_private_exceptions_are_not_negative_matches(self):
        for code in ('PERMISSION_DENIED', 'TIMEOUT', 'PROPERTY_LIMIT', 'SNAPSHOT_LIMIT', 'ITEM_KIND_UNSUPPORTED'):
            self.adapter.workspace_notes = Mock(side_effect=BridgeError(code, 'Fixed failure.'))
            body, failed = dispatch(ThingsService(self.adapter), 'things_query_tasks', {'scope': SCOPE, 'filters': FILTER})
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], code)
            self.assertNotIn('tasks', body)
        self.adapter.workspace_notes = Mock(side_effect=RuntimeError('PRIVATE note text'))
        body, failed = dispatch(ThingsService(self.adapter), 'things_query_tasks', {'scope': SCOPE, 'filters': FILTER})
        self.assertTrue(failed)
        self.assertNotIn('PRIVATE', json.dumps(body))
        a = NotesFixture(2)
        a.notes = {id: 'needle' for id in a.notes}
        reads = WorkspaceReads(a)
        token = reads.tasks(SCOPE, FILTER, page_size=1)['next_cursor']
        a.workspace_notes = Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            reads.tasks(SCOPE, FILTER, page_size=1, cursor=token)
        self.assertEqual(reads._cursors, {})

    def test_note_only_changes_invalidate_including_nonmatches_and_missing_stamps(self):
        for changed_id, replacement in (('task-0000', 'no match'), ('task-0002', 'needle'),
                                        ('task-0001', 'PRIVATE needle changed')):
            a = NotesFixture(3)
            for row in a.rows:
                row[7] = None
            a.notes.update({'task-0000': 'needle', 'task-0001': 'needle'})
            r = WorkspaceReads(a)
            token = r.tasks(SCOPE, FILTER, page_size=1)['next_cursor']
            a.notes[changed_id] = replacement
            self.code('COLLECTION_CHANGED', lambda: r.tasks(SCOPE, FILTER, page_size=1, cursor=token))
            self.assertEqual(r._cursors, {})
            self.code('CURSOR_UNAVAILABLE', lambda: r.tasks(SCOPE, FILTER, page_size=1, cursor=token))

    def test_membership_change_during_note_read_rejects_even_zero_match(self):
        original = self.adapter.workspace_notes
        def changed(scope, ids, **kwargs):
            values = original(scope, ids, **kwargs)
            self.adapter.rows.pop()
            return values
        self.adapter.workspace_notes = changed
        self.code('COLLECTION_CHANGED', lambda: self.query())

    def test_incompatible_scope_filter_projection_and_budget(self):
        self.adapter.notes = {id: 'needle' for id in self.adapter.notes}
        token = self.query(page_size=1)['next_cursor']
        for extra in ({'filters': {'notes_contains': 'different'}}, {'include_notes': True}, {'page_size': 2}):
            args = {'scope': SCOPE, 'filters': FILTER, 'page_size': 1, 'cursor': token, **extra}
            self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.tasks(**args))
        self.code('CURSOR_INCOMPATIBLE', lambda: self.reads.tasks({'kind': 'builtin', 'id': 'Today'}, FILTER, page_size=1, cursor=token))
        with patch('things3_everywhere.workspace.NOTES_SEARCH_BYTES', NOTES_SEARCH_BYTES - 1):
            self.code('CURSOR_INCOMPATIBLE', lambda: self.query(page_size=1, cursor=token))

    def test_restart_expiry_and_slow_read_do_not_return_a_page(self):
        now = 0
        self.reads.clock = lambda: now
        self.adapter.notes = {id: 'needle' for id in self.adapter.notes}
        token = self.query(page_size=1)['next_cursor']
        self.code('CURSOR_INSTANCE_MISMATCH', lambda: WorkspaceReads(self.adapter).tasks(SCOPE, FILTER, page_size=1, cursor=token))
        now = 300
        calls = len(self.adapter.notes_calls)
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(page_size=1, cursor=token))
        self.assertEqual(len(self.adapter.notes_calls), calls)
        now = 0
        token = self.query(page_size=1)['next_cursor']
        original = self.adapter.workspace_notes
        def slow(scope, ids, **kwargs):
            nonlocal now
            values = original(scope, ids, **kwargs)
            now = 301
            return values
        self.adapter.workspace_notes = slow
        self.code('CURSOR_UNAVAILABLE', lambda: self.query(page_size=1, cursor=token))
        self.assertEqual(self.reads._cursors, {})

    def test_search_cursor_capacity_is_still_eight(self):
        self.adapter.notes = {id: 'needle' for id in self.adapter.notes}
        for _ in range(8):
            self.query(page_size=1)
        self.code('CURSOR_LIMIT', lambda: self.query(page_size=1))
        self.assertEqual(len(self.reads._cursors), 8)

    def test_non_candidate_notes_do_not_expand_the_search(self):
        self.adapter.rows[0][1] = self.adapter.rows[1][1] = 'selected'
        self.adapter.notes['task-0000'] = self.adapter.notes['task-0001'] = 'needle'
        filters = {**FILTER, 'title_contains': 'selected'}
        first = self.reads.tasks(SCOPE, filters, page_size=1)
        self.adapter.notes['task-0009'] = 'PRIVATE changed outside prefilters'
        second = self.reads.tasks(SCOPE, filters, page_size=1, cursor=first['next_cursor'])
        self.assertEqual(second['tasks'][0]['id'], 'task-0001')
        self.assertTrue(all(len(ids) == 2 for ids in self.adapter.notes_calls))

    def test_no_private_database_or_mutation_dispatch(self):
        for operation in ('create_task', 'update_task', 'complete_task', 'reveal_task'):
            setattr(self.adapter, operation, Mock(side_effect=AssertionError('Mutation forbidden')))
        with patch.object(sqlite3, 'connect', side_effect=AssertionError('Database forbidden')):
            self.query()
        for operation in ('create_task', 'update_task', 'complete_task', 'reveal_task'):
            getattr(self.adapter, operation).assert_not_called()

    def test_real_adapter_rejects_duplicate_unexpected_and_invalid_records(self):
        t = Mock()
        a = ThingsAppleScriptAdapter(transport=t)
        for rows in ([['task-a', 'N'], ['task-a', 'N']], [['other', 'N']], [['task-a', None]]):
            t.call.return_value = {'rows': rows}
            self.code('INVALID_RESPONSE', lambda: a.workspace_notes(SCOPE, ['task-a'], byte_limit=NOTES_SEARCH_BYTES))
        t.call.return_value = {'rows': [['task-a', '😀' * 100]]}
        self.code('NOTES_SEARCH_LIMIT', lambda: a.workspace_notes(SCOPE, ['task-a'], byte_limit=399))

    def test_transport_budget_validation_oversized_response_and_structured_limit(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"ok":true,"rows":[]}', b''))
        t = AppleScriptTransport(run=run, preflight=lambda: None)
        for budget in (-1, NOTES_SEARCH_BYTES + 1, True, '524288'):
            self.code('INVALID_INPUT', lambda: t.call('workspace_notes', {'scope': SCOPE, 'ids': ['task-a'], 'byte_limit': budget}))
        run.assert_not_called()
        run.return_value = subprocess.CompletedProcess([], 0, b' ' * 4_000_001, b'PRIVATE')
        self.code('NOTES_SEARCH_LIMIT', lambda: t.call('workspace_notes', {'scope': SCOPE, 'ids': ['task-a'], 'byte_limit': NOTES_SEARCH_BYTES}))
        run.return_value = subprocess.CompletedProcess([], 0, b'{"ok":false,"error_number":7117}', b'')
        self.code('NOTES_SEARCH_LIMIT', lambda: t.call('workspace_notes', {'scope': SCOPE, 'ids': ['task-a'], 'byte_limit': NOTES_SEARCH_BYTES}))
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['byte_limit'], NOTES_SEARCH_BYTES)
        self.assertEqual(run.call_args.kwargs['env']['THINGS_ALLOW_WRITES'], 'false')

    def test_worst_case_json_escaping_fits_existing_transport_limit(self):
        chunks = ['\x01' * 5000] * 100
        chunks[0] += '\x01' * (NOTES_SEARCH_BYTES - 500000)
        # redistribute without violating the per-note character limit.
        chunks[0], chunks[1] = chunks[0][:20000], chunks[1] + chunks[0][20000:]
        self.assertTrue(all(len(s) <= 20000 for s in chunks))
        self.assertEqual(sum(len(s.encode()) for s in chunks), NOTES_SEARCH_BYTES)
        response = {'ok': True, 'rows': [[f'task-{i}', s] for i, s in enumerate(chunks)]}
        self.assertLess(len(json.dumps(response, ensure_ascii=True).encode()), 4_000_000)

    @unittest.skipUnless(sys.platform == 'darwin', 'Synthetic AppleScript helper requires macOS')
    def test_applescript_unicode_size_helper_without_contacting_things(self):
        source = Path('src/things3_everywhere/workspace.applescript').read_text()
        helper = source[source.index('on notesSearchSize'):source.index('end notesSearchSize') + len('end notesSearchSize')]
        script = 'use framework "Foundation"\n' + helper + '\nreturn my notesSearchSize("雪😀")\n'
        r = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=10)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), '2, 7')
        self.assertIn('if usedNoteBytes > searchByteLimit then error number 7117', source)
        self.assertIn('if item 6 of summary is not ((scope\'s objectForKey:"id") as text) then error number 7114', source)
