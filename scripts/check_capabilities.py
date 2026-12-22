"""Fresh stdio capability acceptance; only things_server_info is called, never task tools."""

import argparse
import json
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require, CheckFailed
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.safety import WritePolicy
from things3_everywhere.tools import TOOL_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]


async def check_session(session):
    await session.initialize()
    listed = await session.list_tools()
    require({tool.name: tool.inputSchema for tool in listed.tools} == {
        tool['name']: tool['inputSchema'] for tool in TOOL_DEFINITIONS})
    require(len(listed.tools) == 35)
    first = await call(session, 'things_server_info', {})
    second = await call(session, 'things_server_info', {})
    require(first['schema_version'] == second['schema_version'] == SCHEMA_VERSION)
    require(first['writes_enabled'] is second['writes_enabled'] is False)
    require(first['approved_creation']['enabled'] is second['approved_creation']['enabled'] is False)
    require(first['instance_id'] == second['instance_id'] and first['started_at'] == second['started_at'])
    require(first['capabilities'] == second['capabilities'])
    model = first['capabilities']['operation_capabilities']
    require(model == operation_capabilities(WritePolicy(False)))
    ops = model['operations']
    require(ops['create.project']['implementation'] == 'supported')
    require(ops['create.project']['execution_blockers'] == ['READ_ONLY'])
    require(ops['create.area_optional']['implementation'] == 'preview_only')
    require(first['capabilities']['creation_acceptance']['area'] == ops['create.area_title']['evidence_scope'])
    for name in model['tools']['things_create_task_approved']:
        require(ops[name]['execution_blockers'] == ['APPROVAL_INTEGRATION_DISABLED'])
    for name in ('create.area_title', 'create.project_container_area', 'create.area', 'create.tag'):
        require(ops[name]['acceptance'] == 'live_verified')
        require(ops[name]['execution_blockers'] == ['READ_ONLY'])
    require(ops['manual.reveal']['authorization'] == 'explicit_user_action')
    require(len(ops) == 75)
    require(ops['create.project_container_fields']['implementation'] == 'supported')
    require(ops['create.project_container_fields']['acceptance'] == 'live_verified')
    require(ops['create.project_container_fields']['evidence_scope'] == 'tranche31_live')
    require(ops['create.project_container_fields']['execution_blockers'] == ['READ_ONLY'])
    require(ops['create.project_container_area']['constraints']['optional_fields_blocker'] == 'PROJECT_AREA_UNVERIFIED')
    require(ops['manual.prepare']['constraints']['operations'][-2:] == ['cancel', 'move'])
    require(ops['existing.move']['constraints']['destination'] == 'open_ordinary_project_or_inbox')
    require(ops['manual.prepare']['constraints']['move'] == 'project_only_mocked_non_atomic_tag_changes_inconclusive')
    require(ops['existing.cancel']['acceptance'] == 'live_verified')
    require(ops['unsupported.delete_areas_tags']['implementation'] == 'unsupported')
    require(ops['delete.task']['constraints']['empty_trash'] is False)
    require(ops['query.completed_window']['constraints']['scope'] == 'explicit_logbook_only')
    require(ops['query.canceled_window']['acceptance'] == 'live_verified')
    require(ops['experimental.recurrence_inspector']['constraints']['installed'] is False)
    # this is a local immutable policy value, never an environment or server setting.
    enabled = operation_capabilities(WritePolicy(True))['operations']
    require(enabled['create.project']['execution_blockers'] == [])
    require(enabled['create.area_optional']['execution_blockers'] == ['AREA_FIELDS_UNVERIFIED'])
    require(enabled['create.project_container_fields']['execution_blockers'] == [])
    require(enabled['create.project_container_area']['constraints']['optional_fields_blocker'] == 'PROJECT_AREA_UNVERIFIED')
    for operation in ('rename', 'replace_notes', 'change_deadline', 'clear_deadline', 'complete',
                      'cancel', 'reopen', 'schedule', 'move'):
        require(enabled['existing.' + operation]['execution_blockers'] == ['RECURRENCE_UNSAFE'])
    require(enabled['existing.replace_tags']['execution_blockers'] == ['RECURRENCE_UNSAFE'])
    return {'tools': len(listed.tools), 'operations': len(ops), 'schema_version': SCHEMA_VERSION,
            'stable_instance': True, 'writes_enabled': False, 'synthetic_enabled_policy': 'PASS',
            'task_tool_calls': 0}


async def run(fake):
    report = {'source': 'synthetic' if fake else 'fresh_production_mcp', 'status': 'FAIL'}
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(30), open(os.devnull, 'w') as private_stderr:
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    report['checks'] = await check_session(session)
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
    mode.add_argument('--live', action='store_true', help='Production diagnostics only; no task reads.')
    raise SystemExit(anyio.run(run, parser.parse_args().fake))
