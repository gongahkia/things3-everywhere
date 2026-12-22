"""Bounded exact-ID contracts, real transport seam and instrumented fixed readers."""
import json
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.batch import checked_response, request_value, MAX_BYTES, NOTES_SEARCH_BYTES
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch, TOOL_DEFINITIONS
from things3_everywhere.transport import AppleScriptTransport, SCRIPT
from test_projections import handler


def found(id='task-a', *, notes=False, parent=False, text='Synthetic\n雪 🐢'):
    entry = {'id': id, 'outcome': 'found', 'kind': 'to do',
             'row': [id, 'Same synthetic title', *([text] if notes else []), 'open', ['Tag'], None]}
    if parent:
        entry['parent_context'] = {'project_id': 'project-a', 'area_id': None}
    return entry


def missing(id='missing'):
    return {'id': id, 'outcome': 'not_found', 'error_code': 'NOT_FOUND'}


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.override = None
        self.note_reads = 0

        def run(argv, **kwargs):
            self.assertEqual(argv, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertEqual(kwargs['timeout'], 20)
            req = json.loads(kwargs['input'])
            self.assertEqual(req['operation'], 'get_tasks')
            self.assertLessEqual(len(kwargs['input']), 8192)
            self.requests.append(req)
            rows = []
            for id in req['ids']:
                if id == 'missing':
                    rows.append(missing(id))
                elif id == 'project-a':
                    rows.append({'id': id, 'outcome': 'unsupported_kind', 'error_code': 'ITEM_KIND_UNSUPPORTED'})
                else:
                    rows.append(found(id, notes=req['include_notes'], parent=req['include_parent']))
                    self.note_reads += int(req['include_notes'])
            body = self.override if self.override is not None else {'ok': True, 'results': rows}
            return subprocess.CompletedProcess(argv, 0, json.dumps(body).encode(), b'PRIVATE_SYNTHETIC')

        self.runner = Mock(side_effect=run)
        self.transport = AppleScriptTransport(run=self.runner, preflight=lambda: None)
        self.adapter = ThingsAppleScriptAdapter(transport=self.transport)
        self.service = ThingsService(self.adapter)

    def call(self, **args):
        return dispatch(self.service, 'things_get_tasks', args)

    def test_one_id_default_is_notes_free_and_parent_free(self):
        body, failed = self.call(ids=['task-a'])
        self.assertFalse(failed)
        self.assertEqual(body['requested_count'], body['found_count'], 1)
        self.assertEqual(body['consistency'], 'bounded_non_atomic')
        self.assertNotIn('notes', body['results'][0]['task'])
        self.assertNotIn('parent_context', body['results'][0])
        self.assertNotIn('membership', body['results'][0])
        self.assertEqual(self.note_reads, 0)
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.requests[0]['include_notes'])

    def test_membership_projection_on_found_and_trashed_ids(self):
        application = {'application': 'present', 'logbook': 'not_observed', 'trash': 'not_observed'}
        trash = {'application': 'not_observed', 'logbook': 'not_observed', 'trash': 'present'}
        self.override = {'ok': True, 'results': [
            {**found(), 'membership': application}, {**missing(), 'membership': trash},
        ]}
        body, failed = self.call(ids=['task-a', 'missing'], include_membership=True)
        self.assertFalse(failed)
        self.assertTrue(self.requests[0]['include_membership'])
        self.assertEqual([entry['membership'] for entry in body['results']], [application, trash])
        self.assertEqual(body['results'][1]['error']['code'], 'NOT_FOUND')
        self.assertIn('observed in Trash', body['results'][1]['error']['message'])
        self.assertNotIn('task', body['results'][1])
        body, failed = self.call(ids=['task-a', 'missing'])
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.override['results'][1]['membership'] = {**trash, 'trash': 'deleted'}
        body, failed = self.call(ids=['task-a', 'missing'], include_membership=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_twenty_five_ids_use_one_bounded_invocation_in_input_order(self):
        ids = [f'task-{i:02}' for i in reversed(range(25))]
        body, failed = self.call(ids=ids)
        self.assertFalse(failed)
        self.assertEqual([r['id'] for r in body['results']], ids)
        self.assertEqual([r['task']['id'] for r in body['results']], ids)
        self.assertEqual(body['found_count'], 25)
        self.assertEqual(len(self.requests), 1)

    def test_invalid_inputs_rejected_before_backend(self):
        invalid = [{'ids': []}, {'ids': ['a'] * 2}, {'ids': [f'a{i}' for i in range(26)]},
                   {'ids': 'task-a'}, {'ids': [None]}, {'ids': [1]}, {'ids': ['title with spaces']},
                   {'ids': ['a\n']}, {'ids': ['a' * 129]}, {'ids': ['雪']}, {'ids': ['']},
                   {'ids': ['a'], 'extra': True}, {'ids': ['a'], 'script': 'get notes'},
                   {'ids': ['a'], 'include_notes': 0}, {'ids': ['a'], 'include_notes': 'false'},
                   {'ids': ['a'], 'include_parent': None}, {'ids': ['a'], 'include_parent': 1}, {}]
        for args in invalid:
            with self.subTest(keys=list(args)):
                body, failed = self.call(**args)
                self.assertTrue(failed)
                self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.assertEqual(self.requests, [])

    def test_service_adapter_and_transport_validate_independently(self):
        for args in ([[]], [['a', 'a']], [['a' * 129]]):
            for method in (self.service.get_tasks, self.adapter.get_tasks):
                with self.assertRaises(BridgeError):
                    method(*args)
        for payload in ({'ids': []}, {'ids': ['a'], 'raw_properties': ['notes']},
                        {'ids': ['a'], 'include_notes': 1}, {'ids': ['a'], 'include_parent': 'true'}):
            with self.assertRaises(BridgeError):
                self.transport.call('get_tasks', payload)
        self.assertEqual(self.requests, [])

    def test_maximum_length_ids_fit_request_budget(self):
        ids = [f'{i:03}' + 'a' * 125 for i in range(25)]
        body, failed = self.call(ids=ids)
        self.assertFalse(failed)
        self.assertEqual(body['found_count'], 25)

    def test_mixed_found_missing_wrong_kind_keep_all_outcomes(self):
        ids = ['task-b', 'missing', 'project-a', 'task-a']
        body, failed = self.call(ids=ids)
        self.assertFalse(failed)
        self.assertEqual([r['id'] for r in body['results']], ids)
        self.assertEqual([r['outcome'] for r in body['results']],
                         ['found', 'not_found', 'unsupported_kind', 'found'])
        self.assertEqual(body['found_count'], 2)
        self.assertEqual(body['results'][1]['error']['code'], 'NOT_FOUND')
        self.assertEqual(body['results'][2]['error']['code'], 'ITEM_KIND_UNSUPPORTED')

    def test_explicit_notes_and_parents_match_requested_projections(self):
        body, failed = self.call(ids=['task-a', 'task-b'], include_notes=True, include_parent=True)
        self.assertFalse(failed)
        self.assertEqual(self.note_reads, 2)
        for entry in body['results']:
            self.assertEqual(entry['task']['notes'], 'Synthetic\n雪 🐢')
            self.assertEqual(entry['parent_context'], {'project_id': 'project-a', 'area_id': None})

    def test_empty_notes_distinct_from_unfetched_and_failed_notes(self):
        self.override = {'ok': True, 'results': [found(notes=True, text='')]}
        body, failed = self.call(ids=['task-a'], include_notes=True)
        self.assertFalse(failed)
        self.assertEqual(body['results'][0]['task']['notes'], '')
        self.override['results'][0]['row'][2] = None
        body, failed = self.call(ids=['task-a'], include_notes=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
        self.override = {'ok': True, 'results': [found()]}
        body, failed = self.call(ids=['task-a'], include_notes=True)
        self.assertTrue(failed)

    def test_unrequested_full_row_and_parent_are_rejected(self):
        for entry in (found(notes=True), found(parent=True)):
            self.override = {'ok': True, 'results': [entry]}
            body, failed = self.call(ids=['task-a'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
            self.assertNotIn('results', body)

    def test_parent_absence_direct_area_and_conflict(self):
        for parent in ({'project_id': None, 'area_id': None},
                       {'project_id': None, 'area_id': 'area-a'},
                       {'project_id': 'project-a', 'area_id': None}):
            entry = found(parent=True)
            entry['parent_context'] = parent
            self.override = {'ok': True, 'results': [entry]}
            body, failed = self.call(ids=['task-a'], include_parent=True)
            self.assertFalse(failed)
            self.assertEqual(body['results'][0]['parent_context'], parent)
        self.override['results'][0]['parent_context']['area_id'] = 'area-a'
        body, failed = self.call(ids=['task-a'], include_parent=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_exact_identity_and_envelope_fail_closed(self):
        bad = []
        entry = found(); entry['row'][0] = 'different'; bad.append([entry])
        entry = found(); entry['id'] = 'different'; bad.append([entry])
        entry = found(); entry['kind'] = 'project'; bad.append([entry])
        entry = found(); entry['row'][0] = 'TASK-A'; bad.append([entry])
        bad.extend(([], [found(), found()], [missing('other')], [found('other')]))
        for rows in bad:
            self.override = {'ok': True, 'results': rows}
            body, failed = self.call(ids=['task-a'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
            self.assertNotIn('results', body)

    def test_reordered_underlying_results_rejected(self):
        self.override = {'ok': True, 'results': [found('task-b'), found('task-a')]}
        self.assertTrue(self.call(ids=['task-a', 'task-b'])[1])

    def test_incomplete_or_ambiguous_item_errors_reject_whole_batch(self):
        for bad in ({'id': 'missing', 'outcome': 'not_found', 'error_code': 'TIMEOUT'},
                    {'id': 'missing', 'outcome': 'error', 'error_code': 'NOT_FOUND'},
                    {'id': 'missing', 'outcome': 'not_found', 'error_code': 'NOT_FOUND', 'row': []}):
            self.override = {'ok': True, 'results': [found(), bad]}
            body, failed = self.call(ids=['task-a', 'missing'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_application_and_identity_failures_discard_any_prior_results(self):
        for number, code in ((-1743, 'PERMISSION_DENIED'), (-600, 'APP_UNAVAILABLE'),
                             (-1712, 'TIMEOUT'), (-1728, 'PROPERTY_UNAVAILABLE'),
                             (-1708, 'UNSUPPORTED_INTERFACE'), (7105, 'INVALID_RESPONSE'),
                             (7106, 'TASK_LOOKUP_AMBIGUOUS'), (7112, 'IDENTITY_CONFLICT'),
                             (7114, 'COLLECTION_CHANGED'), (7113, 'BATCH_LIMIT')):
            self.override = {'ok': False, 'error_number': number, 'results': [found()]}
            body, failed = self.call(ids=['task-a', 'missing'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], code)
            self.assertNotIn('results', body)
            self.assertNotIn('PRIVATE_SYNTHETIC', json.dumps(body))

    def test_subprocess_timeout_is_sanitized_and_never_retried(self):
        self.runner.side_effect = subprocess.TimeoutExpired('PRIVATE_SYNTHETIC', 20)
        body, failed = self.call(ids=['task-a'])
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'TIMEOUT')
        self.assertEqual(self.runner.call_count, 1)
        self.assertNotIn('PRIVATE_SYNTHETIC', json.dumps(body))

    def test_malformed_transport_is_sanitized(self):
        for raw in (b'PRIVATE_SYNTHETIC', b'[]', b'{"ok":1}', b'\xff'):
            self.runner.return_value = subprocess.CompletedProcess([], 0, raw, b'PRIVATE_SYNTHETIC')
            self.runner.side_effect = None
            body, failed = self.call(ids=['task-a'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
            self.assertNotIn('PRIVATE_SYNTHETIC', json.dumps(body))

    def test_per_task_notes_bound_has_no_truncation(self):
        for length, expected in ((20000, False), (20001, True)):
            self.override = {'ok': True, 'results': [found(notes=True, text='x' * length)]}
            body, failed = self.call(ids=['task-a'], include_notes=True)
            self.assertEqual(failed, expected)
            if failed:
                self.assertEqual(body['error']['code'], 'BATCH_LIMIT')
            else:
                self.assertEqual(len(body['results'][0]['task']['notes']), length)

    def test_aggregate_utf8_notes_budget_rejects_many_large_notes(self):
        ids = [f'task-{i}' for i in range(10)]
        self.override = {'ok': True, 'results': [found(id, notes=True, text='雪' * 20000) for id in ids]}
        body, failed = self.call(ids=ids, include_notes=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'BATCH_LIMIT')
        self.assertNotIn('雪', json.dumps(body, ensure_ascii=False))

    def test_aggregate_response_budget_rejects_escaped_content(self):
        ids = [f'task-{i}' for i in range(25)]
        entries = [found(id, notes=True, text='\x01' * 16000) for id in ids]
        with self.assertRaises(BridgeError) as caught:
            checked_response({'ok': True, 'results': entries}, request_value(ids, True))
        self.assertEqual(caught.exception.code, 'BATCH_LIMIT')

    def test_transport_byte_budget_does_not_increase_global_limit(self):
        self.runner.side_effect = None
        self.runner.return_value = subprocess.CompletedProcess([], 0, b' ' * (MAX_BYTES + 1), b'')
        body, failed = self.call(ids=['task-a'])
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'BATCH_LIMIT')

    def test_aggregate_notes_exact_utf8_boundary(self):
        ids = [f'task-{i}' for i in range(25)]
        texts = ['x' * 20000 for _ in ids]
        texts[0] = 'é' * 20000
        extra = NOTES_SEARCH_BYTES - 520000
        texts[1] = 'é' * extra + 'x' * (20000 - extra)
        entries = [found(id, notes=True, text=text) for id, text in zip(ids, texts)]
        response = {'ok': True, 'results': entries}
        self.assertEqual(sum(len(text.encode()) for text in texts), NOTES_SEARCH_BYTES)
        body = checked_response(response, request_value(ids, True))
        self.assertEqual(body['found_count'], 25)
        entries[1]['row'][2] = 'é' + texts[1][:-1]
        with self.assertRaises(BridgeError) as caught:
            checked_response(response, request_value(ids, True))
        self.assertEqual(caught.exception.code, 'BATCH_LIMIT')

    def test_per_record_encoded_budget_has_no_truncation(self):
        self.override = {'ok': True, 'results': [found(notes=True, text='🐢' * 20000)]}
        body, failed = self.call(ids=['task-a'], include_notes=True)
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'BATCH_LIMIT')
        self.assertNotIn('results', body)

    def test_mcp_result_budget_includes_text_and_structured_copies(self):
        import anyio
        from mcp import types
        from things3_everywhere.batch import RESULT_BYTES
        from things3_everywhere.server import build_server
        ids = [f'task-{i}' for i in range(25)]
        body = checked_response({'ok': True, 'results': [found(id, notes=True, text='\x01' * 13000) for id in ids]},
                                request_value(ids, True))
        result = types.CallToolResult(content=[types.TextContent(type='text', text=json.dumps(body, ensure_ascii=True))],
                                      structuredContent=body, isError=False)
        self.assertGreater(len(result.model_dump_json(by_alias=True, exclude_none=True).encode()), RESULT_BYTES)
        service = Mock()
        service.get_tasks.return_value = body
        server = build_server(service)
        request = types.CallToolRequest(params=types.CallToolRequestParams(
            name='things_get_tasks', arguments={'ids': ids, 'include_notes': True}))
        result = anyio.run(server.request_handlers[types.CallToolRequest], request).root
        self.assertTrue(result.isError)
        self.assertEqual(result.structuredContent['error']['code'], 'BATCH_LIMIT')
        self.assertNotIn('results', result.structuredContent)
        self.assertEqual(json.loads(result.content[0].text), result.structuredContent)

    def test_invalid_record_fields_fail_closed(self):
        for index, value in ((1, None), (2, 'unknown'), (3, [None]), (4, 'invalid-date')):
            entry = found(); entry['row'][index] = value
            self.override = {'ok': True, 'results': [entry]}
            body, failed = self.call(ids=['task-a'])
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_no_mutation_or_search_dispatch_even_with_write_policy_enabled(self):
        self.service.policy = WritePolicy(True)
        self.service.get_tasks(['task-a', 'missing', 'project-a'])
        self.assertEqual([r['operation'] for r in self.requests], ['get_tasks'])

    def test_capabilities_and_singular_defaults_are_independent(self):
        definitions = {d['name']: d for d in TOOL_DEFINITIONS}
        self.assertEqual(len(definitions), 34)
        self.assertTrue(definitions['things_get_tasks']['annotations']['readOnlyHint'])
        self.assertFalse(definitions['things_get_tasks']['inputSchema']['properties']['include_notes']['default'])
        self.assertTrue(definitions['things_get_task']['inputSchema']['properties']['include_notes']['default'])
        desc = operation_capabilities(WritePolicy(False))['operations']['read.tasks']
        self.assertEqual(desc['authorization'], 'read_only')
        self.assertEqual(desc['constraints']['max_tasks'], 25)
        self.assertEqual(desc['constraints']['consistency'], 'bounded_non_atomic')
        self.assertEqual(desc['execution_blockers'], [])

    def test_cli_summary_omits_all_task_ids_notes_and_parent_ids(self):
        from things3_everywhere.cli import summarize
        body = self.service.get_tasks(['task-a', 'missing', 'project-a'], include_notes=True, include_parent=True)
        self.assertEqual(summarize(body), {'requested_count': 3, 'found_count': 1, 'consistency': 'bounded_non_atomic'})

    def test_synthetic_sdk_batch_check_is_counts_only_and_never_mutates(self):
        import os
        result = subprocess.run([sys.executable, 'scripts/check_batch.py', '--fake'], capture_output=True,
                                text=True, timeout=30,
                                env={**os.environ, 'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['checks']['maximum_batch']['requested'], 25)
        for private in ('synthetic-a', 'Original notes', 'PRIVATE_LOG_SENTINEL', 'project-a', 'Duplicate title'):
            self.assertNotIn(private, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')


@unittest.skipUnless(sys.platform == 'darwin', 'Requires AppleScript and Foundation')
class NativeBatchTests(unittest.TestCase):
    def native(self, body):
        source = SCRIPT.read_text()
        projected = handler(source, 'projectedTaskRow').replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        replacements = {'id of t': 'item 1 of t', 'name of t': 'item 2 of t',
                        'notes of t': 'my observedNotes(t)', 'status of t': 'item 4 of t',
                        'name of tags of t': 'item 5 of t', 'my dateText(due date of t)': 'item 6 of t'}
        for old in sorted(replacements, key=len, reverse=True):
            projected = projected.replace(old, replacements[old])
        parent = handler(source, 'taskParent').replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        parent = parent.replace('my nullableID(project of t)', 'item 7 of t').replace('my nullableID(area of t)', 'item 8 of t')
        batch = '\n'.join(handler(source, name) for name in (
            'requireHandoffKind', 'requireHandoffMembership', 'checkedBatchRow',
            'batchTaskEntry', 'batchTasks', 'activationRequested', 'dateTimeText'))
        batch = batch.replace(
            'tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of targetTask',
            'set observedActivation to my recordedActivation(targetTask)').replace(
            'tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of item candidateIndex of matchedTasks',
            'set observedActivation to my recordedActivation(item candidateIndex of matchedTasks)')
        script = '''use framework "Foundation"
use scripting additions
property activationReads : 0
property noteReads : 0
property taskRows : {}
property failNotes : false
property lookupError : 0
on recordedActivation(t)
    set activationReads to activationReads + 1
    return item 9 of t
end recordedActivation
on observedNotes(t)
    set noteReads to noteReads + 1
    if failNotes then error number -1728
    return item 3 of t
end observedNotes
on batchTaskMatches(targetID)
    if targetID is "missing" then error number 7118
    if targetID is "project-a" then error number 7104
    if lookupError is not 0 then error number lookupError
    if targetID starts with "many-" then
        copy item 1 of taskRows to matched
        set item 1 of matched to targetID
        return {matched}
    end if
    return taskRows
end batchTaskMatches
''' + projected + '\n' + parent + '\n' + batch + '''
on run
    set n to current application's NSNull's |null|()
    set fixture to {"task-a", "Synthetic", "Synthetic\n雪 🐢", "open", {"Tag"}, n, "project-a", n}
    set taskRows to {fixture}
''' + body + '\nend run'
        self.assertNotIn('tell application', script)
        self.assertNotIn('notes of', script)
        process = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stdout.strip(), 'PASS')

    def test_batch_notes_expression_counts_and_parent_notes_never_read(self):
        self.native('''
    repeat with requested in {false, true}
        set noteReads to 0
        set request to current application's NSMutableDictionary's dictionary()
        request's setObject:{"task-a"} forKey:"ids"
        request's setObject:(contents of requested) forKey:"include_notes"
        request's setObject:true forKey:"include_parent"
        set rows to my batchTasks(request)
        if (contents of requested) then
            if noteReads is not 1 then error "wrong explicit notes count"
        else
            if noteReads is not 0 then error "unrequested notes accessed"
        end if
        set entry to rows's objectAtIndex:0
        set observedParent to entry's objectForKey:"parent_context"
        if (observedParent's objectForKey:"project_id") as text is not "project-a" then error "wrong parent"
        if (observedParent's objectForKey:"area_id") is not n then error "inherited area returned"
    end repeat
    return "PASS"
''')

    def test_failing_notes_property_never_accessed_when_excluded(self):
        self.native('''
    set failNotes to true
    set result to my batchTaskEntry("task-a", false, false, 524288, false)
    if noteReads is not 0 then error "excluded failing notes accessed"
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", true, false, 524288, false)
    on error number code
        set observed to code
    end try
    if observed is not -1728 then error "notes failure hidden"
    return "PASS"
''')

    def test_item_errors_preserve_order_while_systemic_errors_abort(self):
        self.native('''
    set request to current application's NSMutableDictionary's dictionary()
    request's setObject:{"missing", "task-a", "project-a"} forKey:"ids"
    request's setObject:false forKey:"include_notes"
    request's setObject:false forKey:"include_parent"
    set rows to my batchTasks(request)
    if (rows's |count|() as integer) is not 3 then error "dropped entry"
    repeat with i from 0 to 2
        set entry to rows's objectAtIndex:i
        if (entry's objectForKey:"outcome") as text is not item (i + 1) of {"not_found", "found", "unsupported_kind"} then error "wrong outcome"
    end repeat
    repeat with injected in {-1743, -600, -1712, -1728, 7105, 7106, 7114}
        set lookupError to contents of injected
        set observed to 0
        try
            set rows to my batchTasks(request)
        on error number code
            set observed to code
        end try
        if observed is not lookupError then error "systemic error swallowed"
    end repeat
    return "PASS"
''')

    def test_duplicate_projected_records_rejected_before_notes_access(self):
        self.native('''
    set taskRows to {fixture, fixture}
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", false, true, 524288, false)
    on error number code
        set observed to code
    end try
    if observed is not 7106 or noteReads is not 0 then error "duplicate ambiguity accepted"
    return "PASS"
''')

    def test_full_active_logbook_duplicate_equality_and_conflicts(self):
        self.native('''
    repeat with variation in {"same", "notes", "parent", "status"}
        copy fixture to other
        if (contents of variation) is "notes" then set item 3 of other to "Changed"
        if (contents of variation) is "parent" then set item 7 of other to "project-b"
        if (contents of variation) is "status" then set item 4 of other to "completed"
        set taskRows to {fixture, other}
        set observed to 0
        set noteReads to 0
        try
            set result to my batchTaskEntry("task-a", true, true, 524288, false)
        on error number code
            set observed to code
        end try
        if noteReads is not 2 then error "duplicate notes not compared"
        if (contents of variation) is "same" then
            if observed is not 0 then error "equal duplicate rejected"
        else
            if observed is not 7106 then error "conflict accepted"
        end if
    end repeat
    return "PASS"
''')

    def test_wrong_returned_identity_and_changed_read_fail_closed(self):
        self.native('''
    set item 1 of fixture to "task-b"
    set taskRows to {fixture}
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", false, false, 524288, false)
    on error number code
        set observed to code
    end try
    if observed is not 7105 then error "wrong exact identity accepted"
    return "PASS"
''')

    def test_native_aggregate_notes_budget_including_duplicate_reads(self):
        self.native('''
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", true, false, 1, false)
    on error number code
        set observed to code
    end try
    if observed is not 7113 then error "notes budget ignored"
    return "PASS"
''')

    def test_native_twenty_five_records_notes_projection(self):
        self.native('''
    set ids to current application's NSMutableArray's array()
    repeat with i from 1 to 25
        ids's addObject:("many-" & (i as text))
    end repeat
    repeat with requested in {false, true}
        set noteReads to 0
        set request to current application's NSMutableDictionary's dictionary()
        request's setObject:ids forKey:"ids"
        request's setObject:(contents of requested) forKey:"include_notes"
        request's setObject:false forKey:"include_parent"
        set rows to my batchTasks(request)
        if (rows's |count|() as integer) is not 25 then error "incomplete maximum batch"
        if (contents of requested) then
            if noteReads is not 25 then error "incorrect notes read count"
        else
            if noteReads is not 0 then error "excluded notes accessed"
        end if
    end repeat
    return "PASS"
''')

    def test_native_note_limit_rejects_oversize_before_return(self):
        self.native('''
    set longNotes to (current application's NSString's stringWithString:"x")'s stringByPaddingToLength:20001 withString:"x" startingAtIndex:0
    set item 3 of fixture to longNotes as text
    set taskRows to {fixture}
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", true, false, 524288, false)
    on error number code
        set observed to code
    end try
    if observed is not 7113 then error "oversized notes accepted"
    return "PASS"
''')

    def test_documented_classes_and_typed_membership_guards(self):
        self.native('''
    my requireHandoffKind(«class tstk», 1)
    my requireHandoffKind(«class tslt», 1)
    my requireHandoffMembership(1, 0, false)
    my requireHandoffMembership(0, 1, false)
    my requireHandoffMembership(1, 1, false)
    repeat with spec in {{0, 0, false, 7104}, {1, 0, true, 7104}, {2, 0, false, 7106}, {0, 2, false, 7106}}
        set observed to 0
        try
            my requireHandoffMembership(item 1 of spec, item 2 of spec, item 3 of spec)
        on error number code
            set observed to code
        end try
        if observed is not item 4 of spec then error "membership guard changed"
    end repeat
    set observed to 0
    try
        my requireHandoffKind(«class tspt», 1)
    on error number code
        set observed to code
    end try
    if observed is not 7104 then error "project class accepted"
    return "PASS"
''')

    def test_production_lookup_reuses_typed_guard_and_excludes_projects(self):
        source = SCRIPT.read_text()
        lookup = handler(source, 'batchTaskMatches')
        self.assertIn('exists project id targetID', lookup)
        self.assertIn('exists area id targetID', lookup)
        self.assertIn('my handoffTasks(targetID, true)', lookup)
        guard = handler(source, 'handoffTasks')
        for expression in ('to dos whose id is targetID', 'tell list "Logbook"',
                           'my requireHandoffMembership', 'my requireHandoffKind'):
            self.assertIn(expression, guard)
        self.assertNotIn('name contains', lookup)

    def test_native_batch_activation_notes_and_parent_are_independent(self):
        self.native('''
    set end of fixture to current date
    set taskRows to {fixture}
    set result to my batchTaskEntry("task-a", false, true, 524288, true)
    set entry to item 1 of result
    if activationReads is not 1 or noteReads is not 0 then error "wrong projection reads"
    set row to (entry's objectForKey:"row") as list
    if (count of row) is not 6 then error "activation missing"
    if (entry's objectForKey:"parent_context") is missing value then error "parent missing"
    set result to my batchTaskEntry("task-a", true, false, 524288, false)
    if activationReads is not 1 or noteReads is not 1 then error "unrequested activation read"
    return "PASS"
''')

    def test_native_duplicate_activation_conflict_is_rejected(self):
        self.native('''
    set end of fixture to current date
    copy fixture to other
    set item 9 of other to (item 9 of fixture) + 1
    set taskRows to {fixture, other}
    set observed to 0
    try
        set result to my batchTaskEntry("task-a", true, false, 524288, true)
    on error number code
        set observed to code
    end try
    if observed is not 7106 then error "different activation dates accepted"
    if activationReads is not 2 then error "wrong activation count"
    return "PASS"
''')


if __name__ == '__main__':
    unittest.main()
