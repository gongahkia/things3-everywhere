"""Production batch/singular/verifier/callback paths with synthetic native and URL I/O."""
from hashlib import sha256
import json
import subprocess
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere import batch_creation as bc
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.url_creation import LoopbackCallbacks, ProjectURLTransport
from test_project_creation import ReadTransport, URLRuntime, PROJECT, AREA, INBOX


def tasks(count=3, destination=PROJECT):
    return [{'fields': {'title': f'Synthetic batch task {i}'}, 'destination': dict(destination)} for i in range(count)]


class BatchReads(ReadTransport):
    def __init__(self):
        super().__init__()
        self.events = []
        self.dispatches = 0
        self.fail_at = None
        self.failure = None

    def call(self, operation, payload):
        self.events.append(operation)
        if operation == 'create':
            self.calls.append((operation, payload))
            self.dispatches += 1
            self.accept(payload['fields'], payload['destination'])
            self.row[0] = f'created-{self.dispatches}'
            return {'id': self.row[0]}
        return super().call(operation, payload)

    def accept(self, fields, destination):
        self.row = [f'created-{self.dispatches}', fields['title'], fields.get('notes', ''),
                    'open', fields.get('tags', []), fields.get('deadline')]
        self.placement = {'project_id': destination['id'] if destination['kind'] == 'project' else None,
                          'area_id': None, 'inbox': destination == INBOX, 'inbox_matches': int(destination == INBOX),
                          'project_matches': int(destination['kind'] == 'project')}
        if self.dispatches == self.fail_at and self.failure:
            self.failure(self)


