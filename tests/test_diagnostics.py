import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.diagnostics import RuntimeInfo, SCHEMA_VERSION
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.server import tool_result
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch
from test_handoff import ManualAdapter


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        mock = patch("things3_everywhere.diagnostics.find_app", side_effect=BridgeError("APP_NOT_FOUND", "Synthetic absence"))
        mock.start()
        self.addCleanup(mock.stop)

    def test_identity_policy_privacy_and_no_task_reads(self):
        for enabled in (True, False):
            adapter = Mock()
            service = ThingsService(adapter, WritePolicy(enabled))
            with patch('things3_everywhere.diagnostics.find_app', return_value=Path('/private/SECRET.app')):
                first, failed = dispatch(service, 'things_server_info', {})
                second = service.server_info()
            self.assertFalse(failed)
            self.assertEqual(first['instance_id'], second['instance_id'])
            self.assertEqual(first['writes_enabled'], enabled)
            self.assertEqual(first['schema_version'], SCHEMA_VERSION)
            self.assertEqual(first['capabilities']['creation_routing'],
                             {'Inbox': 'applescript', 'project': 'things_url', 'area': 'things_url_title_only'})
            self.assertEqual(first['capabilities']['creation_acceptance']['project_title_only'],
                             'integrated_live_pass_after_readonly_reconciliation')
            self.assertEqual(first['capabilities']['creation_fields'], ['title', 'notes', 'tags', 'deadline', 'when', 'checklist'])
            self.assertEqual(first['capabilities']['creation_notes_limits'], {'Inbox': 20000, 'project': 10000, 'area': 10000})
            self.assertEqual(first['capabilities']['project_optional_fields'], 'combined_fields_live_pass')
            self.assertEqual(first['capabilities']['area_optional_fields'], 'preview_only_unverified')
            self.assertEqual(first['capabilities']['creation_acceptance']['area'], 'tranche32_title_only')
            self.assertEqual(first['capabilities']['creation_acceptance']['project_combined_fields'], 'integrated_live_pass')
            self.assertEqual(first['handoffs']['ttl_seconds'], 900)
            self.assertEqual(first['handoffs']['capacity'], 32)
            adapter.assert_not_called()
            self.assertEqual(adapter.mock_calls, [])
            for secret in ('SECRET', str(Path.home()), 'session_id', 'Original notes', 'token'):
                self.assertNotIn(secret, json.dumps(first))
            self.assertNotEqual(first['instance_id'], ThingsService(Mock()).server_info()['instance_id'])

    def test_compact_diagnostics_skip_catalog_and_keep_runtime_evidence(self):
        for enabled in (False, True):
            service = ThingsService(Mock(), WritePolicy(enabled), approved_creation=enabled)
            full = service.server_info()
            self.assertIn('operation_capabilities', full['capabilities'])
            with patch('things3_everywhere.diagnostics.operation_capabilities') as catalog:
                info, failed = dispatch(service, 'things_server_info', {'compact': True})
                catalog.assert_not_called()
            self.assertFalse(failed)
            self.assertEqual(set(info), set(full) - {'capabilities'})
            for key in info.keys() - {'uptime_seconds'}:
                self.assertEqual(info[key], full[key])
            self.assertEqual(info['approved_creation']['enabled'], enabled)
            self.assertEqual(service.adapter.mock_calls, [])
            result = tool_result(info, False)
            self.assertEqual(json.loads(result.content[0].text), result.structuredContent)
            self.assertLess(len(result.model_dump_json(by_alias=True, exclude_none=True).encode()), 4096)

    def test_compact_is_a_strict_boolean(self):
        service = ThingsService(Mock())
        for invalid in (1, 'true', None, []):
            body, failed = dispatch(service, 'things_server_info', {'compact': invalid})
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_INPUT')
            with self.assertRaises(BridgeError):
                service.server_info(compact=invalid)

    def test_missing_and_unsupported_app_are_sanitized(self):
        service = ThingsService(Mock())
        for code in ('APP_NOT_FOUND', 'MACOS_REQUIRED'):
            with patch('things3_everywhere.diagnostics.find_app', side_effect=BridgeError(code, '/PRIVATE')):
                result = service.server_info()
            self.assertEqual(result['things'], {'detected': False, 'error_code': code})
            self.assertNotIn('PRIVATE', json.dumps(result))

    def test_startup_evidence_is_frozen_and_disk_drift_explicit(self):
        with patch('things3_everywhere.diagnostics.source_hash', return_value='first'), patch(
                'things3_everywhere.diagnostics.revision', return_value={'commit': 'a' * 40}):
            service = ThingsService(Mock())
        with patch('things3_everywhere.diagnostics.source_hash', return_value='changed'):
            result = service.server_info()
        self.assertTrue(result['source']['disk_changed_since_start'])
        self.assertEqual(result['source']['disk_hash_at_start'], 'first')
        self.assertEqual(result['source']['revision_at_start'], {'commit': 'a' * 40})
        self.assertIn('not_loaded_code', result['source']['evidence'])

    def test_diagnostics_count_only_live_sessions_without_consuming(self):
        service = ThingsService(ManualAdapter())
        now = 0
        service.handoffs.clock = lambda: now
        proposal = service.prepare_manual_change('synthetic-a', 'rename', 'Synthetic')
        self.assertEqual(service.server_info()['handoffs']['active_sessions'], 1)
        self.assertNotIn(proposal['session_id'], json.dumps(service.server_info()))
        now = 901
        self.assertEqual(service.server_info()['handoffs']['active_sessions'], 0)
        result = service.verify_manual_change(proposal['session_id'])
        self.assertEqual(result['reason'], 'SESSION_EXPIRED')
        self.assertIn('new baseline', result['recovery'])
        self.assertEqual(service.handoffs._sessions, {})

    def test_launcher_missing_venv_is_sanitized(self):
        with tempfile.TemporaryDirectory() as folder:
            scripts = Path(folder) / 'scripts'
            scripts.mkdir()
            script = scripts / 'run_mcp.sh'
            script.write_bytes(Path('scripts/run_mcp.sh').read_bytes())
            result = subprocess.run(['sh', str(script)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stderr)['error']['code'], 'EXECUTABLE_MISSING')
        self.assertNotIn(folder, result.stderr)
        self.assertEqual(result.stdout, '')

    def test_health_without_app_reads_no_tasks(self):
        with tempfile.TemporaryDirectory() as folder:
            for flags in ([], ['--compact']):
                result = subprocess.run([sys.executable, '-m', 'things3_everywhere.cli', 'health', *flags],
                    env={**os.environ, 'THINGS_ALLOW_WRITES': 'true', 'THINGS_APP_PATH': folder + '/Absent.app'},
                    capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 1)
                body = json.loads(result.stdout)
                self.assertEqual('capabilities' in body, not flags)
                self.assertFalse(body['writes_enabled'])
                self.assertTrue(body['configured_writes_enabled'])
                self.assertEqual(body['handoffs']['active_sessions'], 0)
                self.assertNotIn(folder, result.stdout + result.stderr)

    def test_bootstrap_rejects_unsupported_runtime_and_missing_dependencies(self):
        from things3_everywhere import bootstrap
        for runtime, missing, expected in (((3, 10), False, 'PYTHON_INCOMPATIBLE'),
                                            ((3, 11), True, 'DEPENDENCIES_MISSING')):
            with patch.object(bootstrap.sys, 'version_info', runtime), patch.object(
                    bootstrap.importlib.metadata, 'version', side_effect=ImportError('PRIVATE')), patch(
                    'sys.stderr') as stderr:
                with self.assertRaises(SystemExit):
                    bootstrap.main()
                text = ''.join(call.args[0] for call in stderr.write.call_args_list)
                self.assertEqual(json.loads(text)['error']['code'], expected)
                self.assertNotIn('PRIVATE', text)

    def test_setup_apply_is_local_read_only_and_live_is_opt_in(self):
        from scripts import setup
        args = type('Args', (), {'apply': True, 'live': False})()
        with patch.object(setup.sys, 'platform', 'darwin'), patch.object(
                setup.shutil, 'which', return_value='synthetic-uv'), patch.object(
                setup.argparse.ArgumentParser, 'parse_args', return_value=args), patch.object(
                setup.subprocess, 'run', return_value=type('Result', (), {'returncode': 0})()) as run, patch('sys.stdout'):
            self.assertEqual(setup.main(), 0)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(commands[0][:3], ['uv', 'sync', '--frozen'])
        self.assertEqual(commands[0][-1], Path('.python-version').read_text().strip())
        self.assertEqual(len(commands), 3)
        self.assertEqual(commands[1][-2:], ['health', '--compact'])
        self.assertEqual(commands[-1][-1], '--fake')
        for call in run.call_args_list:
            self.assertEqual(call.kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertNotIn('codex', call.args[0])

    def test_bootstrap_checks_all_pinned_runtime_dependencies(self):
        import tomllib
        from things3_everywhere.bootstrap import REQUIRED_PACKAGES
        manifest = tomllib.loads(Path('pyproject.toml').read_text())
        self.assertCountEqual(manifest['project']['dependencies'],
                              [f'{name}=={version}' for name, version in REQUIRED_PACKAGES])

    def test_diagnostic_schema_rejects_private_extra_arguments(self):
        service = ThingsService(Mock())
        result, failed = dispatch(service, 'things_server_info', {'notes': 'PRIVATE_SENTINEL'})
        self.assertTrue(failed)
        self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        self.assertNotIn('PRIVATE_SENTINEL', json.dumps(result))
