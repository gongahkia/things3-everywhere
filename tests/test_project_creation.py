"""Integrated production routing with fake reads, URL dispatch and HTTP delivery."""
from email.message import Message
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.url_creation import ProjectURLTransport, _RequestReader

PROJECT = {'kind': 'project', 'id': 'project-one'}
AREA = {'kind': 'area', 'id': 'area-one'}
INBOX = {'kind': 'builtin', 'id': 'Inbox'}


class ReadTransport:
    def __init__(self):
        self.calls = []
        self.row = ['created-one', 'Synthetic', '', 'open', [], None]
        self.placement = {'project_id': PROJECT['id'], 'area_id': None, 'inbox': False,
                          'inbox_matches': 0, 'project_matches': 1}
        self.status = 'open'
        self.kind = 'to do'
        self.change_after = None
        self.tags = {"Existing": 1, "雪": 1}
        self.drop_tag_after = None

    def call(self, operation, payload):
        self.calls.append((operation, payload))
        if operation == 'prepare_creation':
            if self.drop_tag_after and len(self.calls) >= self.drop_tag_after:
                self.tags.clear()
            if any(self.tags.get(name, 0) != 1 for name in payload['fields'].get('tags', [])):
                raise BridgeError('UNKNOWN_TAG', 'Synthetic missing or ambiguous tag')
            if self.change_after and len(self.calls) >= self.change_after:
                self.status = 'completed'
            if payload['destination']['kind'] == 'project' and self.status != 'open':
                raise BridgeError('DESTINATION_INELIGIBLE', 'Synthetic closed project')
            return {'destination': {**payload['destination'], 'name': 'Duplicate name',
                    'status': 'open' if payload['destination']['kind'] == 'project' else None, 'recurrence': 'unknown'}}
        if operation == 'inspect_creation':
            return {'row': self.row, 'kind': self.kind, 'placement': self.placement}
        if operation == 'create':
            assert payload['destination'] == INBOX
            f = payload['fields']
            self.row = ['created-one', f['title'], f.get('notes', ''), 'open', f.get('tags', []), f.get('deadline')]
            self.placement = {'project_id': None, 'area_id': None, 'inbox': True, 'inbox_matches': 1}
            return {'id': 'created-one'}
        raise AssertionError('Unexpected operation')


class URLRuntime:
    def __init__(self):
        self.now = 0
        self.binds, self.sends, self.statuses = [], [], []
        self.servers = []
        self.event = 'success'
        self.ids = 'created-one'
        self.bind_error = None
        self.send_error = None
        self.close_error = False
        self.wrong_first = False
        self.duplicate = False

    def clock(self):
        return self.now

    def run(self, command, **kwargs):
        self.sends.append((command, kwargs))
        if self.send_error:
            raise self.send_error
        return subprocess.CompletedProcess(command, 0, b'dispatched', b'')

    def server(self, address, handler):
        self.binds.append(address)
        if self.bind_error:
            raise self.bind_error
        runtime = self
        class Server:
            server_address = ('127.0.0.1', 54321)
            closed = False
            requests = 0
            def deliver(server, url, *, wrong=False):
                callback = urlsplit(url)
                h = object.__new__(handler)
                h.client_address = ('127.0.0.1', 1234)
                h.path = callback.path + ('?x-things-id=' + runtime.ids if runtime.event == 'success' else '')
                if wrong:
                    h.path = '/wrong-correlation/success'
                h.headers = Message()
                h.headers['Host'] = callback.netloc
                h.send_response = lambda status: runtime.statuses.append(status)
                h.send_header = Mock()
                h.end_headers = Mock()
                h.wfile = Mock()
                h.do_GET()
            def handle_request(server):
                server.requests += 1
                if runtime.event == 'timeout':
                    runtime.now = 61
                    return
                parameters = parse_qs(urlsplit(json.loads(runtime.sends[-1][1]['input'])['url']).query)
                url = parameters['x-' + runtime.event][0]
                server.deliver(url, wrong=runtime.wrong_first and server.requests == 1)
                if runtime.duplicate and not (runtime.wrong_first and server.requests == 1):
                    server.deliver(url)
            def server_close(server):
                server.closed = True
                if runtime.close_error:
                    raise OSError('private cleanup details')
        result = Server()
        self.servers.append(result)
        return result


