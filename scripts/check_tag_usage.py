"""Synthetic stdio tag-usage acceptance; no Things transport, notes, writes or UI."""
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


async def check():
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT/'tests/fake_server.py')], cwd=str(ROOT),
                                   env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    with anyio.fail_after(30), open(os.devnull, 'w') as stderr:
        async with stdio_client(params, errlog=stderr) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                listed = (await session.list_tools()).tools
                require(len(listed) == 35)
                definition = next(t for t in listed if t.name == 'things_tag_usage')
                require(definition.inputSchema == next(t['inputSchema'] for t in TOOL_DEFINITIONS if t['name'] == definition.name))
                require(definition.annotations.readOnlyHint and not definition.annotations.destructiveHint)
                first = await call(session, 'things_server_info', {})
                second = await call(session, 'things_server_info', {'compact': True})
                require(first['schema_version'] == second['schema_version'] == SCHEMA_VERSION)
                require(first['instance_id'] == second['instance_id'] and first['writes_enabled'] is False)
                require(len(first['capabilities']['operation_capabilities']['operations']) == 75)
                request = {'tag_id': 'tag-a', 'scope': {'kind': 'builtin', 'id': 'Inbox'}}
                summary = await call(session, 'things_tag_usage', request)
                require(summary['tag']['class_code'] == 'tstg' and summary['tag']['typed_matches'] == 1)
                require(summary['tag']['membership'] == 'application_tags' and summary['matched_count'] == 205)
                require(summary['coverage']['scope_complete'] and not summary['coverage']['global_complete'])
                require(summary['observations']['candidate_tasks'] == 205 and summary['count'] == 0)
                require(not summary['has_more'] and 'items' not in summary and 'tasks' not in summary)
                require(summary['notes_state'] == 'not_accessed' and summary['provenance'] == 'direct_inherited_unestablished')
                negative = await call(session, 'things_tag_usage', {**request, 'tag_id': 'tag-parent'})
                require(negative['matched_count'] == 0 and negative['scanned_count'] == 205)
                require(negative['coverage']['candidate_scan_complete'])
                cursor = None
                ids = []
                while True:
                    page = await call(session, 'things_tag_usage', {**request, 'include_items': True, 'page_size': 100,
                                                                  **({'cursor': cursor} if cursor else {})})
                    require(page['matched_count'] == 205 and page['count'] <= 100)
                    require(all(set(item) == {'id', 'status'} for item in page['items']))
                    ids.extend(item['id'] for item in page['items'])
                    cursor = page['next_cursor']
                    if cursor is None:
                        break
                require(len(ids) == len(set(ids)) == 205 and ids == sorted(ids))
                for change, code in (({'tag_id': 'missing'}, 'NOT_FOUND'),
                                     ({'scope': {'kind': 'project', 'id': 'area-a'}}, 'ITEM_KIND_UNSUPPORTED'),
                                     ({'expected_tag_name': 'Renamed'}, 'TAG_CHANGED'),
                                     ({'scope': 'all'}, 'INVALID_INPUT'), ({'include_notes': True}, 'INVALID_INPUT'),
                                     ({'filters': {'notes_contains': 'x'}}, 'INVALID_INPUT'),
                                     ({'execution': 'execute'}, 'INVALID_INPUT')):
                    result = await session.call_tool('things_tag_usage', {**request, **change})
                    require(result.isError and result.structuredContent['error']['code'] == code)


async def run():
    report = {'source': 'synthetic', 'status': 'FAIL', 'schema_version': SCHEMA_VERSION, 'tools': 35,
              'operations': 75, 'real_creation_attempts': 0, 'real_notes_reads': 0, 'real_ui_actions': 0}
    try:
        await check()
        report.update(status='PASS', exact_tag_identity=True, scoped_counts=True, pagination=True,
                      notes_free=True, provenance_unestablished=True)
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
