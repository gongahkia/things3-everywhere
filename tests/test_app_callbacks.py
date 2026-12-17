"""Exercise callback transport with local datagrams and synthetic receipts."""

import os
from pathlib import Path
import plistlib
from secrets import token_hex
import socket
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.app_callbacks import AppCallbacks
from things3_everywhere.callback_config import CallbackConfig, helper_issue
from things3_everywhere.errors import BridgeError
from things3_everywhere.project_creation import ProjectAttempt, prepare_project_add
from things3_everywhere.safety import WritePolicy
from things3_everywhere.url_creation import AddAttempt, ProjectURLTransport, prepare_add


BUNDLE = '/not-installed/Test.app'
FIELDS = {'title': 'Synthetic'}
DESTINATION = {'kind': 'project', 'id': 'synthetic-project'}


class CallbackSelectionTests(unittest.TestCase):
    def test_default_install_and_override_require_the_expected_bundle_and_protocol(self):
        with TemporaryDirectory() as folder:
            bundle = Path(folder) / 'Callback.app'
            contents = bundle / 'Contents'
            contents.mkdir(parents=True)
            info = {
                'CFBundleIdentifier': 'local.things3everywhere.callback',
                'CFBundlePackageType': 'APPL',
                'CFBundleExecutable': 'things3e-callback',
                'CFBundleVersion': '1',
                'LSBackgroundOnly': True,
                'CFBundleURLTypes': [{'CFBundleTypeRole': 'Viewer',
                    'CFBundleURLName': 'local.things3everywhere.callback',
                    'CFBundleURLSchemes': ['things3everywhere-callback']}],
            }
            plist = contents / 'Info.plist'
            plist.write_bytes(plistlib.dumps(info))
            with patch('things3_everywhere.callback_config.default_bundle', return_value=bundle), patch(
                'things3_everywhere.callback_config.helper_issue',
                side_effect=lambda target: helper_issue(target, run=lambda *a, **kw: Mock(returncode=0, stdout=b'ready')),
            ) as check:
                self.assertEqual(CallbackConfig.from_env({}).route, 'app')
                self.assertEqual(CallbackConfig.from_env({'THINGS_CALLBACK_APP': str(bundle)}).route, 'app')
                plist.write_bytes(plistlib.dumps({**info, 'CFBundleVersion': '2'}))
                self.assertEqual(CallbackConfig.from_env({}).issue, 'CALLBACK_APP_INCOMPATIBLE')
                self.assertEqual(check.call_count, 3)

    def test_http_is_explicit_and_missing_app_does_not_downgrade(self):
        blocked = CallbackConfig.from_env({'THINGS_CALLBACK_APP': '/not-installed/Test.app'})
        self.assertEqual((blocked.route, blocked.issue), ('unavailable', 'CALLBACK_APP_MISSING'))
        with self.assertRaises(BridgeError):
            blocked.receiver(clock=monotonic, ttl=1)
        self.assertEqual(CallbackConfig.from_env({'THINGS_CALLBACK_MODE': 'http'}).route, 'http')


@unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'Unix datagrams required')
class AppCallbackTests(unittest.TestCase):
    def setUp(self):
        check = patch('things3_everywhere.app_callbacks.subprocess.run',
                      return_value=Mock(returncode=0, stdout=b'ready\n'))
        check.start()
        self.addCleanup(check.stop)

    def receiver(self):
        return AppCallbacks(BUNDLE, clock=monotonic, ttl=5)

    def test_task_and_project_acknowledgments_share_one_shot_parser(self):
        for kind in ('task', 'project'):
            with self.subTest(kind=kind), self.receiver() as receiver:
                address = receiver.address(token_hex(32))
                prepared = (prepare_add(FIELDS, DESTINATION, address) if kind == 'task'
                            else prepare_project_add(FIELDS, None, address))
                attempt_type = AddAttempt if kind == 'task' else ProjectAttempt
                attempt = attempt_type(prepared, WritePolicy(True), ttl=5)
                receiver.attach(attempt)
                sender = Mock()
                attempt.dispatch_once(sender, execution='execute')
                callbacks = parse_qs(urlsplit(prepared.url).query)
                self.assertEqual(callbacks['x-success'], [address.url('success')])
                self.assertTrue(address.url('success').startswith('things3everywhere-callback://ack/'))
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
                    channel.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)
                    endpoint = str(receiver.directory / 'ack')
                    channel.sendto(b'x' * 4097, endpoint)
                    channel.sendto(f"/things-callback/{'0'*64}/cancel".encode(), endpoint)
                    channel.sendto((address.path('success') + '?x-things-id=synthetic-owned').encode(), endpoint)
                outcome = receiver.wait()
                self.assertEqual((outcome.event, outcome.task_id), ('success', 'synthetic-owned'))
                with self.assertRaises(BridgeError) as rejected:
                    attempt.dispatch_once(sender, execution='execute')
                self.assertEqual(rejected.exception.code, 'REQUEST_CONSUMED')
                sender.assert_called_once_with(prepared.url)
            self.assertFalse(receiver.directory.exists())

    def test_expired_attempt_forgets_socket_and_cannot_redispatch(self):
        clock = Mock(return_value=0)
        with AppCallbacks(BUNDLE, clock=clock, ttl=1) as receiver:
            address = receiver.address(token_hex(32))
            attempt = AddAttempt(prepare_add(FIELDS, DESTINATION, address), WritePolicy(True), ttl=1, clock=clock)
            receiver.attach(attempt)
            sender = Mock()
            attempt.dispatch_once(sender, execution='execute')
            clock.return_value = 1
            result = receiver.wait()
            self.assertEqual((result.outcome, result.event), ('unknown', 'timeout'))
            with self.assertRaises(BridgeError) as rejected:
                attempt.dispatch_once(sender, execution='execute')
            self.assertEqual(rejected.exception.code, 'REQUEST_CONSUMED')
            sender.assert_called_once()
        self.assertFalse(receiver.directory.exists())

    def test_missing_helper_stops_creation_before_dispatch(self):
        sender = Mock()
        with patch.dict(os.environ, {'THINGS_CALLBACK_APP': BUNDLE}), patch(
            'things3_everywhere.app_callbacks.subprocess.run', side_effect=FileNotFoundError,
        ), patch('things3_everywhere.url_creation.LoopbackCallbacks') as fallback:
            transport = ProjectURLTransport(WritePolicy(True), validate_destination=lambda *_: {
                **DESTINATION, 'status': 'open',
            }, run=sender)
            with self.assertRaises(BridgeError) as rejected:
                transport.create_task(FIELDS, DESTINATION, execution='execute')
            self.assertEqual(rejected.exception.code, 'CALLBACK_UNAVAILABLE')
            fallback.assert_not_called()
        sender.assert_not_called()
