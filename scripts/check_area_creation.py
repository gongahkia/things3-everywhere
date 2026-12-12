"""Synthetic MCP native area contract; never connects to a real Things transport."""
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


async def check(enabled=False, failure=''):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'tests/fake_server.py')], cwd=str(ROOT),
        env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'true' if enabled else 'false',
             'TEST_AREA_FAILURE': failure})
    with anyio.fail_after(30), open(os.devnull, 'w') as private_stderr:
        async with stdio_client(params, errlog=private_stderr) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                require(len((await session.list_tools()).tools) == 23)
                info = await call(session, 'things_server_info', {})
                require(info['schema_version'] == SCHEMA_VERSION)
                require(len(info['capabilities']['operation_capabilities']['operations']) == 63)
                arguments = {'fields': {'title': 'Synthetic empty area'}}
                preview = await call(session, 'things_create_area', arguments)
                require(preview['outcome'] == 'preview' and preview['mutated'] is False)
                require(preview['preflight']['scanned_count'] == 0)
                require(preview['creation_backend'] == 'applescript_make_area')
                require(preview['execution_blockers'] == ([] if enabled else ['READ_ONLY']))
                result = await session.call_tool('things_create_area', {**arguments, 'execution': 'execute'})
                body = result.structuredContent
                if not enabled:
                    require(result.isError and body['error']['code'] == 'READ_ONLY')
                elif failure:
                    require(result.isError)
                    require(body['error']['outcome'] == ('unknown' if failure == 'timeout' else 'accepted_unverified'))
                    if failure == 'mismatch':
                        require(body['error']['id'] == 'created-area')
                else:
                    require(not result.isError and body['outcome'] == 'verified')
                    require(body['id'] == 'created-area' and body['area']['class_code'] == 'tsaa')
                    require(body['area']['typed_matches'] == 1 and body['area']['tags'] == [])
                    require(body['area']['direct_task_count'] == body['area']['project_count'] == 0)
                    duplicate = await call(session, 'things_create_area', arguments)
                    require(duplicate['execution_blockers'] == ['AREA_NAME_EXISTS'])
                for name in ('notes', 'tags', 'deadline', 'children', 'projects', 'when'):
                    rejected = await session.call_tool('things_create_area', {'fields': {**arguments['fields'], name: []}})
                    require(rejected.isError)


async def run():
    report = {'source': 'synthetic', 'status': 'FAIL', 'schema_version': SCHEMA_VERSION,
              'tools': 23, 'operations': 63, 'real_creation_attempts': 0, 'real_callbacks': 0}
    try:
        await check()
        await check(True)
        await check(True, 'timeout')
        await check(True, 'mismatch')
        report.update(status='PASS', preview=True, typed_area=True, duplicate_blocked=True,
                      readonly_rejected=True, uncertain_no_retry=True)
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
