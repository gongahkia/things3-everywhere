"""Native startup and contract regressions after removing the optional helper."""
from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest
from unittest.mock import patch

from things3_everywhere import cli
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.safety import WritePolicy
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]


class NativeMcpStartupTests(unittest.TestCase):
    def test_cli_preserves_core_commands_and_rejects_removed_route_before_startup(self):
        for arguments, expected in ((['--help'], 0), (['shortcuts-read', '--status'], 2)):
            with self.subTest(arguments=arguments), patch.object(
                    sys, 'argv', ['things3-everywhere', *arguments]), patch.object(
                    cli, 'live_service', side_effect=AssertionError('Unexpected runtime startup')):
                output, errors = io.StringIO(), io.StringIO()
                with redirect_stdout(output), redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
                    cli.main()
                self.assertEqual(caught.exception.code, expected)
                usage = output.getvalue() + errors.getvalue()
                self.assertIn('{health,doctor,call,plan,apply,session,approval,token,guide,watch,autostart,review-build,digest}', usage)
                self.assertNotIn('shortcuts-read', usage)

    def test_production_bootstrap_needs_no_shortcuts_import_process_or_permission(self):
        program = textwrap.dedent('''
            from importlib.abc import MetaPathFinder
            import json
            import sys
            from unittest.mock import patch

            class RejectShortcutsImports(MetaPathFinder):
                def find_spec(self, fullname, path=None, target=None):
                    if fullname.startswith('things3_everywhere.shortcuts_'):
                        raise AssertionError('Removed helper import attempted')

            sys.meta_path.insert(0, RejectShortcutsImports())
            with patch('subprocess.Popen', side_effect=AssertionError('Unexpected process or permission request')), \\
                 patch('subprocess.run', side_effect=AssertionError('Unexpected process or permission request')):
                from things3_everywhere import bootstrap, diagnostics, server
                from things3_everywhere.errors import BridgeError
                with patch.object(diagnostics, 'revision', return_value=None), \\
                     patch.object(diagnostics, 'find_app', side_effect=BridgeError('APP_NOT_FOUND', 'Synthetic absence')), \\
                     patch.object(server.anyio, 'run') as serve:
                    bootstrap.main()
                    serve.assert_called_once()
                    service = serve.call_args.args[1]
                    server.build_server(service)
                    info = service.server_info()
                assert not any(name.startswith('things3_everywhere.shortcuts_') for name in sys.modules)
                assert 'shortcuts' not in info['capabilities']
                print(json.dumps({'schema': info['schema_version'], 'writes': info['writes_enabled'],
                    'tools': len(info['capabilities']['operation_capabilities']['tools'])}))
        ''')
        result = subprocess.run([sys.executable, '-c', program], cwd=ROOT,
            capture_output=True, text=True, timeout=15,
            env={**os.environ, 'THINGS_ALLOW_WRITES': 'false', 'THINGS_BRIDGE_CHECKOUT': str(ROOT),
                 'THINGS_CALLBACK_APP': str(ROOT / 'missing-helper.app')})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(json.loads(result.stdout), {'schema': 'tranche39.2', 'writes': False, 'tools': 35})

    def test_tranche26_contracts_preserved_except_authorized_extensions(self):
        self.assertEqual(len(TOOL_DEFINITIONS), 35)
        from contract_fixture import before_manual_clear, before_project_fields, before_project_fields_capabilities
        definitions = before_manual_clear(before_project_fields(TOOL_DEFINITIONS))
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         '50e71bef9f1efb84d75aa66f0a3e9a73948832cc30ab14f102d056fda3352e69')
        from contract_fixture import before_move_capabilities, before_area_capabilities
        capabilities = before_move_capabilities(before_project_fields_capabilities(before_area_capabilities(operation_capabilities(WritePolicy(False)))))
        self.assertEqual(len(capabilities['operations']), 59)
        for step in ('prepare', 'reveal', 'verify'):
            constraints = capabilities['operations']['manual.' + step]['constraints']
            constraints['operations'].remove('clear_deadline')
            constraints['operations'].remove('cancel')
            descriptor = capabilities['operations']['manual.' + step]
            self.assertEqual(descriptor['evidence_scope'], 'history_clear_cancel_mocked')
            descriptor['evidence_scope'] = 'historical_rename_notes_deadline_and_formal_completion_handoffs'
        self.assertEqual(capabilities['operations']['unsupported.clear_deadline']['constraints'].pop('scope'),
                         'automatic_only')
        self.assertEqual(capabilities['operations']['unsupported.cancel']['constraints'].pop('scope'),
                         'automatic_only')
        self.assertEqual(sha256(json.dumps(capabilities, sort_keys=True).encode()).hexdigest(),
                         'de271fec526929bb3aeafc2f2e0c3e7140aa4e3733d039f518ea2bb831e77889')
        self.assertEqual(capabilities['operations']['create.scheduled']['execution_blockers'],
                         ['READ_ONLY', 'SCHEDULING_UNVERIFIED'])
        self.assertEqual(capabilities['operations']['existing.complete']['execution_blockers'],
                         ['READ_ONLY', 'RECURRENCE_UNSAFE'])
        for module in ('shortcuts_read.py', 'shortcuts_contract.py'):
            self.assertFalse((ROOT / 'src/things3_everywhere' / module).exists())
