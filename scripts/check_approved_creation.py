"""Synthetic MCP SDK authorization/replay checks. No real Codex human evidence."""

import argparse
import json
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.shared.message import SessionMessage

from check_mcp import require


ROOT = Path(__file__).resolve().parents[1]
TOOL = 'things_create_task_approved'


async def check():
    params = StdioServerParameters(command=sys.executable,
        args=[str(ROOT / 'tests/approved_server.py'), str(ROOT)], cwd=str(ROOT),
        env={'THINGS_ALLOW_WRITES': 'false'})
    report = {'status': 'FAIL', 'evidence': 'synthetic_sdk_not_physical_human', 'real_things_mutations': 0}
    with open(os.devnull, 'w') as errors:
        async with stdio_client(params, errlog=errors) as (read, write):
            requests = []
            confirm = True
            replay = False
            action = 'accept'
            async def respond(context, proposal):
                require('ONE REAL Things task' in proposal.message)
                requests.append(context.request_id)
                if replay:
                    await write.send(SessionMessage(message=types.JSONRPCMessage(types.JSONRPCResponse(
                        jsonrpc='2.0', id=requests[0], result={'action': 'accept', 'content': {'confirm': True}}))))
                return types.ElicitResult(action=action, content={'confirm': confirm} if action == 'accept' else None)
            async with ClientSession(read, write, elicitation_callback=respond) as session:
                await session.initialize()
                require(len((await session.list_tools()).tools) == 23)
                cases = []
                async def call(args, expected):
                    result = await session.call_tool(TOOL, args)
                    require(result.structuredContent['outcome'] == expected)
                    cases.append({'expected': expected, 'is_error': result.isError})
                    return result.structuredContent
                fields = {'fields': {'title': 'Buy milk'}}
                first = await call(fields, 'verified')
                confirm = False
                replay = True
                await call(fields, 'rejected')
                replay = False
                action = 'cancel'
                await call(fields, 'canceled')
                action = 'decline'
                await call(fields, 'rejected')
                action, confirm = 'accept', True
                project = await call({'fields': {'title': 'Review architecture'},
                    'destination': {'kind': 'project', 'id': 'project-a'}}, 'verified')
                require(project['id'] != first['id'])
                for extra in ('approved', 'elicitation_id', 'execution'):
                    invalid = await session.call_tool(TOOL, {**fields, extra: True})
                    require(invalid.isError and invalid.structuredContent['error']['code'] == 'INVALID_INPUT')
                legacy = await session.call_tool('things_create_task', {**fields, 'execution': 'execute'})
                require(legacy.isError and legacy.structuredContent['error']['code'] == 'READ_ONLY')
                info = (await session.call_tool('things_server_info', {})).structuredContent
                require(info['writes_enabled'] is False)
                require(len(requests) == len(set(requests)) == 5)
                report.update(status='PASS', form_requests=5, distinct_request_ids=True,
                    replayed_old_response_did_not_authorize_new_request=True,
                    ordinary_writes_enabled=False, cases=cases, test_calls=10,
                    diagnostic_calls=1, tool_calls_including_diagnostics=11,
                    protocol_discovery_calls=1, protocol_initializations=2)
        async with stdio_client(params, errlog=errors) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                unsupported = await session.call_tool(TOOL, {'fields': {'title': 'No form support'}})
                require(unsupported.isError and unsupported.structuredContent['outcome'] == 'unsupported_client')
                report['fresh_process_without_form_support'] = 'PASS'
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    print(json.dumps(anyio.run(check), indent=2))