class BatchCreationTests(unittest.TestCase):
    def setUp(self):
        self.socket_guard = patch('socket.socket', side_effect=AssertionError('Real socket forbidden'))
        self.socket_guard.start()
        self.addCleanup(self.socket_guard.stop)
        self.process_guard = patch('subprocess.run', side_effect=AssertionError('Real process forbidden'))
        self.reads, self.url = BatchReads(), URLRuntime()
        self.policy = WritePolicy(True)
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=self.reads)
        self.backend_check = patch.object(self.adapter, 'check_creation_backend')
        self.backend_check.start()
        self.addCleanup(self.backend_check.stop)
        def send(command, **kwargs):
            self.reads.events.append('url_dispatch')
            self.reads.dispatches += 1
            values = parse_qs(urlsplit(json.loads(kwargs['input'])['url']).query, keep_blank_values=True)
            fields = {'title': values['title'][0]}
            for key in ('notes', 'deadline'):
                if key in values:
                    fields[key] = values[key][0]
            if 'tags' in values:
                fields['tags'] = values['tags'][0].split(',') if values['tags'][0] else []
            self.reads.accept(fields, {'kind': 'project', 'id': values['list-id'][0]})
            self.url.ids = self.reads.row[0]
            return self.url.run(command, **kwargs)
        self.adapter.url_transport = ProjectURLTransport(self.policy,
            validate_destination=self.adapter.prepare_creation, run=send, clock=self.url.clock,
            receiver_factory=lambda **kwargs: LoopbackCallbacks(server_factory=self.url.server, **kwargs))
        self.service = ThingsService(self.adapter, self.policy)
        self.process_guard.start()
        self.addCleanup(self.process_guard.stop)

    def create(self, request=None, execution='execute'):
        return self.service.create_tasks(tasks() if request is None else request, execution)

    def no_dispatch(self):
        self.assertEqual(self.reads.dispatches, 0)
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_one_task_preview_default(self):
        result = self.service.create_tasks(tasks(1))
        self.assertEqual(result['outcome'], 'preview')
        self.assertEqual(result['requested_count'], 1)
        self.assertFalse(result['mutated'])
        self.assertEqual(result['items'][0]['normalized_request'], tasks(1)[0])
        self.assertEqual(result['items'][0]['expected_properties'],
                         {'title': 'Synthetic batch task 0', 'notes': '', 'tags': [], 'deadline': None, 'status': 'open'})
        self.no_dispatch()

    def test_all_seventeen_tranche24b_definitions_preserved_exactly(self):
        definitions = [t for t in TOOL_DEFINITIONS if t['name'] not in {'things_create_tasks', 'things_create_project'}]
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        self.assertEqual(len(definitions), 17)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         '44ff73af84f345922900a9c655a0c51ef4d544bd6b881054806c45b7c7b1fa9d')

    def test_duplicate_returned_identity_stops_with_both_receipts(self):
        original = self.reads.accept
        def accept(*args):
            original(*args)
            self.reads.row[0] = 'same-id'
        self.reads.accept = accept
        result = self.create(); self.assert_stopped(result, 2)
        self.assertEqual(result['items'][0]['receipt']['id'], 'same-id')
        self.assertEqual(result['items'][1]['receipt']['id'], 'same-id')
        self.assertEqual(result['items'][1]['error']['code'], 'DUPLICATE_CREATED_ID')

    def test_keyboard_interrupt_keeps_prior_receipts_and_stops(self):
        original = self.service.create_task
        def create(*args, **kwargs):
            if kwargs.get('execution') == 'execute' and self.reads.dispatches == 1:
                raise KeyboardInterrupt()
            return original(*args, **kwargs)
        self.service.create_task = create
        result = self.create()
        self.assertEqual([i['outcome'] for i in result['items']], ['verified', 'unknown', 'not_attempted'])
        self.assertEqual(result['items'][0]['receipt']['id'], 'created-1')

    def test_five_task_mixed_preview_routes_and_destinations(self):
        request = tasks(5)
        request[1]['destination'] = INBOX
        request[2].pop('destination')
        result = self.create(request, 'preview')
        self.assertEqual([i['creation_backend'] for i in result['items']],
                         ['things_url', 'applescript', 'applescript', 'things_url', 'things_url'])
        self.assertEqual([i['destination']['id'] for i in result['items']],
                         [PROJECT['id'], 'Inbox', 'Inbox', PROJECT['id'], PROJECT['id']])
        self.assertEqual([i['index'] for i in result['items']], list(range(5)))
        self.assertIn('non-atomic', result['semantics'])
        self.assertIn('Separate explicit approval', result['authorization'])
        self.no_dispatch()

    def test_zero_tasks_rejected(self):
        with self.assertRaises(BridgeError): self.create([])
        self.no_dispatch()

    def test_six_tasks_rejected(self):
        with self.assertRaises(BridgeError): self.create(tasks(6))
        self.no_dispatch()

    def test_malformed_entries_have_item_reasons(self):
        for raw in (None, [], {}, {'fields': 'raw'}, {'fields': {'title': 'T'}, 'url': 'things:///add'},
                    {'fields': {'title': 'T'}, 'execution': 'execute'},
                    {'fields': {'title': 'T'}, 'destination': None}):
            with self.subTest(raw=raw):
                result = self.create([raw, tasks(1)[0]])
                self.assertEqual(result['outcome'], 'rejected_before_dispatch')
                self.assertEqual(result['items'][0]['outcome'], 'rejected_before_dispatch')
                self.assertEqual(result['items'][1]['outcome'], 'not_attempted')
        self.no_dispatch()

    def test_invalid_field_prevents_all_dispatch(self):
        request = tasks(); request[1]['fields']['recurrence'] = 'daily'
        result = self.create(request)
        self.assertEqual(result['items'][1]['error']['code'], 'UNSUPPORTED_FIELD')
        self.no_dispatch()

    def test_invalid_destination_prevents_all_dispatch(self):
        request = tasks(); request[1]['destination'] = {'kind': 'builtin', 'id': 'Today'}
        self.assertEqual(self.create(request)['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_duplicate_titles_reject_both_indices(self):
        request = tasks(); request[2]['fields']['title'] = request[0]['fields']['title']
        result = self.create(request)
        self.assertEqual([i.get('error', {}).get('code') for i in result['items']],
                         ['DUPLICATE_TITLE', None, 'DUPLICATE_TITLE'])
        self.no_dispatch()

    def test_duplicate_titles_use_exact_unicode_comparison(self):
        request = tasks(2); request[0]['fields']['title'] = 'T'; request[1]['fields']['title'] = 't'
        self.assertEqual(self.create(request, 'preview')['outcome'], 'preview')

    def test_unknown_tags_reject_entire_batch(self):
        request = tasks(); request[2]['fields']['tags'] = ['Missing']
        result = self.create(request)
        self.assertEqual(result['items'][2]['error']['code'], 'UNKNOWN_TAG')
        self.no_dispatch()

    def test_backend_unavailable_rejects_before_dispatch(self):
        self.adapter.check_creation_backend.side_effect = BridgeError('SCRIPT_UNAVAILABLE', 'Synthetic unavailable')
        self.assertEqual(self.create()['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_destination_ineligible_rejects_before_dispatch(self):
        self.reads.status = 'completed'
        self.assertEqual(self.create()['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_inbox_20000_project_10000_notes_limits(self):
        for destination, maximum in ((INBOX, 20000), (PROJECT, 10000)):
            request = tasks(1, destination); request[0]['fields']['notes'] = 'x' * maximum
            self.assertEqual(self.create(request, 'preview')['outcome'], 'preview')
            request[0]['fields']['notes'] += 'x'
            self.assertEqual(self.create(request)['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_when_is_preview_only_and_blocks_whole_batch(self):
        for when in ('today', '2032-02-29'):
            request = tasks(); request[1]['fields']['when'] = when
            preview = self.create(request, 'preview')
            self.assertIn('SCHEDULING_UNVERIFIED', preview['items'][1]['execution_blockers'])
            self.assertEqual(self.create(request)['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_unsupported_scheduling_rejected(self):
        for when in ('tomorrow', None, True, '2031-02-29', 'today@9:00'):
            request = tasks(); request[1]['fields']['when'] = when
            self.assertEqual(self.create(request)['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_area_batch_blocked_but_single_preview_unchanged(self):
        request = tasks(1, AREA)
        result = self.create(request, 'preview')
        self.assertIn('BATCH_AREA_UNVERIFIED', result['execution_blockers'])
        self.assertFalse(result['items'][0]['supported_for_execution'])
        self.assertEqual(self.create(request)['outcome'], 'rejected_before_dispatch')
        self.assertNotIn('BATCH_AREA_UNVERIFIED', self.service.create_task(**request[0])['execution_blockers'])
        self.no_dispatch()

    def test_write_disabled_returns_item_blockers(self):
        self.service.policy = WritePolicy()
        preview = self.create(execution='preview')
        self.assertEqual(preview['execution_blockers'], ['READ_ONLY'])
        self.assertEqual(self.create()['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_all_items_verified_with_unique_receipts(self):
        result = self.create(tasks(5))
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['verified_count'], 5)
        self.assertEqual(result['attempted_count'], 5)
        self.assertEqual([i['receipt']['id'] for i in result['items']], [f'created-{i}' for i in range(1, 6)])
        self.assertTrue(all(i['receipt']['destination_verified'] and i['receipt']['content_verified'] for i in result['items']))
        self.assertEqual(len(self.url.sends), 5)

    def test_each_dispatch_waits_for_previous_exact_id_verification(self):
        self.create()
        events = [e for e in self.reads.events if e in ('url_dispatch', 'inspect_creation')]
        self.assertEqual(events, ['url_dispatch', 'inspect_creation'] * 3)
        first = self.reads.events.index('url_dispatch')
        self.assertGreaterEqual(self.reads.events[:first].count('prepare_creation'), 3)

    def test_mixed_inbox_project_execution_preserves_content(self):
        request = tasks(); request[1]['destination'] = INBOX
        request[0]['fields'].update(notes='Exact 雪\nline', tags=['Existing'], deadline='2032-02-29')
        result = self.create(request)
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(len(self.url.sends), 2)
        self.assertEqual(self.reads.events.count('create'), 1)
        self.assertEqual(result['items'][0]['receipt']['task']['notes'], 'Exact 雪\nline')
        self.assertEqual(result['items'][0]['receipt']['task']['tags'], ['Existing'])
        self.assertEqual(result['items'][0]['receipt']['task']['deadline'], '2032-02-29')

    def fail_content(self, at):
        self.reads.fail_at = at
        self.reads.failure = lambda reads: reads.row.__setitem__(1, 'Wrong title')
        return self.create()

    def assert_stopped(self, result, at, outcome='accepted_unverified'):
        self.assertEqual(result['outcome'], 'stopped')
        self.assertEqual([i['outcome'] for i in result['items']],
                         ['verified'] * (at - 1) + [outcome] + ['not_attempted'] * (3 - at))
        self.assertEqual(result['verified_count'], at - 1)
        self.assertEqual(self.reads.dispatches, at)
        self.assertFalse(result['retry_safe'])
        self.assertIsNone(result['mutated'])
        self.assertNotIn('delete', self.reads.events)
        self.assertNotIn('update', self.reads.events)

    def test_first_item_fails(self): self.assert_stopped(self.fail_content(1), 1)
    def test_middle_item_fails(self): self.assert_stopped(self.fail_content(2), 2)
    def test_last_item_fails(self): self.assert_stopped(self.fail_content(3), 3)

    def test_wrong_project_placement_retains_recovery_id(self):
        self.reads.fail_at = 2
        self.reads.failure = lambda reads: reads.placement.update(project_id='other-project')
        result = self.create(); self.assert_stopped(result, 2)
        error = result['items'][1]['receipt']['error']
        self.assertEqual(error['id'], 'created-2')
        self.assertTrue(error['content_verified'])
        self.assertFalse(error['destination_verified'])

    def test_unexpected_inbox_membership_stops(self):
        self.reads.fail_at = 1
        self.reads.failure = lambda reads: reads.placement.update(inbox=True, inbox_matches=1)
        self.assert_stopped(self.create(), 1)

    def test_each_content_property_is_verified(self):
        for index, value in ((1, 'Wrong'), (2, 'Wrong notes'), (3, 'completed'), (4, ['Existing']), (5, '2032-02-29')):
            with self.subTest(index=index):
                self.reads.fail_at = self.reads.dispatches + 1
                self.reads.failure = lambda reads: reads.row.__setitem__(index, value)
                result = self.create(tasks(1))
                self.assertEqual(result['items'][0]['outcome'], 'accepted_unverified')

    def test_unsupported_task_kind_stops(self):
        self.reads.kind = 'project'
        self.assert_stopped(self.create(), 1)

    def test_readback_wrong_exact_id_stops_without_title_search(self):
        original = self.reads.call
        def call(op, payload):
            result = original(op, payload)
            if op == 'inspect_creation':
                result['row'] = ['different-id', *result['row'][1:]]
            return result
        self.reads.call = call
        self.assert_stopped(self.create(), 1)
        self.assertNotIn('search', self.reads.events)

    def test_native_invalid_returned_id_stops(self):
        original = self.reads.call
        def call(op, payload):
            result = original(op, payload)
            return {'id': 'bad,id'} if op == 'create' else result
        self.reads.call = call
        result = self.create(tasks(3, INBOX))
        self.assert_stopped(result, 1)
        self.assertEqual(result['items'][0]['receipt']['error']['code'], 'WRITE_UNVERIFIED')

    def test_acknowledged_readback_unavailable(self):
        original = self.reads.call
        def call(op, payload):
            if op == 'inspect_creation': raise BridgeError('PERMISSION_DENIED', 'Synthetic unavailable')
            return original(op, payload)
        self.reads.call = call
        result = self.create(); self.assert_stopped(result, 1)
        self.assertEqual(result['items'][0]['receipt']['error']['id'], 'created-1')

    def test_callback_timeout_no_retry(self):
        self.url.event = 'timeout'
        result = self.create(); self.assert_stopped(result, 1, 'unknown')
        self.assertEqual(result['items'][0]['receipt']['error']['verification_code'], 'CALLBACK_TIMEOUT')
        self.assertEqual(len(self.url.sends), 1)

    def test_callback_invalid_stable_id_no_retry(self):
        original = self.url.run
        def send(*args, **kwargs):
            self.url.ids = 'invalid,id'
            return original(*args, **kwargs)
        self.url.run = send
        self.assert_stopped(self.create(), 1)

    def test_callback_error_and_cancel_are_unknown(self):
        for event in ('error', 'cancel'):
            self.url.event = event
            result = self.create(tasks(1))
            self.assertEqual(result['items'][0]['outcome'], 'unknown')

    def test_eligibility_rechecked_after_preflight(self):
        self.reads.change_after = 4
        result = self.create()
        self.assertEqual(result['outcome'], 'stopped')
        self.assertEqual(result['items'][0]['outcome'], 'rejected_before_dispatch')
        self.no_dispatch()

    def test_tag_disappears_after_preflight(self):
        self.reads.drop_tag_after = 4
        request = tasks()
        for item in request: item['fields']['tags'] = ['Existing']
        self.assertEqual(self.create(request)['outcome'], 'stopped')
        self.no_dispatch()

    def test_total_lifetime_stops_without_starting_next_item(self):
        now = [0]
        original = self.adapter.inspect_created_task
        def inspect(*args):
            now[0] = 800
            return original(*args)
        self.adapter.inspect_created_task = inspect
        result = bc.run(self.service, tasks(), 'execute', clock=lambda: now[0])
        self.assertEqual(result['outcome'], 'stopped')
        self.assertEqual([i['outcome'] for i in result['items']], ['verified', 'rejected_before_dispatch', 'not_attempted'])
        self.assertEqual(self.reads.dispatches, 1)

    def test_aggregate_note_bytes_rejected(self):
        request = tasks(5, INBOX)
        for item in request: item['fields']['notes'] = '雪' * 16800 + 'x' * 3200
        result = self.create(request)
        self.assertEqual(result['outcome'], 'rejected_before_dispatch')
        self.assertEqual(result['items'][0]['error']['code'], 'CREATION_BATCH_LIMIT')
        self.no_dispatch()

    def test_request_byte_limit(self):
        request = tasks(5, INBOX)
        for item in request: item['fields']['notes'] = '\x01' * 20000
        with self.assertRaises(BridgeError) as error: self.create(request)
        self.assertEqual(error.exception.code, 'CREATION_BATCH_LIMIT')
        self.no_dispatch()

    def test_maximum_ascii_notes_preview_and_receipts_within_limits(self):
        request = tasks(5, INBOX)
        for item in request: item['fields']['notes'] = 'x' * 20000
        preview = self.create(request, 'preview')
        result = self.create(request)
        self.assertLess(bc.size(preview), bc.PREVIEW_BYTES)
        self.assertLess(bc.size(result), bc.RESPONSE_BYTES)
        self.assertTrue(all(bc.size(i['receipt']) < bc.RECEIPT_BYTES for i in result['items']))

    def test_unicode_escaping_response_and_mcp_envelope_within_bounds(self):
        from mcp.types import CallToolResult, TextContent
        request = tasks(1, INBOX)
        for item in request: item['fields']['notes'] = '🐢' * 20000
        result = self.create(request)
        self.assertEqual(result['outcome'], 'verified')
        self.assertLess(bc.size(result), bc.RESPONSE_BYTES)
        envelope = CallToolResult(content=[TextContent(type='text', text=json.dumps(result, ensure_ascii=True))],
                                  structuredContent=result, isError=False)
        self.assertLess(len(envelope.model_dump_json(by_alias=True).encode()), bc.RESULT_BYTES)

    def test_five_item_rejection_has_no_private_input_in_diagnostics(self):
        request = tasks(5)
        request[2]['fields'] = {'title': 'PRIVATE_SENTINEL', 'notes': 'PRIVATE_NOTES', 'raw_script': 'private'}
        result = self.create(request)
        self.assertNotIn('PRIVATE_SENTINEL', json.dumps(result))
        self.assertNotIn('PRIVATE_NOTES', json.dumps(result))
        self.no_dispatch()

    def test_oversize_receipt_preserves_id_and_stops(self):
        original = self.service.create_task
        def create(*args, **kwargs):
            result = original(*args, **kwargs)
            if result['outcome'] == 'verified': result['extra'] = 'x' * bc.RECEIPT_BYTES
            return result
        self.service.create_task = create
        result = self.create(); self.assert_stopped(result, 1)
        self.assertEqual(result['items'][0]['receipt']['error']['id'], 'created-1')

    def test_preview_response_limit_before_dispatch(self):
        with patch.object(bc, 'PREVIEW_BYTES', 10):
            with self.assertRaises(BridgeError): self.create()
        self.no_dispatch()

    def test_concurrent_batch_rejected_without_queue(self):
        entered, release = Event(), Event()
        original = self.adapter.prepare_creation
        def prepare(*args):
            entered.set(); release.wait(3)
            return original(*args)
        self.adapter.prepare_creation = prepare
        thread = Thread(target=lambda: self.create(execution='preview'))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            with self.assertRaises(BridgeError) as error: self.create()
            self.assertEqual(error.exception.code, 'CREATION_BATCH_BUSY')
        finally:
            release.set(); thread.join(3)
        self.assertFalse(thread.is_alive())
        self.no_dispatch()

    def test_single_creation_cannot_interleave_with_batch(self):
        entered, release, finished = Event(), Event(), Event()
        original = self.adapter.inspect_created_task
        def inspect(*args):
            if self.reads.dispatches == 1: entered.set(); release.wait(3)
            return original(*args)
        self.adapter.inspect_created_task = inspect
        result = []
        batch = Thread(target=lambda: result.append(self.create()))
        single = Thread(target=lambda: (self.service.create_task({'title': 'Single'}, 'execute', PROJECT), finished.set()))
        batch.start()
        try:
            self.assertTrue(entered.wait(2)); single.start()
            self.assertFalse(finished.wait(.05))
        finally:
            release.set(); batch.join(3); single.join(3)
        self.assertEqual(result[0]['outcome'], 'verified')
        self.assertTrue(finished.is_set())
        dispatched_titles = [parse_qs(urlsplit(json.loads(k['input'])['url']).query)['title'][0] for _, k in self.url.sends]
        self.assertEqual(dispatched_titles, [t['fields']['title'] for t in tasks()] + ['Single'])

    def test_unknown_exception_preserves_prior_receipts(self):
        original = self.service.create_task
        def create(*args, **kwargs):
            if kwargs.get('execution') == 'execute' and self.reads.dispatches == 1:
                raise RuntimeError('PRIVATE_SENTINEL')
            return original(*args, **kwargs)
        self.service.create_task = create
        result = self.create()
        self.assertEqual([i['outcome'] for i in result['items']], ['verified', 'unknown', 'not_attempted'])
        self.assertNotIn('PRIVATE_SENTINEL', json.dumps(result))
        self.assertEqual(result['items'][0]['receipt']['id'], 'created-1')

    def test_dispatch_item_errors_are_structured(self):
        request = tasks(); request[1]['fields']['reminder'] = '9:00'
        body, failed = dispatch(self.service, 'things_create_tasks', {'tasks': request})
        self.assertTrue(failed)
        self.assertEqual(body['items'][1]['error']['code'], 'UNSUPPORTED_FIELD')
        self.no_dispatch()

    def test_unknown_top_level_arguments_rejected(self):
        body, failed = dispatch(self.service, 'things_create_tasks', {'tasks': tasks(), 'raw': {}})
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_INPUT')
        self.no_dispatch()

    def test_capability_descriptors_match_contract(self):
        model = operation_capabilities(WritePolicy())
        self.assertEqual(len(model['tools']), 33)
        self.assertEqual(len(model['operations']), 73)
        self.assertEqual(model['operations']['create.batch_sequential']['execution_blockers'], ['READ_ONLY'])
        self.assertEqual(model['operations']['create.batch_preview']['execution_blockers'], [])

    def test_backend_prerequisite_check_does_not_dispatch_or_bind(self):
        with patch('os.access', return_value=True) as access:
            ThingsAppleScriptAdapter.check_creation_backend(self.adapter, 'things_url')
            self.assertEqual(access.call_count, 2)
        with patch('os.access', return_value=False):
            with self.assertRaises(BridgeError):
                ThingsAppleScriptAdapter.check_creation_backend(self.adapter, 'applescript')
        self.no_dispatch()


class BatchCreationProtocolTests(unittest.TestCase):
    def test_synthetic_sdk_includes_disabled_success_and_partial_failure(self):
        from pathlib import Path
        import sys
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, 'scripts/check_batch_creation.py', '--fake'],
                                cwd=root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['schema_version'], 'tranche37d.0')
        self.assertEqual(report['tools'], 33)
        self.assertEqual(report['real_creation_attempts'], 0)
        self.assertTrue(report['partial_failure_stopped'])
