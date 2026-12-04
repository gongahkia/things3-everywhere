"""Opt-in, nonmutating installed-Codex probe using an isolated synthetic MCP.

No model turn, Things connection, credential enrollment or config write occurs.
App-server responses are scripted transport tests, never human approval evidence.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile
import time
import tomllib


ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, process):
        self.process = process
        self.sequence = 0
        self.requests = {}
        self.elicitations = []
        self.action = 'decline'
        self.reader = asyncio.create_task(self.read())

    async def send(self, value):
        self.process.stdin.write((json.dumps({'jsonrpc': '2.0', **value}) + '\n').encode())
        await self.process.stdin.drain()

    async def read(self):
        while line := await self.process.stdout.readline():
            value = json.loads(line)
            if value.get('method') == 'mcpServer/elicitation/request':
                self.elicitations.append(value['params'])
                await self.send({'id': value['id'], 'result': {
                    'action': self.action,
                    'content': {'confirm': True} if self.action == 'accept' else None,
                }})
            elif 'id' in value and value['id'] in self.requests:
                self.requests.pop(value['id']).set_result(value)
        for future in self.requests.values():
            if not future.done():
                future.set_exception(RuntimeError('Codex transport closed before response'))

    async def call(self, method, params):
        self.sequence += 1
        future = asyncio.get_running_loop().create_future()
        self.requests[self.sequence] = future
        await self.send({'id': self.sequence, 'method': method, 'params': params})
        response = await asyncio.wait_for(future, 45)
        if 'error' in response:
            raise RuntimeError(f'{method}: {response["error"]}')
        return response['result']


async def probe(mode='prompt'):
    executable = shutil.which('codex')
    if executable is None:
        raise RuntimeError('Codex CLI unavailable')
    config_file = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'config.toml'
    before = config_file.read_bytes() if config_file.exists() else b''
    config = tomllib.loads(before.decode())
    command = [executable, 'app-server', '--stdio']
    # Override every configured external server before starting any thread.
    for name in config.get('mcp_servers', {}):
        if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
            raise RuntimeError('Unsupported configured server name; refusing unsafe overrides')
        command += ['-c', f'mcp_servers.{name}.enabled=false']
    for name in config.get('plugins', {}):
        if '.' in name:
            raise RuntimeError('Unsupported configured plugin name; refusing unsafe overrides')
        command += ['-c', f'plugins.{name}.enabled=false']
    command += ['-c', 'features.apps=false', '-c', 'analytics.enabled=false',
                '-c', 'feedback.enabled=false', '-c', 'mcp_servers.things37_probe.enabled=true',
                '-c', f'mcp_servers.things37_probe.command={json.dumps(str(ROOT / ".venv/bin/python"))}',
                '-c', f'mcp_servers.things37_probe.args={json.dumps([str(ROOT / "tests/approval_probe_server.py")])}',
                '-c', f'mcp_servers.things37_probe.default_tools_approval_mode={json.dumps(mode)}',
                '-c', 'mcp_servers.things37_probe.required=true']
    with tempfile.TemporaryDirectory(prefix='things37-client-') as folder, tempfile.TemporaryFile() as errors:
        process = await asyncio.create_subprocess_exec(
            *command, cwd=folder, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=errors,
            env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        client = Client(process)
        try:
            version = await client.call('initialize', {
                'clientInfo': {'name': 'things37_synthetic_probe', 'version': '1'},
                'capabilities': {'experimentalApi': True},
            })
            await client.send({'method': 'notifications/initialized'})
            thread = await client.call('thread/start', {
                'cwd': folder, 'ephemeral': True, 'approvalPolicy': 'on-request',
                'sandbox': 'read-only', 'environments': [],
            })
            thread_id = thread['thread']['id']
            observed = []
            for _ in range(40):
                statuses = await client.call('mcpServerStatus/list', {'threadId': thread_id})
                observed = sorted(row['name'] for row in statuses['data']
                                  if row.get('runtimeStatus') != 'disabled')
                if any(row['name'] == 'things37_probe' and row.get('runtimeStatus') == 'connected'
                       for row in statuses['data']):
                    break
                await asyncio.sleep(0.25)
            if observed != ['things37_probe']:
                raise RuntimeError(f'Unexpected MCP inventory {[(r["name"], r.get("runtimeStatus")) for r in statuses["data"]]}; refusing to call tools')
            cases = []
            for action in (None, 'decline', 'cancel', 'accept'):
                client.action = action
                started = time.monotonic()
                result = await client.call('mcpServer/tool/call', {
                    'threadId': thread_id, 'server': 'things37_probe', 'tool': 'probe',
                    'arguments': {'title': 'Buy milk', 'elicit': action is not None},
                })
                body = result['structuredContent']
                assert body['mutated'] is False and body['authorization_granted'] is False
                assert body['received_params']['arguments'] == {'title': 'Buy milk', 'elicit': action is not None}
                if action is not None:
                    assert body['elicitation_response']['action'] == action
                cases.append({'action': action or 'direct_call',
                              'latency_ms': round((time.monotonic() - started) * 1000, 3),
                              'response_bytes': len(json.dumps(result).encode()),
                              'received_param_keys': sorted(body['received_params']),
                              'received_meta_keys': sorted(body['received_params'].get('_meta', {})),
                              'elicitation_response': body.get('elicitation_response'),
                              'client_capabilities': body['client_capabilities'],
                              'authorization_granted': False})
            assert len(client.elicitations) == 3
            assert all(e['mode'] == 'form' for e in client.elicitations)
            after = config_file.read_bytes() if config_file.exists() else b''
            assert after == before
            return {'status': 'PASS', 'approval_mode': mode, 'client': version['userAgent'], 'connected_servers': observed,
                    'tool_calls': len(cases), 'cases': cases,
                    'elicitation_requests': len(client.elicitations),
                    'human_ui_acceptance': 'NOT_TESTED', 'model_turns': 0,
                    'config_sha256': hashlib.sha256(before).hexdigest(),
                    'config_unchanged': after == before,
                    'things_access': False, 'mutated': False}
        finally:
            if process.returncode is None:
                process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                process.kill()
                await process.wait()
            client.reader.cancel()
            if process.returncode:
                errors.seek(0)
                print('Codex subprocess stopped; diagnostics suppressed.', file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic-client', action='store_true', required=True)
    parser.add_argument('--approval-mode', choices=('auto', 'prompt', 'writes', 'approve'), default='prompt')
    args = parser.parse_args()
    result = asyncio.run(probe(args.approval_mode))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
