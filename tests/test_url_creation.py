"""No sockets, Things installation, URL opening or network access is needed."""
from dataclasses import replace
from email.message import Message
import contextlib
import importlib.util
import io
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.url_creation import (
    AddAttempt, CALLBACK_PAGE, CallbackAddress, CallbackResult, LoopbackCallbacks, parse_callback, prepare_add,
)

ADDRESS = CallbackAddress(51743, 'a' * 64)
PROJECT = {'kind': 'project', 'id': 'synthetic-project'}
FIELDS = {'title': 'Synthetic'}


class Clock:
    now = 0
    def __call__(self):
        return self.now


class URLCreationTests(unittest.TestCase):
    def setUp(self):
        # unexpected networking fails even on a machine with network access.
        self.socket_guard = patch('socket.socket', side_effect=AssertionError('Unexpected socket'))
        self.socket_guard.start()
        self.addCleanup(self.socket_guard.stop)
        self.prepared = prepare_add(FIELDS, PROJECT, ADDRESS)
        self.clock = Clock()
        self.attempt = AddAttempt(self.prepared, WritePolicy(True), ttl=3, clock=self.clock)

    def send(self):
        sender = Mock()
        self.attempt.dispatch_once(sender, execution='execute')
        sender.assert_called_once_with(self.prepared.url)
        return sender

    def success(self, id='synthetic-created'):
        return ADDRESS.path('success') + '?x-things-id=' + id

    def test_project_and_area_are_explicit_ids_without_name_fallback(self):
        for destination in (PROJECT, {'kind': 'area', 'id': 'synthetic-area'}):
            prepared = prepare_add(FIELDS, destination, ADDRESS)
            parts = urlsplit(prepared.url)
            self.assertEqual((parts.scheme, parts.netloc, parts.path), ('things', '', '/add'))
            parameters = parse_qs(parts.query)
            self.assertEqual(parameters['list-id'], [destination['id']])
            self.assertNotIn('list', parameters)
            self.assertNotIn('auth-token', parameters)
            self.assertNotIn('titles', parameters)

    def test_unicode_multiline_and_reserved_characters_roundtrip(self):
        fields = {'title': '雪 & + ? # = / " \\', 'notes': 'first\nsecond 🐢 &+%',
                  'tags': ['Existing tag', '雪'], 'deadline': '2032-02-29'}
        prepared = prepare_add(fields, PROJECT, ADDRESS)
        values = parse_qs(urlsplit(prepared.url).query)
        self.assertEqual(values['title'], [fields['title']])
        self.assertEqual(values['notes'], [fields['notes']])
        self.assertEqual(values['tags'], ['Existing tag,雪'])
        self.assertEqual(values['deadline'], ['2032-02-29'])
        self.assertIn('%20', prepared.url)
        self.assertIn('%0A', prepared.url)
        self.assertNotIn('+', prepared.url)
        self.assertEqual(values['x-success'], [ADDRESS.url('success')])
        self.assertEqual(values['x-error'], [ADDRESS.url('error')])
        self.assertEqual(values['x-cancel'], [ADDRESS.url('cancel')])

    def test_omitted_and_empty_properties_remain_distinct(self):
        omitted = parse_qs(urlsplit(self.prepared.url).query, keep_blank_values=True)
        explicit = parse_qs(urlsplit(prepare_add({'title': 'T', 'notes': '', 'tags': []}, PROJECT, ADDRESS).url).query, keep_blank_values=True)
        self.assertNotIn('notes', omitted)
        self.assertNotIn('tags', omitted)
        self.assertEqual(explicit['notes'], [''])
        self.assertEqual(explicit['tags'], [''])

    def test_invalid_destinations_parameters_dates_and_url_notes_limit(self):
        for destination in (None, {}, {'kind': 'builtin', 'id': 'Inbox'},
                            {'kind': 'tag', 'id': 'tag'}, {'kind': 'project', 'id': 'bad id'},
                            {**PROJECT, 'name': 'conflict'}):
            with self.assertRaises(BridgeError):
                prepare_add(FIELDS, destination, ADDRESS)
        for fields in ({'title': 'T', 'notes': 'x' * 10001}, {'title': 'T', 'auth-token': 'unused'},
                       {'title': 'T', 'when': 'tomorrow'}, {'title': 'T', 'titles': 'one\ntwo'},
                       {'title': 'T', 'deadline': '2031-02-29'}, {'title': 'T', 'deadline': None},
                       {'title': 'T', 'tags': ['ambiguous,name']}, {'title': 'T', 'x-success': 'other'}):
            with self.assertRaises(BridgeError):
                prepare_add(fields, PROJECT, ADDRESS)
        self.assertTrue(prepare_add({'title': 'T', 'notes': 'x' * 10000}, PROJECT, ADDRESS))

    def test_callback_endpoint_rejects_weak_or_malformed_inputs(self):
        for port, nonce in ((True, 'a'*64), (0, 'a'*64), (65536, 'a'*64), (51743, 'short'), (51743, 'z'*64)):
            with self.assertRaises(BridgeError):
                CallbackAddress(port, nonce)

    def test_request_repr_hides_content_and_correlation(self):
        prepared = prepare_add({'title': 'PRIVATE TITLE', 'notes': 'PRIVATE NOTES'}, PROJECT, ADDRESS)
        text = repr(prepared) + repr(ADDRESS)
        for secret in ('PRIVATE TITLE', 'PRIVATE NOTES', PROJECT['id'], ADDRESS.nonce):
            self.assertNotIn(secret, text)
        mutable = prepared.fields
        mutable['title'] = 'changed'
        self.assertEqual(prepared.fields['title'], 'PRIVATE TITLE')

    def test_success_returns_one_private_id_without_claiming_verification(self):
        parsed = parse_callback(self.success(), ADDRESS)
        self.assertEqual(parsed.task_id, 'synthetic-created')
        self.assertEqual(parsed.outcome, 'acknowledged_unverified')
        self.assertNotIn('synthetic-created', repr(parsed))

    def test_missing_multiple_malformed_or_duplicate_callback_ids(self):
        for query in ('', '?x-things-id=', '?x-things-id=one,two', '?x-things-id=bad%20id',
                      '?x-things-id=one&x-things-id=two', '?x-things-id=%GG', '?x-things-id=%FF',
                      '?x-things-id=one&unexpected=value'):
            result = parse_callback(ADDRESS.path('success') + query, ADDRESS)
            self.assertIsNone(result.task_id)
            self.assertNotEqual(result.outcome, 'verified')

    def test_unrelated_paths_hosts_fragments_and_correlations_do_not_consume(self):
        self.send()
        for path in ('/other', self.success().replace('a'*64, 'b'*64),
                     self.success().replace('a'*64, '雪'*64), 'http://elsewhere'+self.success(),
                     self.success()+'#fragment'):
            self.assertEqual(self.attempt.receive(path, ADDRESS.authority), 404)
            self.assertIsNone(self.attempt.result)
        self.assertEqual(self.attempt.receive(self.success(), 'localhost:51743'), 404)
        self.assertIsNone(self.attempt.result)
        self.assertEqual(self.attempt.receive(self.success(), ADDRESS.authority), 200)

    def test_duplicate_and_conflicting_callbacks_are_rejected(self):
        self.send()
        self.assertEqual(self.attempt.receive(self.success(), ADDRESS.authority), 200)
        self.assertEqual(self.attempt.receive(self.success('other'), ADDRESS.authority), 409)
        self.assertEqual(self.attempt.receive(ADDRESS.path('cancel'), ADDRESS.authority), 409)
        self.assertEqual(self.attempt.result.task_id, 'synthetic-created')

    def test_callback_before_dispatch_rejected(self):
        self.assertEqual(self.attempt.receive(self.success(), ADDRESS.authority), 409)
        self.assertIsNone(self.attempt.result)

    def test_malformed_correlated_success_is_terminal_and_unverified(self):
        self.send()
        self.assertEqual(self.attempt.receive(ADDRESS.path('success'), ADDRESS.authority), 400)
        self.assertEqual(self.attempt.result.outcome, 'acknowledged_unverified')
        self.assertIsNone(self.attempt.result.task_id)
        self.assertEqual(self.attempt.receive(self.success(), ADDRESS.authority), 409)

    def test_error_and_cancel_do_not_prove_no_creation(self):
        error = parse_callback(ADDRESS.path('error')+'?errorCode=42&errorMessage=PRIVATE%20NOTES', ADDRESS)
        cancel = parse_callback(ADDRESS.path('cancel'), ADDRESS)
        self.assertEqual(error.error_code, 42)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(cancel.outcome, 'unknown')
        self.assertNotIn('PRIVATE', repr(error) + json.dumps(error.private()))

    def test_dispatch_once_and_expired_attempt_are_not_recreated(self):
        sender = self.send()
        with self.assertRaises(BridgeError):
            self.attempt.dispatch_once(sender, execution='execute')
        sender.assert_called_once()
        self.clock.now = 4
        self.assertEqual(self.attempt.result.outcome, 'unknown')
        self.assertEqual(self.attempt.receive(self.success(), ADDRESS.authority), 410)
        with self.assertRaises(BridgeError):
            self.attempt.dispatch_once(sender, execution='execute')
        sender.assert_called_once()

    def test_expiration_before_dispatch_is_not_attempted(self):
        self.clock.now = 4
        self.assertEqual(self.attempt.result.outcome, 'not_attempted')
        sender = Mock()
        with self.assertRaises(BridgeError):
            self.attempt.dispatch_once(sender, execution='execute')
        sender.assert_not_called()

    def test_dispatch_exception_is_uncertain_and_never_retried(self):
        sender = Mock(side_effect=TimeoutError('private URL'))
        result = self.attempt.dispatch_once(sender, execution='execute')
        self.assertEqual(result.outcome, 'unknown')
        self.assertNotIn('private URL', repr(result))
        with self.assertRaises(BridgeError):
            self.attempt.dispatch_once(sender, execution='execute')
        sender.assert_called_once()

    def test_received_id_survives_a_late_dispatch_exception(self):
        def send(url):
            self.attempt.receive(self.success(), ADDRESS.authority)
            raise TimeoutError('lost return')
        result = self.attempt.dispatch_once(send, execution='execute')
        self.assertEqual(result.task_id, 'synthetic-created')
        self.assertEqual(result.outcome, 'acknowledged_unverified')

    def test_readonly_and_preview_gates_never_call_sender(self):
        for enabled, mode in ((False, 'execute'), (False, 'preview'), (True, 'preview')):
            attempt = AddAttempt(self.prepared, WritePolicy(enabled))
            sender = Mock()
            with self.assertRaises(BridgeError):
                attempt.dispatch_once(sender, execution=mode)
            self.assertFalse(attempt.dispatched)
            sender.assert_not_called()

    def test_forged_prepared_url_is_rejected(self):
        for url in ('things:///update?id=other', self.prepared.url + '&titles=extra'):
            with self.assertRaises(BridgeError):
                AddAttempt(replace(self.prepared, url=url), WritePolicy(True))

    def test_receiver_exception_closes_and_preserves_a_received_id(self):
        class BrokenServer:
            closed = False
            def __init__(server, address, handler):
                pass
            def handle_request(server):
                self.attempt.receive(self.success(), ADDRESS.authority)
                raise RuntimeError('private callback')
            def server_close(server):
                server.closed = True
        self.send()
        with LoopbackCallbacks(self.attempt, server_factory=BrokenServer) as receiver:
            server = receiver.server
            with self.assertRaises(RuntimeError):
                receiver.wait()
            self.assertTrue(server.closed)
            self.assertEqual(self.attempt.result.task_id, 'synthetic-created')
        self.assertIsNone(receiver.server)

    def test_loopback_receiver_is_lazy_bounded_and_closed(self):
        class FakeServer:
            def __init__(server, address, handler):
                server.address, server.handler, server.closed = address, handler, False
            def handle_request(server):
                self.clock.now = 4
            def server_close(server):
                server.closed = True
        factory = Mock(side_effect=FakeServer)
        receiver = LoopbackCallbacks(self.attempt, server_factory=factory)
        factory.assert_not_called()
        self.send()
        with receiver:
            server = receiver.server
            self.assertEqual(server.address, ('127.0.0.1', ADDRESS.port))
            result = receiver.wait()
            self.assertEqual(result.event, 'timeout')
            self.assertLessEqual(server.timeout, 0.5)
        self.assertTrue(server.closed)
        self.assertIsNone(receiver.server)

    def test_http_handler_has_no_callback_logging_and_validates_host(self):
        factory = Mock()
        self.send()
        with LoopbackCallbacks(self.attempt, server_factory=factory):
            handler_class = factory.call_args.args[1]
            handler = object.__new__(handler_class)
            handler.path = self.success()
            handler.client_address = ('127.0.0.1', 1)
            handler.headers = Message()
            handler.headers['Host'] = 'attacker'
            handler.send_response = Mock()
            handler.send_header = Mock()
            handler.end_headers = Mock()
            handler.wfile = io.BytesIO()
            handler.do_GET()
            handler.send_response.assert_called_once_with(404)
            self.assertIsNone(self.attempt.result)
            handler.log_message('secret URL')
            handler.headers.replace_header('Host', ADDRESS.authority)
            handler.send_response.reset_mock()
            handler.do_GET()
            handler.send_response.assert_called_once_with(200)
            self.assertIn(unittest.mock.call('Content-Length', str(len(CALLBACK_PAGE))), handler.send_header.call_args_list)
            self.assertEqual(handler.wfile.getvalue(), CALLBACK_PAGE)
            self.assertNotIn(b'synthetic-created', CALLBACK_PAGE)
            self.assertEqual(self.attempt.result.task_id, 'synthetic-created')

    def test_nonloopback_peer_and_duplicate_host_headers_do_not_consume(self):
        factory = Mock()
        self.send()
        with LoopbackCallbacks(self.attempt, server_factory=factory):
            handler = object.__new__(factory.call_args.args[1])
            handler.path = self.success()
            handler.client_address = ('127.0.0.2', 1)
            handler.headers = Message()
            handler.headers['Host'] = ADDRESS.authority
            handler.send_response = Mock()
            handler.send_header = Mock()
            handler.end_headers = Mock()
            handler.do_GET()
            handler.send_response.assert_called_with(404)
            self.assertIsNone(self.attempt.result)
            handler.client_address = ('127.0.0.1', 1)
            handler.headers['Host'] = ADDRESS.authority
            handler.do_GET()
            handler.send_response.assert_called_with(404)
            self.assertIsNone(self.attempt.result)


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parents[1] / 'scripts/url_add_probe.py'
        spec = importlib.util.spec_from_file_location('url_add_probe', path)
        cls.probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.probe)

    def request(self):
        return {'fields': FIELDS, 'destination': PROJECT, 'callback': {'port': ADDRESS.port, 'nonce': ADDRESS.nonce}}

    def invoke(self, execute=False):
        output = io.StringIO()
        args = ['probe'] + (['--execute'] if execute else [])
        with patch('sys.argv', args), patch('sys.stdin', io.StringIO(json.dumps(self.request()))), \
             patch.dict('os.environ', {'THINGS_ALLOW_WRITES': 'false'}), contextlib.redirect_stdout(output), \
             patch.object(self.probe, 'live_service', side_effect=AssertionError('Unexpected Things read')), \
             patch.object(self.probe, 'LoopbackCallbacks', side_effect=AssertionError('Unexpected bind')):
            self.probe.main()
        return json.loads(output.getvalue())

    def test_default_preview_neither_opens_url_nor_binds_listener(self):
        result = self.invoke()
        self.assertEqual(result['outcome'], 'preview')
        self.assertFalse(result['listener_started'])
        self.assertFalse(result['mutated'])

    def test_readonly_execute_stops_before_app_read_or_listener(self):
        result = self.invoke(True)
        self.assertEqual(result['error']['code'], 'READ_ONLY')

    def test_probe_rejects_unexpected_selectors(self):
        with self.assertRaises(BridgeError):
            self.probe.prepare({**self.request(), 'url': 'things:///update'})


    def execute_fake(self, receiver, sender, service, callback_path=None):
        output = io.StringIO()
        args = ['probe', '--execute'] + (['--callback-receipt', str(callback_path)] if callback_path else [])
        with patch('sys.argv', args), patch('sys.stdin', io.StringIO(json.dumps(self.request()))), \
             patch.dict('os.environ', {'THINGS_ALLOW_WRITES': 'true'}), contextlib.redirect_stdout(output), \
             patch.object(self.probe, 'live_service', return_value=service), \
             patch.object(self.probe, 'LoopbackCallbacks', side_effect=receiver), \
             patch.object(self.probe.subprocess, 'run', sender), \
             patch('socket.socket', side_effect=AssertionError('Unexpected socket')):
            self.probe.main()
        return json.loads(output.getvalue())

    def test_probe_preserves_callback_id_on_readback_failure(self):
        service = Mock()
        service._verify_written_task.side_effect = BridgeError('WRITE_UNVERIFIED', 'Fixed diagnostic',
            outcome='accepted_unverified', affected_id='synthetic-created', verification_stage='destination_comparison',
            verification_code='PLACEMENT_UNVERIFIED')
        class Receiver:
            def __init__(self, attempt):
                self.attempt = attempt
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.attempt.close()
            def wait(self):
                self.attempt.receive(ADDRESS.path('success')+'?x-things-id=synthetic-created', ADDRESS.authority)
                return self.attempt.result
        sender = Mock(return_value=Mock(returncode=0, stdout=b'dispatched'))
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'callback.json'
            failure = service._verify_written_task.side_effect
            def check_persisted(*args, **kwargs):
                self.assertEqual(json.loads(path.read_text())['id'], 'synthetic-created')
                raise failure
            service._verify_written_task.side_effect = check_persisted
            result = self.execute_fake(Receiver, sender, service, path)
            self.assertEqual(json.loads(path.read_text())['outcome'], 'acknowledged_unverified')
        self.assertEqual(result['error']['id'], 'synthetic-created')
        self.assertEqual(result['error']['outcome'], 'accepted_unverified')
        self.assertEqual(result['error']['verification_stage'], 'destination_comparison')
        sender.assert_called_once()
        self.assertNotIn('Synthetic', str(sender.call_args.args))
        self.assertEqual(json.loads(sender.call_args.kwargs['input'])['url'], self.probe.prepare(self.request()).url)

    def test_probe_bind_failure_is_before_dispatch(self):
        sender = Mock()
        result = self.execute_fake(Mock(side_effect=OSError('private path')), sender, Mock())
        self.assertEqual(result['error']['outcome'], 'not_attempted')
        sender.assert_not_called()
        self.assertNotIn('private path', json.dumps(result))

    def test_probe_dispatch_timeout_is_unknown_without_retry(self):
        class Receiver:
            def __init__(self, attempt):
                self.attempt = attempt
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.attempt.close()
            def wait(self):
                return self.attempt.result
        sender = Mock(side_effect=TimeoutError('private URL'))
        service = Mock()
        result = self.execute_fake(Receiver, sender, service)
        self.assertEqual(result['outcome'], 'unknown')
        sender.assert_called_once()
        service._verify_written_task.assert_not_called()
        self.assertNotIn('private URL', json.dumps(result))
