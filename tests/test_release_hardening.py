"""Installation, standard MCP serialization and callback boundary regressions; no Things writes."""
from contextlib import redirect_stdout
from copy import deepcopy
from email.message import Message
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.url_creation import AddAttempt, CallbackAddress, LoopbackCallbacks, prepare_add
from things3_everywhere.safety import WritePolicy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_registration import inspect_registration
from declaration_manifest import manifest
from verify_release import runtime_manifest
import anyio


def setup_module():
    spec = importlib.util.spec_from_file_location('local_setup', ROOT / 'scripts/setup.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class InstallationTests(unittest.TestCase):
    def test_install_environment_is_local_despite_external_overrides(self):
        setup = setup_module()
        with patch.dict(os.environ, {'THINGS_ALLOW_WRITES': 'true', 'UV_PROJECT_ENVIRONMENT': '/external',
                                     'VIRTUAL_ENV': '/external', 'UV_PROJECT': '/elsewhere', 'UV_WORKING_DIRECTORY': '/elsewhere'}):
            env = setup.installation_env()
        self.assertEqual(env['THINGS_ALLOW_WRITES'], 'false')
        self.assertEqual(env['UV_PROJECT_ENVIRONMENT'], str(ROOT / '.venv'))
        self.assertNotIn('UV_PROJECT', env)
        self.assertNotIn('UV_WORKING_DIRECTORY', env)

    def test_preflight_does_not_spawn_or_write_and_reports_existing_install(self):
        setup = setup_module()
        for applied in (False, True):
            with self.subTest(existing=applied), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                for path in ('pyproject.toml', 'scripts/run_mcp.sh', 'uv.lock', '.python-version', 'src/things3_everywhere/bootstrap.py',
                             'src/things3_everywhere/things.applescript', 'src/things3_everywhere/workspace.applescript',
                             'src/things3_everywhere/tag_creation.applescript', 'src/things3_everywhere/area_creation.applescript'):
                    target = root / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.touch()
                (root / 'scripts/run_mcp.sh').chmod(0o755)
                if applied:
                    (root / '.venv').mkdir()
                with patch.object(setup, 'ROOT', root), patch.object(setup.sys, 'platform', 'darwin'), patch.object(
                        setup.shutil, 'which', return_value='uv'), patch.object(sys, 'argv', ['setup.py']), patch.object(
                        setup.subprocess, 'run', side_effect=AssertionError('Preflight spawned')):
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(setup.main(), 0)
                    self.assertIn('No changes applied', output.getvalue())
                    self.assertEqual((root / '.venv').exists(), applied)

    def test_missing_uv_old_python_and_incomplete_checkout_fail_before_install(self):
        setup = setup_module()
        for runtime, uv in (((3, 10), 'uv'), ((3, 11), None)):
            with patch.object(setup.sys, 'platform', 'darwin'), patch.object(setup.sys, 'version_info', runtime), patch.object(
                    setup.shutil, 'which', return_value=uv), patch.object(sys, 'argv', ['setup.py']), patch.object(
                    setup.subprocess, 'run') as run, self.assertRaises(SystemExit):
                setup.main()
            run.assert_not_called()
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, 'ROOT', Path(folder)), patch.object(
                setup.sys, 'platform', 'darwin'), patch.object(setup.shutil, 'which', return_value='uv'), patch.object(
                sys, 'argv', ['setup.py']), self.assertRaises(SystemExit):
            setup.main()

    def test_registration_fixtures_do_not_accept_stale_paths_or_enabled_writes(self):
        base = {'name': 'things3-everywhere', 'enabled': True, 'transport': {'type': 'stdio',
            'command': str(ROOT / 'scripts/run_mcp.sh'), 'args': [], 'env': {'THINGS_ALLOW_WRITES': 'false'}}}
        for legacy in (False, True):
            value = deepcopy(base)
            if legacy:
                value['transport']['command'] = str(ROOT / '.venv/bin/things3-everywhere-mcp')
            self.assertEqual(inspect_registration(value)['status'], 'PASS')
            self.assertEqual(inspect_registration(value), inspect_registration(value))
        for key, value, issue in (('command', '/old checkout/run_mcp.sh', 'LAUNCHER_PATH_MISMATCH'),
                                 ('env', {'THINGS_ALLOW_WRITES': 'true'}, 'EXPLICIT_DISABLED_WRITES_REQUIRED'),
                                 ('env', {}, 'EXPLICIT_DISABLED_WRITES_REQUIRED'),
                                 ('args', ['unexpected'], 'LAUNCHER_PATH_MISMATCH'),
                                 ('env_vars', ['THINGS_ALLOW_WRITES'], 'ADDITIONAL_ENVIRONMENT_REQUIRES_REVIEW')):
            config = deepcopy(base)
            config['transport'][key] = value
            self.assertIn(issue, inspect_registration(config)['issues'])
        self.assertEqual(inspect_registration(None)['status'], 'FAIL')

    def test_current_protocol_manifest_includes_raw_annotations_and_exact_parity(self):
        actual, details = anyio.run(runtime_manifest, str(ROOT / 'scripts/run_mcp.sh'))
        self.assertEqual(actual, manifest())
        self.assertTrue(details['raw_annotations_observed'])
        self.assertFalse(details['writes_enabled'])
        self.assertFalse(details['approved_creation_enabled'])
        tag = next(t for t in actual['tools'] if t['name'] == 'things_tag_usage')
        self.assertTrue(tag['annotations']['readOnlyHint'])
        self.assertFalse(tag['annotations']['destructiveHint'])
        self.assertEqual(actual, manifest(list(reversed(actual['tools']))))

    def test_current_guides_match_declarations_and_interpreter_pin(self):
        source = manifest()
        tools = {tool['name'] for tool in source['tools']}
        operations = source['operation_capabilities']['operations']
        for name in ('docs/mcp-assistants.md', 'docs/operations.md'):
            guide = ' '.join((ROOT / name).read_text().split())
            self.assertIn(source['schema_version'], guide)
            self.assertIn(f'{len(tools)} tools and {len(operations)} operation descriptors', guide)
        mac = (ROOT / 'docs/mac-setup.md').read_text()
        documented = {line.split('`')[1] for line in mac.splitlines() if line.startswith('| `things_')}
        self.assertEqual(documented, tools)
        self.assertIn((ROOT / '.python-version').read_text().strip(), mac)


