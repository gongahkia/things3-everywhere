"""Opt-in, counts-only workspace MCP check; never mutates, reveals or sends messages."""

import json
import os
from pathlib import Path
import sys
from datetime import date, timedelta
from time import monotonic

import anyio
from mcp import StdioServerParameters

from things3_everywhere.tools import TOOL_DEFINITIONS
from things3_everywhere.diagnostics import SCHEMA_VERSION
from check_mcp import call, require, CheckFailed, read_check_args, sampling_session

ROOT = Path(__file__).resolve().parents[1]


async def check_workspace(session, checks, *, pages, fake=False, include_notes=False):
    initialized = await session.initialize()
    tools = (await session.list_tools()).tools
    require(initialized.serverInfo.name == 'things3-everywhere')
    require({t.name: t.inputSchema for t in tools} == {t['name']: t['inputSchema'] for t in TOOL_DEFINITIONS})
    checks['discovery'] = {'status': 'PASS', 'tools': len(tools)}
    first = await call(session, 'things_server_info', {'compact': True})
    again = await call(session, 'things_server_info', {'compact': True})
    require(first['instance_id'] == again['instance_id'])
    require(first['writes_enabled'] is first['approved_creation']['enabled'] is False)
    require(first['schema_version'] == SCHEMA_VERSION)
    require(first['source']['disk_changed_since_start'] is False)
    containers = {}
    for kind in ('builtin', 'project', 'area', 'tag'):
        start = monotonic()
        p = await pages.read('things_list_collections', {'kind': kind, 'page_size': 100 if fake else 2})
        require(p['count'] == len(p['collections']) <= (100 if fake else 2) and not p['truncated'])
        require(all(r['kind'] == kind for r in p['collections']))
        containers[kind] = p['collections']
        checks[kind] = {'status': 'PASS', 'count': p['count'], 'scanned': p['scanned_count'],
                        'seconds': round(monotonic() - start, 3)}
    for kind in ('project', 'area'):
        if not containers[kind]:
            checks[kind + '_details'] = {'status': 'INCOMPLETE', 'reason': 'No existing collection.'}
            continue
        known = containers[kind][0]
        args = {'kind': kind, 'id': known['id'], 'include_notes': False}
        detail = (await call(session, 'things_get_collection', args))['collection']
        require(detail['id'] == known['id'] and detail['kind'] == kind and detail['name'] == known['name'])
        require('notes' not in detail)
        if include_notes:
            projected = (await call(session, 'things_get_collection', {**args, 'include_notes': True}))['collection']
            if kind == 'project':
                require(isinstance(projected['notes'], str))
                require({k: v for k, v in projected.items() if k not in ('notes', 'field_availability')} ==
                        {k: v for k, v in detail.items() if k != 'field_availability'})
            else:
                require(projected['field_availability']['notes'] == 'unsupported' and 'notes' not in projected)
        if kind == 'project':
            require(detail['status'] == known['status'] and detail['area_id'] == known['area_id'])
            try:
                await call(session, 'things_get_task', {'id': known['id'], 'include_notes': False})
            except CheckFailed as error:
                require(error.code == 'ITEM_KIND_UNSUPPORTED')
            else:
                raise CheckFailed()
        checks[kind + '_details'] = {'status': 'PASS', 'notes_opt_in': include_notes and kind == 'project'}
    candidate = None
    if not include_notes:
        checks['page_notes'] = {'status': 'SKIPPED', 'reason': 'Note reads were not requested.'}
    for name in ('Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday', 'Logbook'):
        start = monotonic()
        args = {'scope': {'kind': 'builtin', 'id': name}, 'page_size': 2, 'include_notes': include_notes and name == 'Today'}
        if name == 'Logbook':
            # real Logbooks routinely exceed the 500-candidate cap; an explicit recent window is
            # the documented way to bound a history scan (SNAPSHOT_LIMIT otherwise).
            today = date.today()
            args['filters'] = {'status': 'completed', 'completed_from': (today - timedelta(days=30)).isoformat(),
                               'completed_before': (today + timedelta(days=1)).isoformat()}
        p = await pages.read('things_query_tasks', args)
        require(p['count'] == len(p['tasks']) <= 2 and not p['truncated'])
        require(all(('notes' in r) == args['include_notes'] and r['kind'] == 'task' for r in p['tasks']))
        if args['include_notes']:
            require(all(isinstance(r['notes'], str) for r in p['tasks']))
            checks['page_notes'] = {'status': 'PASS', 'count': p['count']}
        if name != 'Logbook' and p['tasks']:
            candidate = candidate or (args, p['tasks'][0])
        checks[name] = {'status': 'PASS', 'count': p['count'], 'scanned': p['scanned_count'],
                        'seconds': round(monotonic() - start, 3)}
        if p['next_cursor'] and name == 'Today':
            q = await pages.read('things_query_tasks', {**args, 'cursor': p['next_cursor']})
            require(not {r['id'] for r in p['tasks']} & {r['id'] for r in q['tasks']})
            checks['continuation'] = {'status': 'PASS', 'count': q['count']}
    for kind in ('project', 'area'):
        if not containers[kind]:
            checks[kind + '_tasks'] = {'status': 'SKIPPED', 'reason': 'No discovered container in bounded page.'}
            continue
        start = monotonic()
        p = await pages.read('things_query_tasks', {'scope': {'kind': kind, 'id': containers[kind][0]['id']},
                                                   'page_size': 2, 'include_notes': False})
        require(p['count'] <= 2)
        checks[kind + '_tasks'] = {'status': 'PASS', 'count': p['count'], 'scanned': p['scanned_count'],
                                 'seconds': round(monotonic() - start, 3)}
    if candidate:
        args, task = candidate
        filters = {'title_contains': task['title'], 'status': task['status'], 'tags_all': task['tags']}
        if task['deadline'] is not None:
            filters.update(deadline_from=task['deadline'], deadline_through=task['deadline'])
        p = await pages.read('things_query_tasks', {**args, 'filters': filters, 'include_notes': False})
        require(p['count'] > 0)
        checks['filters'] = {'status': 'PASS', 'count': p['count'], 'deadline_positive': task['deadline'] is not None,
                            'tag_positive': bool(task['tags'])}
    else:
        checks['filters'] = {'status': 'SKIPPED', 'reason': 'No task in bounded active pages.'}
    if candidate:
        _, candidate_task = candidate
        detail = await call(session, 'things_get_task', {
            'id': candidate_task['id'], 'include_parent': True, 'include_notes': False})
        require(detail['task']['id'] == candidate_task['id'] and 'notes' not in detail['task'])
        expected = {'project_id': candidate_task['project_id'],
                    'area_id': None if candidate_task['project_id'] else candidate_task['area_id']}
        require(detail['parent_context'] == expected)
        checks['task_parent'] = {'status': 'PASS'}
    if fake:
        args = {'scope': {'kind': 'builtin', 'id': 'Inbox'}, 'page_size': 1,
                'filters': {'title_contains': 'Workspace notes control', 'notes_contains': 'Explicit notes'}}
        first = await pages.read('things_query_tasks', args)
        second = await pages.read('things_query_tasks', {**args, 'cursor': first['next_cursor']})
        require(first['matched_count'] == 2 and first['notes_search']['searched_count'] == 2)
        require(first['notes_search']['complete'] and first['notes_state'] == 'not_requested')
        require(all('notes' not in r for r in first['tasks'] + second['tasks']))
        require({r['id'] for r in first['tasks']}.isdisjoint(r['id'] for r in second['tasks']))
        require(second['next_cursor'] is None)
        projected = await pages.read('things_query_tasks', {**args, 'include_notes': True})
        require(len(projected['tasks']) == 1 and isinstance(projected['tasks'][0]['notes'], str))
        negative = await pages.read('things_query_tasks', {**args, 'filters': {
            'title_contains': 'Workspace notes control', 'notes_contains': 'Synthetic absent phrase'}})
        require(negative['matched_count'] == 0 and negative['notes_search']['searched_count'] == 2)
        try:
            await pages.read('things_query_tasks', {'scope': args['scope'], 'filters': {'notes_contains': 'notes'}})
        except CheckFailed as error:
            require(error.code == 'NOTES_SEARCH_LIMIT')
        else:
            raise CheckFailed()
        checks['notes_search'] = {'status': 'PASS', 'searched': 2, 'matched': 2,
                                  'projection': 'matched_page_only', 'candidate_limit': 'PASS'}


async def run(fake, include_notes):
    checks = {}
    report = {'source': 'synthetic' if fake else 'fresh_production_mcp', 'status': 'FAIL',
              'writes_enabled': False, 'checks': checks}
    env = {'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'}
    if os.environ.get('THINGS_APP_PATH'):
        env['THINGS_APP_PATH'] = os.environ['THINGS_APP_PATH']
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    try:
        with anyio.fail_after(180), open(os.devnull, 'w') as private_stderr:
            params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT), env=env)
            async with sampling_session(params, private_stderr, checks) as (session, pages):
                try:
                    await check_workspace(session, checks, fake=fake, include_notes=include_notes, pages=pages)
                    report['status'] = 'PASS'
                except CheckFailed as e:
                    report['error_code'] = e.code
    except CheckFailed as e:
        report['error_code'] = e.code
    except TimeoutError:
        report['error_code'] = 'TIMEOUT'
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(anyio.run(run, *read_check_args(__doc__)))
