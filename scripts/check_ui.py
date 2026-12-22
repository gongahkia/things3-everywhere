"""Counts-only synthetic MCP UI checks. Never operates the real Things UI."""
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
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]


async def check_session(session):
    await session.initialize()
    listed = (await session.list_tools()).tools
    require(len(listed) == 34)
    require({t.name: t.inputSchema for t in listed} == {t['name']: t['inputSchema'] for t in TOOL_DEFINITIONS})
    info = await call(session, 'things_server_info', {'compact': True})
    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
    for kind, id in (('task', 'synthetic-a'), ('project', 'project-a'), ('area', 'area-a')):
        result = await call(session, 'things_show_item', {'kind': kind, 'id': id})
        require(result['outcome'] == 'preview' and result['ui_action_attempted'] is False and result['mutated'] is False)
        require(result['target'] == {'kind': kind, 'id': id})
        require(result['execution_blockers'] == ['EXPLICIT_USER_INTENT_REQUIRED'])
    # synthetic adapter only; this script has no live mode.
    shown = await call(session, 'things_show_item', {'kind': 'task', 'id': 'synthetic-a', 'execution': 'show'})
    require(shown['ui_action_attempted'] is True and shown['mutated'] is False)
    selected = await call(session, 'things_get_selected_tasks', {})
    require(selected['count'] == 2 and selected['ui_dependent'] is True)
    require(all('notes' not in t for t in selected['tasks']))
    notes = await call(session, 'things_get_selected_tasks', {'include_notes': True})
    require([t['id'] for t in notes['tasks']] == [t['id'] for t in selected['tasks']])
    for task in notes['tasks']:
        independent = await call(session, 'things_get_task', {'id': task['id']})
        require({k: v for k, v in independent['task'].items() if k != 'recurrence'} ==
                {k: v for k, v in task.items() if k != 'recurrence'})
    after = await call(session, 'things_server_info', {'compact': True})
    require(after['instance_id'] == info['instance_id'] and after['handoffs']['active_sessions'] == 0)
    return {'tools': len(listed), 'schema_version': SCHEMA_VERSION, 'typed_previews': 3,
            'selected_tasks': selected['count'], 'notes_projection': 'PASS',
            'synthetic_show': 'PASS', 'live_ui_actions': 0, 'manual_sessions': 0}


async def run():
    report = {'source': 'synthetic', 'status': 'FAIL'}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'tests/fake_server.py')],
                                  cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(30), open(os.devnull, 'w') as private_stderr:
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    report['checks'] = await check_session(session)
                    report['status'] = 'PASS'
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', required=True, action='store_true')
    parser.parse_args()
    raise SystemExit(anyio.run(run))