class CallbackBoundaryTests(unittest.TestCase):
    def receiver(self):
        address = CallbackAddress(54321, 'a' * 64)
        attempt = AddAttempt(prepare_add({'title': 'Synthetic'}, {'kind': 'project', 'id': 'fixture'}, address), WritePolicy(True))
        attempt.dispatch_once(lambda _: None, execution='execute')
        factory = Mock()
        receiver = LoopbackCallbacks(attempt, server_factory=factory)
        return attempt, receiver, factory

    def test_bind_collision_is_not_attempted_and_receiver_never_retries(self):
        attempt, receiver, factory = self.receiver()
        factory.side_effect = OSError('Synthetic port collision with private data')
        with self.assertRaises(OSError):
            receiver.__enter__()
        self.assertIsNone(receiver.server)
        factory.assert_called_once()

    def test_body_transfer_and_unexpected_methods_do_not_accept_callback(self):
        for header, value in (('Content-Length', '1'), ('Transfer-Encoding', 'chunked')):
            attempt, receiver, factory = self.receiver()
            with receiver:
                handler = object.__new__(factory.call_args.args[1])
                handler.headers = Message()
                handler.headers['Host'] = attempt.prepared.callbacks.authority
                handler.headers[header] = value
                handler.client_address = ('127.0.0.1', 1234)
                handler.path = attempt.prepared.callbacks.path('success') + '?x-things-id=fixture-task'
                handler.send_response, handler.send_header, handler.end_headers = Mock(), Mock(), Mock()
                handler.do_GET()
                handler.send_response.assert_called_once_with(404)
                self.assertIsNone(attempt.result)
                self.assertFalse(hasattr(type(handler), 'do_POST'))