class IntegratedProjectTests(unittest.TestCase):
    def setUp(self):
        self.guard = patch('socket.socket', side_effect=AssertionError('Unexpected real socket'))
        self.guard.start()
        self.addCleanup(self.guard.stop)
        self.reads, self.url = ReadTransport(), URLRuntime()
        self.policy = WritePolicy(True)
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=self.reads)
        from things3_everywhere.url_creation import LoopbackCallbacks
        factory = lambda **kwargs: LoopbackCallbacks(server_factory=self.url.server, **kwargs)
        self.backend = ProjectURLTransport(self.policy, validate_destination=self.adapter.prepare_creation,
            run=self.url.run, receiver_factory=factory, clock=self.url.clock)
        self.adapter.url_transport = self.backend
        self.service = ThingsService(self.adapter, self.policy)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def create(self, **kwargs):
        return self.service.create_task({'title': 'Synthetic'}, 'execute', PROJECT, **kwargs)

    def test_title_only_project_uses_one_url_and_full_readback(self):
        result = self.create()
        self.assertEqual(result['outcome'], 'verified')
        self.assertTrue(result['creation_acknowledged'])
        self.assertTrue(result['content_verified'])
        self.assertTrue(result['destination_verified'])
        self.assertEqual(result['creation_backend'], 'things_url')
        self.assertEqual(self.url.binds, [('127.0.0.1', 0)])
        self.assertEqual(len(self.url.sends), 1)
        self.assertTrue(self.url.servers[0].closed)
        command, kwargs = self.url.sends[0]
        self.assertEqual(Path(command[1]).parent.name, 'things3_everywhere')
        self.assertEqual(json.loads(kwargs['input'])['execution'], 'execute')
        values = parse_qs(urlsplit(json.loads(kwargs['input'])['url']).query)
        self.assertEqual(set(values), {'title', 'list-id', 'x-success', 'x-error', 'x-cancel'})
        self.assertEqual(values['list-id'], [PROJECT['id']])
        self.assertEqual(urlsplit(values['x-success'][0]).port, 54321)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])
        self.assertEqual(self.reads.calls[-1], ('inspect_creation', {'id': 'created-one', 'destination': PROJECT}))

    def test_omitted_and_explicit_inbox_preserve_all_fields_and_applescript(self):
        fields = {'title': '雪 "\\', 'notes': 'line one\nline two', 'tags': ['Existing'], 'deadline': '2032-02-29'}
        for d in (None, INBOX):
            result = self.service.create_task(fields, 'execute', d)
            self.assertEqual(result['creation_backend'], 'applescript')
            self.assertEqual(result['task']['notes'], fields['notes'])
        self.assertEqual(len([op for op, _ in self.reads.calls if op == 'create']), 2)
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_previews_show_routes_and_blockers_without_bind_or_dispatch(self):
        for destination, fields, blocker in [(PROJECT, {'title': 'T'}, None),
                (PROJECT, {'title': 'T', 'notes': ''}, None),
                (PROJECT, {'title': 'T', 'tags': []}, None),
                (AREA, {'title': 'T'}, None),
                (AREA, {'title': 'T', 'tags': []}, 'AREA_FIELDS_UNVERIFIED')]:
            result = ThingsService(self.adapter).create_task(fields, destination=destination)
            self.assertEqual(result['outcome'], 'preview')
            self.assertIn('READ_ONLY', result['execution_blockers'])
            if blocker:
                self.assertIn(blocker, result['execution_blockers'])
            self.assertFalse(result['mutated'])
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_area_rejected_at_service_adapter_transport(self):
        fields = {'title': 'T', 'notes': 'N', 'tags': ['Existing'], 'deadline': '2032-02-29'}
        for action in (lambda: self.service.create_task(fields, 'execute', AREA),
                       lambda: self.adapter.create_task(fields, execution='execute', destination=AREA),
                       lambda: self.backend.create_task(fields, AREA, execution='execute')):
            self.error('UNSUPPORTED_CREATION_COMBINATION', action)
        self.assertEqual(self.reads.calls, [])
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_backend_notes_limit_rejects_before_reads_binding_or_dispatch(self):
        for length in (10001, 20001):
            fields = {'title': 'T', 'notes': '雪'*length}
            for action in (lambda: self.service.create_task(fields, destination=PROJECT),
                           lambda: self.service.create_task(fields, 'execute', PROJECT),
                           lambda: self.adapter.create_task(fields, execution='execute', destination=PROJECT),
                           lambda: self.backend.create_task(fields, PROJECT, execution='execute')):
                error = self.error('URL_NOTES_LIMIT', action)
                self.assertIn('10000', error.message)
        inbox = self.service.create_task({'title': 'T', 'notes': 'x'*20000}, destination=INBOX)
        self.assertEqual(inbox['backend_limits']['notes_characters'], 20000)
        self.assertEqual(self.reads.calls[0][0], 'prepare_creation')
        self.assertEqual(len(self.reads.calls), 1)
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_optional_fields_roundtrip_through_one_production_url_and_verifier(self):
        variants = ({'notes': '雪 "quoted" \\ & %\nSecond line 🐢'}, {'tags': ['Existing', '雪']},
                    {'deadline': '2032-02-29'}, {'notes': '', 'tags': []},
                    {'notes': 'First & 100%\nSecond 雪', 'tags': ['Existing'], 'deadline': '2032-02-29'})
        for optional in variants:
            with self.subTest(fields=list(optional)):
                fields = {'title': 'Synthetic', **optional}
                self.reads.row = ['created-one', 'Synthetic', optional.get('notes', ''), 'open',
                                  list(reversed(optional.get('tags', []))), optional.get('deadline')]
                before = len(self.url.sends)
                result = self.service.create_task(fields, 'execute', PROJECT)
                self.assertTrue(result['content_verified'] and result['destination_verified'])
                self.assertEqual(len(self.url.sends), before+1)
                values = parse_qs(urlsplit(json.loads(self.url.sends[-1][1]['input'])['url']).query, keep_blank_values=True)
                self.assertEqual(set(values), {'title', 'list-id', 'x-success', 'x-error', 'x-cancel'} | set(optional))
                for key, value in optional.items():
                    self.assertEqual(values[key], [','.join(value) if key == 'tags' else value])
        self.assertNotIn('create', [op for op, _ in self.reads.calls])
        self.assertTrue(all(server.closed for server in self.url.servers))

    def test_omitted_and_empty_fields_remain_distinct_in_preview(self):
        omitted = self.service.create_task({'title': 'Synthetic'}, destination=PROJECT)
        explicit = self.service.create_task({'title': 'Synthetic', 'notes': '', 'tags': []}, destination=PROJECT)
        self.assertEqual(omitted['default_properties'], {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'})
        self.assertEqual(explicit['default_properties'], {'deadline': None, 'status': 'open'})
        self.assertEqual(explicit['normalized_request']['fields'], {'title': 'Synthetic', 'notes': '', 'tags': []})
        self.assertEqual(explicit['backend_limits']['notes_characters'], 10000)
        self.assertEqual(self.url.sends, [])
        self.assertEqual(self.url.binds, [])

    def test_notes_limit_below_and_at_limit_counts_unencoded_characters(self):
        for length in (9999, 10000):
            notes = '雪'*length
            self.reads.row[2] = notes
            result = self.service.create_task({'title': 'Synthetic', 'notes': notes}, 'execute', PROJECT)
            self.assertTrue(result['content_verified'])
            url = json.loads(self.url.sends[-1][1]['input'])['url']
            self.assertEqual(parse_qs(urlsplit(url).query)['notes'], [notes])
            self.assertGreater(len(url), length)

    def test_missing_ambiguous_and_changed_tags_prevent_dispatch(self):
        self.reads.tags['Ambiguous'] = 2
        for name in ('Absent', 'Ambiguous'):
            self.error('UNKNOWN_TAG', lambda: self.service.create_task({'title': 'T', 'tags': [name]}, 'execute', PROJECT))
        self.assertEqual(self.url.binds, [])
        self.reads.calls.clear()
        self.reads.drop_tag_after = 2
        self.error('UNKNOWN_TAG', lambda: self.service.create_task({'title': 'T', 'tags': ['Existing']}, 'execute', PROJECT))
        self.assertEqual(self.url.sends, [])
        self.assertTrue(self.url.servers[0].closed)

    def test_invalid_tags_and_dates_fail_before_any_reads_or_dispatch(self):
        for tags in (['a,b'], ['a\nb'], ['a\rb'], [' a'], ['a '], ['a', 'a'], [1], 'Existing'):
            self.error('INVALID_INPUT', lambda: self.service.create_task({'title': 'T', 'tags': tags}, 'execute', PROJECT))
        for value in ('2031-02-29', '2032-04-31', 'tomorrow', '2032-02-29@12:00', ''):
            self.error('INVALID_INPUT', lambda: self.service.create_task({'title': 'T', 'deadline': value}, 'execute', PROJECT))
        self.error('UNSUPPORTED_FIELD', lambda: self.service.create_task({'title': 'T', 'deadline': None}, 'execute', PROJECT))
        self.assertEqual(self.reads.calls, [])
        self.assertEqual(self.url.sends, [])

    def test_optional_field_mismatch_preserves_id_and_never_retries(self):
        fields = {'title': 'Synthetic', 'notes': '雪\nSecond', 'tags': ['Existing'], 'deadline': '2032-02-29'}
        correct = ['created-one', 'Synthetic', '雪\nSecond', 'open', ['Existing'], '2032-02-29']
        for index, wrong in ((2, '雪\rSecond'), (4, []), (4, ['Existing', 'Inherited']), (5, None), (5, '2032-03-01')):
            self.reads.row = list(correct)
            self.reads.row[index] = wrong
            before = len(self.url.sends)
            error = self.error('WRITE_UNVERIFIED', lambda: self.service.create_task(fields, 'execute', PROJECT))
            self.assertEqual(error.verification_stage, 'content_comparison')
            self.assertFalse(error.content_verified)
            self.assertEqual(error.affected_id, 'created-one')
            self.assertEqual(len(self.url.sends), before+1)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])

    def test_readonly_gates_hold_at_every_entry(self):
        fields = {'title': 'T', 'notes': '雪\nSecond', 'tags': ['Existing'], 'deadline': '2032-02-29'}
        for action in (lambda: ThingsService(self.adapter).create_task(fields, 'execute', PROJECT),
                       lambda: ThingsAppleScriptAdapter(transport=self.reads, url_transport=self.backend).create_task(fields, execution='execute', destination=PROJECT),
                       lambda: ProjectURLTransport(validate_destination=Mock()).create_task(fields, PROJECT, execution='execute')):
            self.error('READ_ONLY', action)
        self.assertEqual(self.reads.calls, [])
        self.assertEqual(self.url.binds, [])

    def test_invalid_ids_fail_before_any_side_effect(self):
        for id in ('', 'bad id', 'bad"id', None):
            self.error('INVALID_INPUT', lambda: self.service.create_task({'title': 'T'}, 'execute', {'kind': 'project', 'id': id}))
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.reads.calls, [])

    def test_applescript_transport_rejects_project_and_area_without_running(self):
        run = Mock()
        transport = AppleScriptTransport(self.policy, run=run, preflight=Mock())
        for destination in (PROJECT, AREA):
            self.error('UNSUPPORTED_CREATION_COMBINATION', lambda: transport.call('create',
                {'fields': {'title': 'T'}, 'destination': destination, 'execution': 'execute'}))
        run.assert_not_called()

    def test_destination_changes_before_dispatch_close_receiver_without_send(self):
        self.reads.change_after = 2
        self.error('DESTINATION_INELIGIBLE', self.create)
        self.assertEqual(self.url.sends, [])
        self.assertTrue(self.url.servers[0].closed)

    def test_dispatch_timeout_stays_within_remaining_receiver_lifetime(self):
        original = self.reads.call
        def delayed(operation, payload):
            result = original(operation, payload)
            if len(self.reads.calls) == 2:
                self.url.now = 50
            return result
        self.reads.call = delayed
        self.assertEqual(self.create()['outcome'], 'verified')
        self.assertEqual(self.url.sends[0][1]['timeout'], 10)
        self.assertTrue(self.url.servers[0].closed)

    def test_binding_failure_is_not_attempted_and_not_retried(self):
        self.url.bind_error = OSError('private port details')
        error = self.error('CALLBACK_UNAVAILABLE', self.create)
        self.assertEqual(error.outcome, 'not_attempted')
        self.assertEqual(len(self.url.binds), 1)
        self.assertEqual(self.url.sends, [])
        self.assertNotIn('private', str(error))

    def test_callback_events_and_timeout_are_uncertain_without_fallback(self):
        for event, code in [('error', 'CALLBACK_ERROR'), ('cancel', 'CALLBACK_CANCELED'), ('timeout', 'CALLBACK_TIMEOUT')]:
            self.url.event = event
            self.url.now = 0
            before = len(self.url.sends)
            error = self.error('WRITE_UNCERTAIN', lambda: self.service.create_task(
                {'title': 'Synthetic', 'notes': 'N', 'tags': ['Existing'], 'deadline': '2032-02-29'}, 'execute', PROJECT))
            self.assertEqual(error.outcome, 'unknown')
            self.assertEqual(error.verification_code, code)
            self.assertEqual(len(self.url.sends), before+1)
            self.assertTrue(self.url.servers[-1].closed)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])

    def test_multiple_or_missing_ids_are_rejected_not_selected(self):
        for ids in ('one,two', '', 'bad%20id'):
            self.url.ids = ids
            error = self.error('WRITE_UNVERIFIED', self.create)
            self.assertEqual(error.outcome, 'accepted_unverified')
            self.assertIsNone(error.affected_id)
            self.assertTrue(error.creation_acknowledged)
        self.assertNotIn('inspect_creation', [op for op, _ in self.reads.calls])

    def test_wrong_correlation_then_duplicate_does_not_replace_id(self):
        self.url.wrong_first = True
        self.url.duplicate = True
        result = self.create()
        self.assertEqual(result['id'], 'created-one')
        self.assertEqual(self.url.statuses, [404, 200, 409])
        self.assertEqual(len(self.url.sends), 1)

    def test_wrong_placement_keeps_verified_content_and_recovery_id(self):
        self.reads.row = ['created-one', 'Synthetic', 'N', 'open', ['Existing'], '2032-02-29']
        self.reads.placement = {'project_id': None, 'area_id': None, 'inbox': True,
                                'project_matches': 0, 'inbox_matches': 1}
        error = self.error('WRITE_UNVERIFIED', lambda: self.service.create_task(
            {'title': 'Synthetic', 'notes': 'N', 'tags': ['Existing'], 'deadline': '2032-02-29'}, 'execute', PROJECT))
        self.assertTrue(error.creation_acknowledged)
        self.assertTrue(error.content_verified)
        self.assertFalse(error.destination_verified)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(error.verification_code, 'PLACEMENT_UNVERIFIED')
        self.assertEqual(len(self.url.sends), 1)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])

    def test_direct_parent_without_project_membership_is_not_verified(self):
        self.reads.placement['project_matches'] = 0
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertTrue(error.content_verified)
        self.assertFalse(error.destination_verified)

    def test_unavailable_placement_preserves_content_without_inventing_absence(self):
        self.reads.placement = {'project_id': PROJECT['id']}
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertTrue(error.content_verified)
        self.assertEqual(error.verification_code, 'INVALID_RESPONSE')
        self.assertEqual(error.affected_id, 'created-one')

    def test_wrong_content_is_not_verified_despite_correct_placement(self):
        self.reads.row[1] = 'Unexpected'
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertFalse(error.content_verified)
        self.assertIsNone(error.destination_verified)
        self.assertEqual(error.verification_stage, 'content_comparison')

    def test_interruption_closes_receiver_and_does_not_retry(self):
        self.url.send_error = KeyboardInterrupt()
        error = self.error('WRITE_UNCERTAIN', self.create)
        self.assertEqual(error.outcome, 'unknown')
        self.assertTrue(self.url.servers[0].closed)
        self.assertEqual(len(self.url.sends), 1)

    def test_interrupted_readback_keeps_acknowledged_id(self):
        original = self.reads.call
        def interrupted(operation, payload):
            if operation == 'inspect_creation':
                raise KeyboardInterrupt()
            return original(operation, payload)
        self.reads.call = interrupted
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertTrue(error.creation_acknowledged)
        self.assertIsNone(error.content_verified)
        self.assertEqual(error.verification_stage, 'task_readback')
        self.assertEqual(error.verification_code, 'VERIFICATION_INTERRUPTED')
        self.assertEqual(len(self.url.sends), 1)
        self.assertTrue(self.url.servers[0].closed)

    def test_id_survives_teardown_failure(self):
        self.url.close_error = True
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertTrue(self.url.servers[0].closed)
        self.assertEqual(len(self.url.sends), 1)

    def test_each_operation_has_fresh_correlation(self):
        self.create()
        self.create()
        values = [parse_qs(urlsplit(json.loads(kw['input'])['url']).query)['x-success'][0] for _, kw in self.url.sends]
        self.assertNotEqual(values[0], values[1])

    def test_request_reader_bounds_size_and_slow_stream_lifetime(self):
        connection = Mock()
        reader = _RequestReader(io.BytesIO(b'x'*20), connection, lambda: 0, 1, maximum=8)
        with self.assertRaises(ConnectionError):
            reader.readline()
        now = [0]
        class Slow(io.BytesIO):
            def read(stream, size):
                now[0] += 0.4
                return super().read(size)
        reader = _RequestReader(Slow(b'xxxxxxxx\n'), connection, lambda: now[0], 1)
        with self.assertRaises(TimeoutError):
            reader.readline()
        self.assertLess(now[0], 1.5)

    def seed_area(self):
        self.reads.placement = {'project_id': None, 'area_id': AREA['id'], 'inbox': False,
                                'inbox_matches': 0, 'area_matches': 1, 'area_collection_matches': 1}

    def test_area_title_only_uses_shared_url_backend_and_direct_readback(self):
        self.seed_area()
        preview = self.service.create_task({'title': 'Synthetic'}, destination=AREA)
        self.assertEqual(preview['creation_backend'], 'things_url')
        self.assertEqual(preview['destination']['status'], None)
        self.assertEqual(preview['execution_blockers'], [])
        result = self.service.create_task({'title': 'Synthetic'}, 'execute', AREA)
        self.assertTrue(result['content_verified'] and result['destination_verified'])
        self.assertEqual(result['destination'], AREA)
        self.assertEqual(len(self.url.sends), 1)
        values = parse_qs(urlsplit(json.loads(self.url.sends[0][1]['input'])['url']).query)
        self.assertEqual(values['list-id'], [AREA['id']])
        self.assertEqual(set(values), {'title', 'list-id', 'x-success', 'x-error', 'x-cancel'})
        self.assertNotIn('create', [op for op, _ in self.reads.calls])
        self.assertEqual(self.reads.calls[-1], ('inspect_creation', {'id': 'created-one', 'destination': AREA}))
        self.assertTrue(self.url.servers[0].closed)

    def test_all_supplied_area_optional_fields_are_preview_only_even_when_empty(self):
        from things3_everywhere.url_creation import AddAttempt, CallbackAddress, prepare_add
        for extra in ({'notes': ''}, {'tags': []}, {'deadline': '2032-02-29'},
                      {'notes': '雪 & %\nSecond', 'tags': ['Existing'], 'deadline': '2032-02-29'}):
            fields = {'title': 'Synthetic', **extra}
            preview = self.service.create_task(fields, destination=AREA)
            self.assertEqual(preview['normalized_request']['fields'], fields)
            self.assertEqual(preview['execution_blockers'], ['AREA_FIELDS_UNVERIFIED'])
            self.assertEqual(preview['backend_limits']['notes_characters'], 10000)
            before = len(self.reads.calls)
            prepared = prepare_add(fields, AREA, CallbackAddress(51743, 'a'*64))
            params = parse_qs(urlsplit(prepared.url).query, keep_blank_values=True)
            for key,value in extra.items():
                self.assertEqual(params[key], [','.join(value) if key == 'tags' else value])
            attempt = AddAttempt(prepared, self.policy)
            for action in (lambda: self.service.create_task(fields, 'execute', AREA),
                           lambda: self.adapter.create_task(fields, execution='execute', destination=AREA),
                           lambda: self.backend.create_task(fields, AREA, execution='execute'),
                           lambda: attempt.dispatch_once(self.url.run, execution='execute'),
                           lambda: self.backend._send(prepared, 'execute', deadline=60)):
                self.error('UNSUPPORTED_CREATION_COMBINATION', action)
            self.assertEqual(len(self.reads.calls), before)
            self.assertFalse(attempt.dispatched)
        self.assertEqual(self.url.sends, [])
        self.assertEqual(self.url.binds, [])

    def test_area_url_notes_limit_and_readonly_gates_prevent_dispatch(self):
        self.error('URL_NOTES_LIMIT', lambda: self.service.create_task({'title': 'T', 'notes': '雪'*10001}, destination=AREA))
        for action in (lambda: ThingsService(self.adapter).create_task({'title': 'T'}, 'execute', AREA),
                       lambda: ThingsAppleScriptAdapter(transport=self.reads).create_task({'title': 'T'}, execution='execute', destination=AREA),
                       lambda: ProjectURLTransport(validate_destination=Mock()).create_task({'title': 'T'}, AREA, execution='execute')):
            self.error('READ_ONLY', action)
        self.assertEqual(self.reads.calls, [])
        self.assertEqual(self.url.binds, [])
        self.assertEqual(self.url.sends, [])

    def test_area_wrong_inherited_or_ambiguous_membership_is_unverified(self):
        for change in ({'project_id': PROJECT['id']}, {'area_id': 'wrong-area'},
                       {'inbox': True, 'inbox_matches': 1}, {'area_matches': 0}, {'area_matches': 2},
                       {'area_matches': True}):
            self.seed_area();self.reads.placement.update(change)
            before = len(self.url.sends)
            error = self.error('WRITE_UNVERIFIED', lambda: self.service.create_task({'title': 'Synthetic'}, 'execute', AREA))
            self.assertTrue(error.content_verified)
            self.assertFalse(error.destination_verified)
            self.assertEqual(error.affected_id, 'created-one')
            self.assertEqual(len(self.url.sends), before+1)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])

    def test_unfetched_area_membership_and_project_kind_fail_verification(self):
        self.seed_area();del self.reads.placement['area_matches']
        error = self.error('WRITE_UNVERIFIED', lambda: self.service.create_task({'title': 'Synthetic'}, 'execute', AREA))
        self.assertTrue(error.content_verified)
        self.assertEqual(error.verification_code, 'INVALID_RESPONSE')
        self.seed_area();self.reads.kind = 'project'
        error = self.error('WRITE_UNVERIFIED', lambda: self.service.create_task({'title': 'Synthetic'}, 'execute', AREA))
        self.assertIsNone(error.content_verified)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(len(self.url.sends), 2)

    def test_area_callback_loss_and_duplicates_retain_single_dispatch(self):
        self.seed_area();self.url.event = 'timeout'
        error = self.error('WRITE_UNCERTAIN', lambda: self.service.create_task({'title': 'Synthetic'}, 'execute', AREA))
        self.assertEqual(error.verification_code, 'CALLBACK_TIMEOUT')
        self.assertEqual(len(self.url.sends), 1)
        self.assertTrue(self.url.servers[0].closed)
        self.url.now=0;self.url.event='success';self.url.wrong_first=True;self.url.duplicate=True
        self.assertEqual(self.service.create_task({'title': 'Synthetic'}, 'execute', AREA)['outcome'], 'verified')
        self.assertEqual(self.url.statuses, [404, 200, 409])
        self.assertEqual(len(self.url.sends), 2)
        self.assertNotIn('create', [op for op, _ in self.reads.calls])
