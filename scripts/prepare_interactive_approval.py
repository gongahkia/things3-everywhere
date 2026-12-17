"""Prepare, but never start, a genuine interactive Codex synthetic approval probe.

No global registration, production imports, approval responses or Things access.
The server runs with an empty environment in a restricted macOS sandbox.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = '''# Synthetic approval experiment — Tranche 37C

Start idle. Do not call run_case on startup. Each fresh human request authorizes
one invocation for that scenario only. Never retry or advance automatically,
including after cancellation, expiry, a failed test or an uncertain result.

Wait until the invocation returns its FINAL server result. If the execution
interface returns "Script running with cell ID ...", use the wait tool on that
SAME cell ID until it completes. Waiting is not another run_case invocation.
Do not finish the turn while the tool or an elicitation is pending. Do not report
"started" as completion. If the host interrupts the turn, report interruption
when possible, then wait for a fresh human request; never recreate the request.

Report test_status, actual client_action, outcome, attempt_id, elicitation_id,
attempt_action_delta and cumulative mock_actions. A test pass only validates the
protocol result. Never assert a visible prompt or physical choice from logs alone.
Ask the human to describe the displayed proposal and the control they physically
selected. Keep outer tool-call permission separate from inner form elicitation.
Only the physical human may answer either UI. Never use scripts, shell, computer
use, another agent, approval arguments or chat text to manufacture a response.

The four attended requests, each made separately by the human, are:
1. Run decline once — physically Decline the server form.
2. Run cancel once — physically cancel/dismiss the server form.
3. Run accept once — physically set confirm=true and accept the server form.
4. Run second_request once — after a passing accept, physically Decline a NEW form.
Stop after every final result. Do not infer the next request from this list.
If the UI provides no distinct Decline/Cancel controls, report that limitation.
No real task backend exists. No production writes or registration changes.
'''


def prepare():
    if sys.platform != 'darwin' or not shutil.which('sandbox-exec'):
        raise RuntimeError('macOS sandbox-exec required; no unsandboxed fallback')
    codex = shutil.which('codex')
    if not codex:
        raise RuntimeError('Installed Codex CLI required')
    config_path = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'config.toml'
    before = config_path.read_bytes() if config_path.exists() else b''
    config = tomllib.loads(before.decode())
    folder = Path(tempfile.mkdtemp(prefix='things37c-interactive-')).resolve()
    folder.chmod(0o700)
    fixture = folder / 'server.py'
    shutil.copyfile(ROOT / 'tests/interactive_approval_server.py', fixture)
    (folder / 'AGENTS.md').write_text(ORCHESTRATION)
    (folder / 'Human checklist.txt').write_text(
        'TRANCHE 37C — HUMAN OBSERVATION REQUIRED\n'
        'Opening the launcher starts Codex idle; it must not call run_case yet.\n'
        'Request one scenario at a time, following AGENTS.md in this directory.\n'
        'For each: record attempt/elicitation IDs, visible title/operation/Inbox, '
        'exact labels shown, your physical choice, and final server result.\n'
        'Please attach a cropped screenshot of the server proposal when possible; '
        'a generic tool permission screen is a separate observation.\n'
        'If no server form appears or a result arrives without your choice, stop.\n'
        'Do not use remembered/session-wide choices. Do not auto-advance.\n'
        'Protocol status alone cannot establish physical human interaction.\n')
    (folder / 'Human observations.txt').write_text(
        'UNFILLED — NOT HUMAN UI EVIDENCE\n'
        'For each separately requested attempt, record:\n'
        'case / attempt_id / elicitation_id:\n'
        'outer tool permission shown, and choice made:\n'
        'inner server proposal actually visible (operation/title/Inbox/ONE action):\n'
        'visible Accept/Decline/Cancel labels or keys:\n'
        'physical choice made, by the human:\n'
        'screenshot supplied (prefer cropped proposal, without unrelated content):\n'
        'test_status / client_action / outcome / attempt_action_delta / mock_actions:\n'
        'any remembered choice, unsolicited result, interruption or missing form:\n'
        'For second_request: was a NEW form visible after the passing accept?\n')
    events = folder / 'events.jsonl'
    events.touch(mode=0o600)
    python = Path(sys._base_executable).resolve()
    runtime = python.parent.parent
    profile = folder / 'server.sb'
    # Block home/repository contents except the Python runtime. The fixture has
    # no general file/command interface; only its synthetic event log is writable.
    profile.write_text(f'''(version 1)
(allow default)
(deny network*)
(deny appleevent-send)
(deny process-exec (require-not (literal {json.dumps(str(python))})))
(deny file-read* (require-all (subpath {json.dumps(str(Path.home()))})
    (require-not (subpath {json.dumps(str(runtime))}))))
(deny file-read* (subpath {json.dumps(str(ROOT))}) (subpath "/Library/Keychains")
    (subpath "/Applications") (subpath "/System/Applications"))
(deny file-write* (require-not (literal {json.dumps(str(events))})))
''')
    server_args = ['-i', '/usr/bin/sandbox-exec', '-f', str(profile),
                   str(python), '-I', '-B', '-u', str(fixture), str(events)]
    command = [codex, '--no-daemon', '--no-alt-screen', '-C', str(folder),
               '--sandbox', 'read-only', '--ask-for-approval', 'on-request']
    for name in config.get('mcp_servers', {}):
        if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
            raise RuntimeError('Unsupported configured server name; no unsafe override fallback')
        command += ['-c', f'mcp_servers.{name}.enabled=false']
    for name in config.get('plugins', {}):
        if '.' in name:
            raise RuntimeError('Unsupported configured plugin name; no unsafe override fallback')
        command += ['-c', f'plugins.{name}.enabled=false']
    overrides = {
        'features.apps': 'false', 'analytics.enabled': 'false', 'feedback.enabled': 'false',
        'approvals_reviewer': '"user"',
        'mcp_servers.things37c_interactive.command': '"/usr/bin/env"',
        'mcp_servers.things37c_interactive.args': json.dumps(server_args),
        'mcp_servers.things37c_interactive.enabled': 'true',
        'mcp_servers.things37c_interactive.required': 'true',
        'mcp_servers.things37c_interactive.tool_timeout_sec': '180',
        'mcp_servers.things37c_interactive.default_tools_approval_mode': '"prompt"',
    }
    for key, value in overrides.items():
        command += ['-c', f'{key}={value}']
    command += [ORCHESTRATION + '\nFor this startup turn only: state that you are ready, '
                'without invoking any tool. Wait for the human to explicitly request one scenario.']
    launcher = folder / 'Start approval probe.command'
    metadata = {'codex_version': subprocess.check_output([codex, '--version'], text=True).strip(),
                'fixture_version': 'tranche37c_probe_v2_not_production',
                'config_sha256_before': hashlib.sha256(before).hexdigest(),
                'server_sha256': hashlib.sha256(fixture.read_bytes()).hexdigest(),
                'state': 'preparing_not_launched', 'human_ui_evidence': 'pending',
                'launcher': str(launcher), 'events': str(events),
                'server_command': ['/usr/bin/env', *server_args]}
    (folder / 'experiment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    # Validate Python startup and file isolation without any approval response.
    check = subprocess.run(['/usr/bin/env', '-i', '/usr/bin/sandbox-exec', '-f', str(profile),
                            str(python), '-I', '-B', '-c',
                            'import json,hashlib,select,time,os,socket,subprocess\n'
                            'assert "SYNTHETIC_SECRET_SENTINEL" not in os.environ\n'
                            f'try:\n open({str(ROOT / "pyproject.toml")!r}).read(1)\n'
                            'except PermissionError:\n pass\nelse:\n raise SystemExit("repository readable")\n'
                            'try:\n socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("127.0.0.1", 9))\n'
                            'except PermissionError:\n pass\nelse:\n raise SystemExit("network available")\n'
                            'try:\n subprocess.run(["/usr/bin/true"], check=True)\n'
                            'except PermissionError:\n pass\nelse:\n raise SystemExit("child execution available")\n'
                            'print("runtime-ready")'],
                           env={**os.environ, 'SYNTHETIC_SECRET_SENTINEL': 'fictional'},
                           capture_output=True, text=True, timeout=10)
    if check.returncode or check.stdout.strip() != 'runtime-ready':
        raise RuntimeError('Synthetic sandbox startup failed; do not launch or weaken isolation')
    messages = [
        {'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25',
         'capabilities': {}, 'clientInfo': {'name': 'preparation-no-human', 'version': '1'}}},
        {'id': 2, 'method': 'tools/list'},
    ]
    smoke = subprocess.run(['/usr/bin/env', *server_args],
                           input=''.join(json.dumps({'jsonrpc': '2.0', **m}) + '\n' for m in messages),
                           capture_output=True, text=True, timeout=10)
    replies = [json.loads(line) for line in smoke.stdout.splitlines()]
    if (smoke.returncode or len(replies) != 2 or
            replies[0]['result']['serverInfo']['name'] != 'things37c-fictional-only' or
            [t['name'] for t in replies[1]['result']['tools']] != ['run_case']):
        raise RuntimeError('Fixture handshake/inventory check failed; no interactive launch')
    events.rename(folder / 'preflight-events.jsonl')
    events.touch(mode=0o600)
    metadata['preparation_checks'] = ['runtime', 'repository_denied', 'network_denied',
                                     'child_execution_denied', 'environment_scrubbed',
                                     'handshake', 'tool_inventory']
    metadata.update(preparation_scenario_calls=0, preparation_elicitation_responses_sent=0,
                    initial_behavior='idle_waiting_for_explicit_human_scenario_request')
    (folder / 'experiment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    after = config_path.read_bytes() if config_path.exists() else b''
    if before != after:
        raise RuntimeError('Configuration changed during preparation; inspect before proceeding')
    launcher.write_text('#!/bin/zsh\nset -eu\nexport THINGS_ALLOW_WRITES=false\ncd ' +
                        shlex.quote(str(folder)) + '\nexec ' + shlex.join(command) + '\n')
    launcher.chmod(0o700)
    metadata['state'] = 'prepared_not_launched'
    (folder / 'experiment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    return metadata


if __name__ == '__main__':
    print(json.dumps(prepare(), indent=2))
