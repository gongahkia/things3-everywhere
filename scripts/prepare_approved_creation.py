"""Prepare an attended Codex test using production MCP and synthetic I/O only."""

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
GUIDE = '''# Tranche 37D — synthetic backend, real human confirmations

Start idle and wait for a fresh human request. This MCP is the production server
with in-memory native/URL backends. Its production confirmation says REAL task,
but this isolated session cannot access Things. Use fictional task data only.
For adding a task, use things_create_task_approved once. Omitted destination is
Inbox; discover an exact project ID only when needed. Tags are validated by the
server. Do not call legacy execute, shell, browser, computer use or another agent.
Never answer or automate an approval form. The physical human supplies choices.
Outer permission to call the tool is separate from the server confirmation.

If exec returns a running cell ID, WAIT ON THAT SAME CELL until the final result.
Do not finish the turn while it is pending, invoke creation again, retry a
rejected/canceled/expired/uncertain request, or advance to another example.
After a final result report outcome, ID, attempt ID, MCP calls and uncertainty.
Then stop until a NEW explicit human request. Do not infer visible UI from logs.

The human will request these separately, including explicit negative controls:
Add Buy milk to Inbox.
Add Review architecture to Dev Roadmap.
Add Submit application with the Pending tag.
Add Renew passport with a December 10 deadline.
'''


def prepare():
    if sys.platform != 'darwin' or not shutil.which('sandbox-exec'):
        raise RuntimeError('macOS sandbox required; no unsafe fallback')
    codex = shutil.which('codex')
    if not codex:
        raise RuntimeError('Codex CLI missing')
    config_file = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'config.toml'
    before = config_file.read_bytes()
    config = tomllib.loads(before.decode())
    folder = Path(tempfile.mkdtemp(prefix='things37d-synthetic-')).resolve()
    folder.chmod(0o700)
    events = folder / 'events.jsonl'
    events.touch(mode=0o600)
    (folder / 'AGENTS.md').write_text(GUIDE)
    (folder / 'Human checklist.txt').write_text(
        'SYNTHETIC BACKEND ONLY. Do not use this session for real task data.\n'
        'Request one example at a time; wait for its final result.\n'
        'For tool permission, permit only this call, without remembered choices.\n'
        'For server form: True+Enter accepts; False+Enter rejects; Esc cancels.\n'
        'Record prompt count, whether exact fields/destination/defaults were visible, '
        'physical choice, final result and perceived latency.\n'
        'Please provide a cropped screenshot of the server form when possible.\n'
        'First use Buy milk with False, then separately request Buy milk with True.\n'
        'Next request another Buy milk and use False: no prior approval may apply.\n'
        'Request a separate Buy milk and press Esc. Then test the other examples, '
        'each only after a fresh human request. Stop on uncertainty.\n')
    python = Path(sys._base_executable).resolve()
    runtime = python.parent.parent
    allowed = [runtime, ROOT / 'src', ROOT / 'tests', ROOT / '.venv/lib/python3.11/site-packages']
    exclusions = '\n'.join(f'(require-not (subpath {json.dumps(str(p))}))' for p in allowed)
    profile = folder / 'synthetic.sb'
    profile.write_text(f'''(version 1)
(allow default)
(deny network*)
(deny appleevent-send)
(deny process-exec (require-not (literal {json.dumps(str(python))})))
(deny file-read* (require-all (subpath {json.dumps(str(Path.home()))}) {exclusions}))
(deny file-read* (subpath "/Applications") (subpath "/System/Applications") (subpath "/Library/Keychains"))
(deny file-write* (require-not (literal {json.dumps(str(events))})))
''')
    server_args = ['-i', '/usr/bin/sandbox-exec', '-f', str(profile), str(python), '-I', '-B',
                   str(ROOT / 'tests/approved_server.py'), str(ROOT), str(events)]
    command = [codex, '--no-daemon', '--no-alt-screen', '-C', str(folder),
               '--sandbox', 'read-only', '--ask-for-approval', 'on-request']
    for kind, entries in (('mcp_servers', config.get('mcp_servers', {})), ('plugins', config.get('plugins', {}))):
        for name in entries:
            if '.' in name or (kind == 'mcp_servers' and not re.fullmatch(r'[A-Za-z0-9_-]+', name)):
                raise RuntimeError('Unsupported configured name; no unsafe override fallback')
            command += ['-c', f'{kind}.{name}.enabled=false']
    overrides = {'features.apps': 'false', 'approvals_reviewer': '"user"',
        'analytics.enabled': 'false', 'feedback.enabled': 'false',
        'mcp_servers.things37d_synthetic.command': '"/usr/bin/env"',
        'mcp_servers.things37d_synthetic.args': json.dumps(server_args),
        'mcp_servers.things37d_synthetic.enabled': 'true',
        'mcp_servers.things37d_synthetic.required': 'true',
        'mcp_servers.things37d_synthetic.default_tools_approval_mode': '"prompt"',
        'mcp_servers.things37d_synthetic.tool_timeout_sec': '180'}
    for key, value in overrides.items():
        command += ['-c', f'{key}={value}']
    command += [GUIDE + '\nOn this startup turn, state ready without calling any tool.']
    smoke = subprocess.run(['/usr/bin/env', *server_args], input=''.join(json.dumps(x)+'\n' for x in [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25',
            'capabilities': {}, 'clientInfo': {'name': 'preparation-only', 'version': '1'}}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}}]),
        capture_output=True, text=True, timeout=15)
    rows = [json.loads(line) for line in smoke.stdout.splitlines()]
    if smoke.returncode or len(rows) != 2 or len(rows[-1]['result']['tools']) != 24:
        raise RuntimeError('Synthetic production fixture failed startup; do not launch')
    events.rename(folder / 'preflight-events.jsonl')
    events.touch(mode=0o600)
    if config_file.read_bytes() != before:
        raise RuntimeError('Persistent configuration changed; stop')
    launcher = folder / 'Start synthetic creation.command'
    launcher.write_text('#!/bin/zsh\nset -eu\nexport THINGS_ALLOW_WRITES=false\ncd ' +
                        shlex.quote(str(folder)) + '\nexec ' + shlex.join(command) + '\n')
    launcher.chmod(0o700)
    metadata = {'state': 'prepared_not_launched', 'codex': subprocess.check_output([codex, '--version'], text=True).strip(),
        'config_sha256': hashlib.sha256(before).hexdigest(), 'launcher': str(launcher),
        'events': str(events), 'things_access': False, 'automated_approval': False,
        'source_gate_overridden_only_by_test_composition': True}
    (folder / 'experiment.json').write_text(json.dumps(metadata, indent=2)+'\n')
    return metadata


if __name__ == '__main__':
    print(json.dumps(prepare(), indent=2))
