"""Read-only six-request MCP acceptance over fresh stdio; never registered-client evidence.

Only summaries, counts, bytes and timings are printed. No notes, writes, UI actions,
registration edits, automatic retries or task-content persistence.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import require, CheckFailed
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]


async def check(session, *, compare_scoped=False):
    await session.initialize()
    listed = (await session.list_tools()).tools
    require({t.name: (t.description, t.inputSchema) for t in listed} == {
        t['name']: (t['description'], t['inputSchema']) for t in TOOL_DEFINITIONS})
    info = (await session.call_tool('things_server_info', {})).structuredContent
    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
    calls = []

    async def call(prompt, name, args):
        start = perf_counter()
        result = await session.call_tool(name, args)
        elapsed = perf_counter() - start
        require(not result.isError and result.structuredContent is not None)
        body = result.structuredContent
        require(json.loads(result.content[0].text) == body)
        calls.append({'request': prompt, 'tool': name, 'seconds': elapsed,
                      'result_bytes': len(result.model_dump_json(by_alias=True, exclude_none=True).encode()),
                      'status': 'PASS'})
        return body

    started = perf_counter()
    today = await call("What's on my Today list?", 'things_today', {'include_notes': False, 'limit': 100})
    inbox = await call("What's in my Inbox?", 'things_inbox', {'include_notes': False, 'limit': 100})
    require(all('notes' not in t for r in (today, inbox) for t in r['tasks']))
    projects = await call('How many open tasks are in each project?', 'things_list_collections',
                          {'kind': 'project', 'include_open_counts': True, 'page_size': 100})
    require(not projects['has_more'] and projects['open_counts']['complete'])
    require(projects['notes_state'] == 'not_accessed' and not projects['truncated'])
    require(all('notes' not in p and 'tags' not in p and 'title' not in p for p in projects['collections']))
    tags = await call('List my Things tags.', 'things_list_collections', {'kind': 'tag', 'page_size': 100})
    require(not tags['has_more'])
    if not projects['collections']:
        raise CheckFailed('NO_PROJECT_CONTROL')
    project = projects['collections'][0]
    tasks = await call('Show the open tasks in one project.', 'things_query_tasks', {
        'scope': {'kind': 'project', 'id': project['id']}, 'filters': {'status': 'open'},
        'include_notes': False, 'page_size': 100})
    require(not tasks['has_more'] and tasks['matched_count'] == project['open_task_count'])
    require(all(t['status'] == 'open' and t['project_id'] == project['id'] and 'notes' not in t for t in tasks['tasks']))
    preview = await call('Preview adding a task to Inbox.', 'things_create_task', {
        'fields': {'title': 'Test Things MCP integration'}, 'execution': 'preview'})
    require(preview['outcome'] == 'preview' and preview['mutated'] is False and preview['id'] is None)
    require(preview['normalized_request']['destination'] == {'kind': 'builtin', 'id': 'Inbox'})
    wall = perf_counter() - started
    comparisons = []
    if compare_scoped:
        for p in projects['collections']:
            start = perf_counter()
            r = await session.call_tool('things_query_tasks', {
                'scope': {'kind': 'project', 'id': p['id']}, 'filters': {'status': 'open'},
                'include_notes': False, 'page_size': 100})
            require(not r.isError and r.structuredContent is not None)
            body = r.structuredContent
            require(not body['has_more'] and not body['truncated'] and body['matched_count'] == p['open_task_count'])
            require(all('notes' not in t for t in body['tasks']))
            comparisons.append({'seconds': perf_counter() - start, 'open_count': body['matched_count'], 'status': 'PASS'})
    return {'schema': info['schema_version'], 'tools': len(listed),
            'operations': len(info['capabilities']['operation_capabilities']['operations']),
            'six_request_mcp_calls': len(calls), 'diagnostic_calls': 1, 'seconds': wall,
            'result_bytes': sum(c['result_bytes'] for c in calls), 'calls': calls,
            'failed_arguments': 0, 'unnecessary_discoveries': 0, 'notes_requested': False,
            'source_notes_free_contract_checked_separately': True,
            'mutations': 0, 'ui_actions': 0, 'complete_scope_comparisons': comparisons,
            'selection_evidence': 'scripted_expected_tools_not_independent_model_selection'}


async def run(args):
    command_args = [str(ROOT / 'tests/fake_server.py')] if args.fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=command_args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    report = {'status': 'FAIL', 'evidence': 'synthetic_stdio' if args.fake else 'fresh_source_stdio_not_registered'}
    try:
        with open(os.devnull, 'w') as errors:
            async with stdio_client(params, errlog=errors) as streams:
                async with ClientSession(*streams) as session:
                    report.update(await check(session, compare_scoped=args.compare_scoped))
        report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    encoded = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.write_text(encoded)
    print(encoded, end='')
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fake', action='store_true')
    mode.add_argument('--live-read-only', action='store_true')
    parser.add_argument('--compare-scoped', action='store_true', help='Compare every count with complete supported scoped results, at most 100 returned tasks per project.')
    parser.add_argument('--output', type=Path)
    raise SystemExit(anyio.run(run, parser.parse_args()))
