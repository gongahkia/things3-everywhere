"""Synthetic MCP scheduling-preview checks. No live mode, URL opening or mutation."""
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


async def run():
    report = {'source': 'synthetic', 'status': 'FAIL', 'schema_version': SCHEMA_VERSION}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'tests/fake_server.py')],
        cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(30), open(os.devnull, 'w') as stderr:
            async with stdio_client(params, errlog=stderr) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    require(len(tools) == 34)
                    info = await call(session, 'things_server_info', {})
                    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
                    operations = info['capabilities']['operation_capabilities']['operations']
                    require(len(operations) == 74)
                    checks = 0
                    for when in ('2032-02-29', '2033-01-01'):
                        request = {'fields': {'title': 'Synthetic 雪 &+#', 'when': when, 'deadline': '2032-03-03'}}
                        preview = await call(session, 'things_create_task', request)
                        require(preview['outcome'] == 'preview' and preview['mutated'] is False)
                        require(preview['creation_backend'] == 'things_url')
                        require(preview['normalized_request']['destination'] is None)
                        require('SCHEDULING_UNVERIFIED' in preview['execution_blockers'])
                        require(preview['fields']['deadline'] != preview['fields']['when'])
                        blocked = await session.call_tool('things_create_task', {**request, 'execution': 'execute'})
                        require(blocked.isError and blocked.structuredContent['error']['code'] == 'READ_ONLY')
                        checks += 1
                    report.update(status='PASS', tools=len(tools), operations=len(operations), preview_cases=checks,
                                  scheduled_execution=False, writes_enabled=False)
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
