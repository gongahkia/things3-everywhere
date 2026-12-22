"""Read-only source SDK sorting acceptance; aggregate output, never task contents.

This does not establish acceptance by the registered Codex client. Live controls
are existing bounded tasks; an unavailable positive control remains incomplete.
"""
import argparse
from datetime import date, timedelta
from functools import cmp_to_key
import json
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require, CheckFailed
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]
LOGBOOK = {'kind': 'builtin', 'id': 'Logbook'}


def expected_ids(tasks, mode):
    field, direction = mode.rsplit('_', 1)
    field = {'stable_id': 'id', 'completed': 'completion_date', 'canceled': 'cancellation_date'}.get(field, field)

    def compare(a, b):
        left, right = a[field], b[field]
        if (left is None) != (right is None):
            return 1 if left is None else -1
        if left != right:
            order = (left > right) - (left < right)
            return -order if direction == 'desc' else order
        return (a['id'] > b['id']) - (a['id'] < b['id'])

    return [r['id'] for r in sorted(tasks, key=cmp_to_key(compare))]


async def walk(session, args):
    records, pages, cursor = [], 0, None
    while True:
        p = await call(session, 'things_query_tasks', {**args, **({'cursor': cursor} if cursor else {})})
        pages += 1
        require(p['count'] == len(p['tasks']) <= args.get('page_size', 25))
        require(p['scanned_count'] <= 500 and p['truncated'] is False)
        require(p['consistency'] == 'bounded_rescan_non_atomic')
        mode = args.get('sort', 'stable_id_asc')
        require(p['ordering'] == ('stable_id_ascending' if mode == 'stable_id_asc' else mode))
        require(all('notes' not in r and 'modification_stamp' not in r and '_lifecycle_observation' not in r for r in p['tasks']))
        records.extend(p['tasks'])
        cursor = p['next_cursor']
        require(p['has_more'] == (cursor is not None) and pages <= 500)
        if not cursor:
            require(len(records) == p['matched_count'] == len({r['id'] for r in records}))
            return records, pages


async def check_session(session, checks, *, fake):
    await session.initialize()
    definitions = (await session.list_tools()).tools
    require(len(definitions) == 35)
    require({d.name: d.inputSchema for d in definitions} == {d['name']: d['inputSchema'] for d in TOOL_DEFINITIONS})
    info = await call(session, 'things_server_info', {'compact': True})
    again = await call(session, 'things_server_info', {'compact': True})
    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
    require(info['instance_id'] == again['instance_id'])
    checks['diagnostics'] = {'status': 'PASS', 'stable_instance': True, 'writes_enabled': False}
    scope = {'kind': 'builtin', 'id': 'Today'}
    if not fake:
        projects = await call(session, 'things_list_collections', {'kind': 'project', 'page_size': 1})
        if projects['collections']:
            project_scope = {'kind': 'project', 'id': projects['collections'][0]['id']}
            project = await call(session, 'things_query_tasks', {'scope': project_scope, 'page_size': 2})
            if project['matched_count'] >= 2:
                scope = project_scope
    original, _ = await walk(session, {'scope': scope, 'page_size': 100})
    require([r['id'] for r in original] == expected_ids(original, 'stable_id_asc'))
    checks['default'] = {'status': 'PASS', 'scope_kind': scope['kind'], 'count': len(original)}
    if len(original) < 2:
        checks['active_sorting'] = {'status': 'INCOMPLETE', 'reason': 'No multiple-task bounded control.'}
    else:
        for mode in ('stable_id_asc', 'title_asc', 'title_desc', 'deadline_asc', 'deadline_desc'):
            args = {'scope': scope, 'sort': mode, 'page_size': 100 if fake else 2}
            tasks, pages = await walk(session, args)
            require([r['id'] for r in tasks] == expected_ids(original, mode))
            require({r['id']: r for r in tasks} == {r['id']: r for r in original})
            dated = [r['deadline'] for r in original if r['deadline'] is not None]
            sufficient = not mode.startswith('deadline') or len(dated) >= 2
            checks[mode] = {'status': 'PASS' if sufficient else 'INCOMPLETE',
                           'count': len(tasks), 'pages': pages, 'dated_count': len(dated),
                           'distinct_deadlines': len(set(dated))}
            if mode == 'title_asc':
                p = await call(session, 'things_query_tasks', {**args, 'page_size': 1})
                if p['next_cursor']:
                    mismatch = await session.call_tool('things_query_tasks', {
                        **args, 'page_size': 1, 'sort': 'deadline_asc', 'cursor': p['next_cursor']})
                    require(mismatch.isError and mismatch.structuredContent['error']['code'] == 'CURSOR_INCOMPATIBLE')
                    await call(session, 'things_query_tasks', {**args, 'page_size': 1, 'cursor': p['next_cursor']})
                    checks['sort_cursor_binding'] = {'status': 'PASS'}
        control = original[0]
        filters = {'status': control['status'], 'title_contains': control['title']}
        filtered, pages = await walk(session, {'scope': scope, 'filters': filters, 'sort': 'title_desc', 'page_size': 1})
        expected = [r for r in original if r['status'] == control['status'] and control['title'] in r['title']]
        require([r['id'] for r in filtered] == expected_ids(expected, 'title_desc'))
        checks['combined_filters'] = {'status': 'PASS', 'count': len(filtered), 'pages': pages}

    # reuse the independently observed historical controls and narrow natively.
    if fake:
        controls = [[None, 2032, 3, 14], [None, 2032, 3, 14]]
    else:
        from check_lifecycle import independent_control
        controls = independent_control()[:2]
    for status, field in (('completed', 'completion_date'), ('canceled', 'cancellation_date')):
        control = controls[0 if status == 'completed' else 1]
        if control is None:
            checks[status] = {'status': 'INCOMPLETE', 'reason': 'No existing dated lifecycle control.'}
            continue
        center = date(*control[1:4])
        filters = {'status': status, status + '_from': center.isoformat(),
                   status + '_before': (center + timedelta(days=1)).isoformat()}
        args = {'scope': LOGBOOK, 'filters': filters, 'page_size': 100 if fake else 2}
        baseline, _ = await walk(session, args)
        require(baseline and (fake or control[0] in {r['id'] for r in baseline}))
        counts = {}
        for direction in ('asc', 'desc'):
            tasks, pages = await walk(session, {**args, 'sort': status + '_' + direction})
            require([r['id'] for r in tasks] == expected_ids(baseline, status + '_' + direction))
            require({r['id']: r for r in tasks} == {r['id']: r for r in baseline})
            counts[direction + '_pages'] = pages
        hidden = await call(session, 'things_query_tasks', {
            'scope': LOGBOOK, 'filters': {'status': status}, 'sort': status + '_asc', 'page_size': 1})
        require(all(field not in r and 'field_availability' not in r for r in hidden['tasks']))
        checks[status] = {'status': 'PASS', 'count': len(baseline),
                          'distinct_local_dates': len({r[field] for r in baseline}),
                          'sort_only_projection_hidden': True, **counts}


async def run(fake):
    report = {'source': 'synthetic' if fake else 'fresh_source_sdk_live_read_only',
              'status': 'FAIL', 'schema_version': SCHEMA_VERSION, 'tools': 35, 'checks': {}}
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(240), open(os.devnull, 'w') as private_stderr:
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    await check_session(session, report['checks'], fake=fake)
                    report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except TimeoutError:
        report['error_code'] = 'TIMEOUT'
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
