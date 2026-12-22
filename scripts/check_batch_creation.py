"""Synthetic MCP batch checks; every execution uses the fake server, never Things."""
import argparse
import json
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require
from things3_everywhere.diagnostics import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]


async def check(enabled=False, failure=None):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'tests/fake_server.py')],
        cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false',
                           'TEST_ENABLE_FAKE_WRITES': 'true' if enabled else 'false',
                           'TEST_BATCH_FAILURE_AT': str(failure) if failure else ''})
    with anyio.fail_after(30), open(os.devnull, 'w') as stderr:
        async with stdio_client(params, errlog=stderr) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                require(len((await session.list_tools()).tools) == 35)
                info = await call(session, 'things_server_info', {'compact': True})
                require(info['schema_version'] == SCHEMA_VERSION)
                require(info['writes_enabled'] is enabled)
                request = {'tasks': [
                    {'fields': {'title': 'Synthetic batch one', 'notes': 'Exact 雪', 'tags': ['Example'], 'deadline': '2032-02-29'}},
                    {'fields': {'title': 'Synthetic batch two'}, 'destination': {'kind': 'project', 'id': 'project-a'}},
                    {'fields': {'title': 'Synthetic batch three'}}]}
                preview = await call(session, 'things_create_tasks', request)
                require(preview['outcome'] == 'preview' and preview['mutated'] is False)
                require([i['creation_backend'] for i in preview['items']] == ['applescript', 'things_url', 'applescript'])
                require(preview['execution_blockers'] == ([] if enabled else ['READ_ONLY']))
                result = await session.call_tool('things_create_tasks', {**request, 'execution': 'execute'})
                body = result.structuredContent
                if not enabled:
                    require(result.isError and body['outcome'] == 'rejected_before_dispatch')
                    require(body['attempted_count'] == 0 and body['mutated'] is False)
                elif failure:
                    require(result.isError and body['outcome'] == 'stopped')
                    require([i['outcome'] for i in body['items']] == ['verified', 'accepted_unverified', 'not_attempted'])
                    require(body['verified_count'] == 1 and body['attempted_count'] == 2)
                    require(body['items'][1]['receipt']['error']['id'] == 'synthetic-new-2')
                else:
                    require(not result.isError and body['outcome'] == 'verified')
                    require(body['verified_count'] == body['attempted_count'] == 3)
                    require(len({i['receipt']['id'] for i in body['items']}) == 3)
                if not enabled:
                    malformed = {'tasks': [{'fields': {'title': 'Synthetic', 'reminder': '9:00'}}]}
                    result = await session.call_tool('things_create_tasks', malformed)
                    require(result.isError and result.structuredContent['items'][0]['error']['code'] == 'UNSUPPORTED_FIELD')
                    for tasks in ([], [{}] * 6):
                        result = await session.call_tool('things_create_tasks', {'tasks': tasks})
                        require(result.isError and result.structuredContent['error']['code'] == 'INVALID_INPUT')


async def run():
    report = {'source': 'synthetic', 'status': 'FAIL', 'schema_version': SCHEMA_VERSION,
              'tools': 35, 'operations': 75, 'real_creation_attempts': 0}
    try:
        await check()
        await check(True)
        await check(True, 2)
        report.update(status='PASS', disabled_policy=True, sequential_verified=True,
                      partial_failure_stopped=True, receivers_bound=0)
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
