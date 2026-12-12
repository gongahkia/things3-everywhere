"""Bounded source SDK projection comparisons; counts/timings only, no private output.

Uses existing data only with --live. Output agreement cannot establish which
Apple Events ran; instrumented production-source unit tests establish that boundary.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from time import monotonic

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require, CheckFailed, check_task
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 2


def without_notes(task):
    return {k: v for k, v in task.items() if k != 'notes'}


async def check_session(session, checks):
    await session.initialize()
    listed = (await session.list_tools()).tools
    require(len(listed) == 23)
    require({t.name: t.inputSchema for t in listed} == {t['name']: t['inputSchema'] for t in TOOL_DEFINITIONS})
    info = await call(session, 'things_server_info', {'compact': True})
    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
    checks['schema'] = {'status': 'PASS', 'schema_version': SCHEMA_VERSION, 'tools': 23, 'writes_enabled': False}
    candidate = None
    for name in ('today', 'inbox', 'search'):
        if name == 'search' and candidate is None:
            checks[name] = {'status': 'INCOMPLETE', 'reason': 'No existing title control in bounded Today/Inbox.'}
            continue
        args = {'limit': LIMIT}
        if name == 'search':
            args['query'] = candidate['title']
        observations = []
        for requested in (False, True):
            start = monotonic()
            page = await call(session, 'things_' + name, {**args, 'include_notes': requested})
            observations.append((page, round(monotonic() - start, 4)))
            for task in page['tasks']:
                check_task(task, notes=requested)
        thin, full = [o[0] for o in observations]
        require(thin == {**full, 'tasks': [without_notes(t) for t in full['tasks']]})
        if name == 'search':
            require(any(t['id'] == candidate['id'] for t in full['tasks']))
        candidate = candidate or next(iter(full['tasks']), None)
        checks[name] = {'status': 'PASS' if full['tasks'] else 'INCOMPLETE', 'count': full['count'],
                        'reason': None if full['tasks'] else 'Empty existing list; positive note comparison unavailable.',
                        'serialized_bytes_without': len(json.dumps(thin, ensure_ascii=True).encode()),
                        'serialized_bytes_with': len(json.dumps(full, ensure_ascii=True).encode()),
                        'seconds_without': observations[0][1], 'seconds_with': observations[1][1],
                        'mcp_calls': 2}
    if candidate:
        args = {'id': candidate['id']}
        default = await call(session, 'things_get_task', args)
        require(default['task'] == candidate)
        thin = await call(session, 'things_get_task', {**args, 'include_notes': False})
        parent = await call(session, 'things_get_task', {**args, 'include_notes': False, 'include_parent': True})
        require(thin['task'] == parent['task'] == without_notes(default['task']))
        require(set(parent['parent_context']) == {'project_id', 'area_id'})
        checks['task'] = {'status': 'PASS', 'default_notes': True, 'notes_free_with_parent': True,
                          'mcp_calls': 3,
                          'serialized_bytes_default': len(json.dumps(default, ensure_ascii=True).encode()),
                          'serialized_bytes_without': len(json.dumps(thin, ensure_ascii=True).encode())}
    else:
        checks['task'] = {'status': 'INCOMPLETE', 'reason': 'No ordinary-task control in bounded results.'}
    projects = await call(session, 'things_list_collections', {'kind': 'project', 'page_size': 1})
    if projects['collections']:
        args = {'kind': 'project', 'id': projects['collections'][0]['id']}
        thin = (await call(session, 'things_get_collection', args))['collection']
        full = (await call(session, 'things_get_collection', {**args, 'include_notes': True}))['collection']
        require('notes' not in thin and isinstance(full['notes'], str))
        require({k: v for k, v in thin.items() if k != 'field_availability'} ==
                {k: v for k, v in full.items() if k not in ('field_availability', 'notes')})
        checks['project'] = {'status': 'PASS', 'mcp_calls': 2,
                             'serialized_bytes_without': len(json.dumps(thin, ensure_ascii=True).encode()),
                             'serialized_bytes_with': len(json.dumps(full, ensure_ascii=True).encode())}
    else:
        checks['project'] = {'status': 'INCOMPLETE', 'reason': 'No project control in application collection.'}


async def run(fake):
    report = {'source': 'synthetic' if fake else 'fresh_source_sdk_live_read_only', 'status': 'FAIL', 'checks': {}}
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(150), open(os.devnull, 'w') as private_stderr:
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    await check_session(session, report['checks'])
                    report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fake', action='store_true')
    mode.add_argument('--live', action='store_true')
    raise SystemExit(anyio.run(run, parser.parse_args().fake))
