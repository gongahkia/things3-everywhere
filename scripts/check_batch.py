"""Read-only fresh-source MCP batch comparisons; sanitized counts, bytes and timings.

Live controls come from bounded public workspace queries, never manufactured items.
This is source SDK acceptance, not acceptance by a reconnected registered client.
"""
import json
import os
from pathlib import Path
import sys
from time import monotonic

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require, CheckFailed, read_check_args
from things3_everywhere.batch import byte_size
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]
ABSENT = 'THINGS-BRIDGE-ABSENT-BATCH-CONTROL-21'


class MeasuredCalls:
    def __init__(self, session):
        self.session = session
        self.result_bytes = 0

    async def call_tool(self, name, arguments):
        result = await self.session.call_tool(name, arguments)
        self.result_bytes += len(result.model_dump_json(by_alias=True, exclude_none=True).encode('utf-8'))
        return result


async def check_session(session, checks, *, fake, include_notes=False):
    await session.initialize()
    listed = (await session.list_tools()).tools
    require(len(listed) == 35)
    require({t.name: t.inputSchema for t in listed} == {t['name']: t['inputSchema'] for t in TOOL_DEFINITIONS})
    info = await call(session, 'things_server_info', {'compact': True})
    again = await call(session, 'things_server_info', {'compact': True})
    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
    require(info['instance_id'] == again['instance_id'])
    checks['server'] = {'status': 'PASS', 'schema': SCHEMA_VERSION, 'tools': 35,
                        'stable_instance': True, 'writes_enabled': False}
    if fake:
        ids = ['synthetic-b', 'synthetic-a']
        project_id = 'project-a'
        checks['controls'] = {'ordinary': 2, 'origin': 'synthetic_fixture',
                              'live_categories': 'not_applicable'}
    else:
        ids = []
        categories = {}
        for category, args in (
            ('open', {'scope': {'kind': 'builtin', 'id': 'Today'}, 'filters': {'status': 'open'}}),
            ('completed', {'scope': {'kind': 'builtin', 'id': 'Logbook'}, 'filters': {'status': 'completed'}}),
        ):
            page = await call(session, 'things_query_tasks', {**args, 'page_size': 1, 'include_notes': False})
            categories[category] = 'PASS' if page['tasks'] else 'INCOMPLETE'
            ids.extend(t['id'] for t in page['tasks'])
        projects = await call(session, 'things_list_collections', {'kind': 'project', 'page_size': 1})
        project_id = next((r['id'] for r in projects['collections']), None)
        if project_id:
            page = await call(session, 'things_query_tasks', {
                'scope': {'kind': 'project', 'id': project_id}, 'page_size': 1, 'include_notes': False})
            categories['project_task'] = 'PASS' if page['tasks'] else 'INCOMPLETE'
            ids.extend(t['id'] for t in page['tasks'])
        else:
            categories['project_task'] = 'INCOMPLETE'
        ids = list(dict.fromkeys(reversed(ids)))
        checks['controls'] = {'ordinary': len(ids), 'origin': 'bounded_workspace_reads', **categories}
    if not ids:
        checks['comparison'] = {'status': 'INCOMPLETE', 'reason': 'No ordinary task in bounded controls.'}
        return
    if not include_notes:
        checks['note_comparisons'] = {'status': 'SKIPPED', 'reason': 'Note reads were not requested.'}
    for notes in ((False, True) if include_notes else (False,)):
        for parent in (False, True):
            flags = {'include_notes': notes, 'include_parent': parent}
            measured = MeasuredCalls(session)
            start = monotonic()
            singles = [await call(measured, 'things_get_task', {'id': id, **flags}) for id in ids]
            single_seconds = monotonic() - start
            single_result_bytes = measured.result_bytes
            measured.result_bytes = 0
            start = monotonic()
            batch = await call(measured, 'things_get_tasks', {'ids': ids, **flags})
            batch_seconds = monotonic() - start
            require(batch['requested_count'] == batch['found_count'] == len(ids))
            require(batch['consistency'] == 'bounded_non_atomic')
            require([r['id'] for r in batch['results']] == ids)
            for id, single, result in zip(ids, singles, batch['results']):
                require(result == {'id': id, 'outcome': 'found', **single})
                require(('notes' in result['task']) == notes)
                require(('parent_context' in result) == parent)
            checks[f'notes_{notes}_parent_{parent}'] = {
                'status': 'PASS', 'count': len(ids), 'single_mcp_calls': len(ids), 'batch_mcp_calls': 1,
                'single_body_bytes': sum(byte_size(s) for s in singles), 'batch_body_bytes': byte_size(batch),
                'single_mcp_result_bytes': single_result_bytes, 'batch_mcp_result_bytes': measured.result_bytes,
                'single_seconds': round(single_seconds, 4), 'batch_seconds': round(batch_seconds, 4),
                'returned_notes_count': len(ids) if notes else 0,
                'returned_notes_utf8_bytes': sum(len(s['task']['notes'].encode()) for s in singles) if notes else 0,
            }
    try:
        await call(session, 'things_get_task', {'id': ABSENT, 'include_notes': False})
    except CheckFailed as error:
        require(error.code == 'NOT_FOUND')
    else:
        raise CheckFailed()
    test_ids = [ids[0], ABSENT] + ([project_id] if project_id else [])
    mixed = await call(session, 'things_get_tasks', {'ids': test_ids, 'include_notes': False})
    require([r['id'] for r in mixed['results']] == test_ids)
    require([r['outcome'] for r in mixed['results']] ==
            ['found', 'not_found'] + (['unsupported_kind'] if project_id else []))
    require(mixed['results'][1]['error']['code'] == 'NOT_FOUND')
    checks['item_errors'] = {'status': 'PASS', 'missing': True, 'project_wrong_kind': bool(project_id),
                            'ordered_complete_outcomes': True}
    if fake:
        start = monotonic()
        large = await call(session, 'things_get_tasks', {'ids': [f'task-{i:04}' for i in reversed(range(25))]})
        seconds = monotonic() - start
        require(large['found_count'] == 25)
        checks['maximum_batch'] = {'status': 'PASS', 'requested': 25, 'mcp_calls': 1,
                                   'body_bytes': byte_size(large), 'seconds': round(seconds, 4)}
    checks['measurement_limits'] = {
        'applescript_invocations': 'N singular versus 1 batch verified at production transport seam in tests',
        'apple_events': 'not independently traced; multiple events per task',
        'notes_access': 'instrumented production-source tests, not inferred from output',
        'atomic_snapshot': False,
    }


async def run(fake, include_notes):
    report = {'source': 'synthetic' if fake else 'fresh_source_sdk_live_read_only',
              'status': 'FAIL', 'checks': {}}
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(180), open(os.devnull, 'w') as private_stderr:
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    await check_session(session, report['checks'], fake=fake, include_notes=include_notes)
                    report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(anyio.run(run, *read_check_args(__doc__)))