class LifecycleTests(unittest.TestCase):
    def test_missing_malformed_and_unknown_protocol_input_keeps_server_usable(self):
        from test_protocol import ProtocolTests
        harness = ProtocolTests('test_runtime_identity_across_stdio_restart')
        self.addCleanup(harness.doCleanups)
        harness.start()
        missing = harness.request('tools/call', {'name': 'things_get_task'})
        self.assertTrue(missing['result']['isError'])
        unknown = harness.call('not_a_tool', {})
        self.assertTrue(unknown['isError'])
        invalid = harness.call('things_server_info', {'private': 'PRIVATE_LOG_SENTINEL'})
        self.assertEqual(invalid['structuredContent']['error']['code'], 'INVALID_INPUT')
        harness.process.stdin.write('{invalid json\n')
        harness.process.stdin.flush()
        import selectors
        with selectors.DefaultSelector() as selector:
            selector.register(harness.process.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(timeout=5))
            error = json.loads(harness.process.stdout.readline())
        self.assertEqual(error.get('method'), 'notifications/message')
        self.assertEqual(error['params']['level'], 'error')
        self.assertNotIn('invalid json', json.dumps(error))
        self.assertIn('tools', harness.request('tools/list', {})['result'])

    def test_timed_out_read_subprocess_is_reaped_without_private_error_text(self):
        from things3_everywhere.transport import AppleScriptTransport
        from things3_everywhere.errors import BridgeError
        children = []
        original = subprocess.Popen

        def capture(*args, **kwargs):
            child = original(*args, **kwargs)
            children.append(child)
            return child

        def run_fixture(command, **kwargs):
            return subprocess.run([sys.executable, '-c', 'import signal; signal.pause()'], **kwargs)

        transport = AppleScriptTransport(run=run_fixture, preflight=lambda: None, timeout=0.1)
        with patch.object(subprocess, 'Popen', side_effect=capture), self.assertRaises(BridgeError) as caught:
            transport.call('get', {'id': 'fixture', 'include_notes': False})
        self.assertEqual(caught.exception.code, 'TIMEOUT')
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())

    def test_owned_server_termination_is_reaped(self):
        process = subprocess.Popen([sys.executable, '-m', 'things3_everywhere.server'], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        try:
            process.terminate()
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(stdout, b'')
            self.assertNotIn(b'Traceback', stderr)
            self.assertIsNotNone(process.poll())
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()


class NativeBoundaryTests(unittest.TestCase):
    def test_read_child_never_inherits_write_optin_even_from_enabled_policy(self):
        from things3_everywhere.transport import AppleScriptTransport
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"ok": true}', b''))
        transport = AppleScriptTransport(WritePolicy(True), preflight=lambda: None, run=run)
        transport.call('today', {'limit': 1, 'include_notes': False})
        self.assertEqual(run.call_args.kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
        self.assertFalse(json.loads(run.call_args.kwargs['input'])['include_notes'])

    def test_missing_native_resource_stops_before_dispatch(self):
        from things3_everywhere.transport import AppleScriptTransport
        from things3_everywhere.errors import BridgeError
        run = Mock()
        with tempfile.TemporaryDirectory() as folder, patch('things3_everywhere.transport.SCRIPT', Path(folder) / 'missing.applescript'):
            with self.assertRaises(BridgeError) as caught:
                AppleScriptTransport(preflight=lambda: None, run=run).call('today', {'limit': 1})
        self.assertEqual(caught.exception.code, 'SCRIPT_UNAVAILABLE')
        run.assert_not_called()

    @unittest.skipUnless(sys.platform == 'darwin', 'POSIX subprocess lifecycle control')
    def test_timeout_kills_and_reaps_owned_read_subprocess(self):
        from things3_everywhere.transport import AppleScriptTransport
        from things3_everywhere.errors import BridgeError
        original_popen = subprocess.Popen
        children = []

        def capture(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            children.append(process)
            return process

        def synthetic_run(command, **kwargs):
            # a paused synthetic process replaces osascript; it sends no Apple Events.
            return subprocess.run([sys.executable, '-c', 'import signal; signal.pause()'], **kwargs)

        transport = AppleScriptTransport(preflight=lambda: None, run=synthetic_run, timeout=0.2)
        with patch('subprocess.Popen', side_effect=capture), self.assertRaises(BridgeError) as caught:
            transport.call('today', {'limit': 1, 'include_notes': False})
        self.assertEqual(caught.exception.code, 'TIMEOUT')
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())

    def test_duplicate_content_length_cannot_consume_callback(self):
        helper = CallbackBoundaryTests()
        attempt, receiver, factory = helper.receiver()
        with receiver:
            handler = object.__new__(factory.call_args.args[1])
            handler.headers = Message()
            handler.headers['Host'] = attempt.prepared.callbacks.authority
            handler.headers['Content-Length'] = '0'
            handler.headers['Content-Length'] = '1'
            handler.client_address = ('127.0.0.1', 1234)
            handler.path = attempt.prepared.callbacks.path('success') + '?x-things-id=fixture-task'
            handler.send_response, handler.send_header, handler.end_headers = Mock(), Mock(), Mock()
            handler.do_GET()
            handler.send_response.assert_called_once_with(404)
            self.assertIsNone(attempt.result)
