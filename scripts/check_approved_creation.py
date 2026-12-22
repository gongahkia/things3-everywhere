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
            forms = []
            confirm = True
            replay = False
            action = 'accept'
            async def respond(context, proposal):
                require('ONE REAL Things task' in proposal.message)
                schema = proposal.requestedSchema
                require(schema['required'] == ['confirm'] and list(schema['properties']) == ['confirm'])
                require(schema['properties']['confirm']['type'] == 'boolean')
                require(schema['properties']['confirm']['default'] is False)
                forms.append(json.loads(proposal.message[proposal.message.index('{'):]))
                requests.append(context.request_id)
                if replay:
                    await write.send(SessionMessage(message=types.JSONRPCMessage(types.JSONRPCResponse(
                        jsonrpc='2.0', id=requests[0], result={'action': 'accept', 'content': {'confirm': True}}))))
                return types.ElicitResult(action=action, content={'confirm': confirm} if action == 'accept' else None)
            async with ClientSession(read, write, elicitation_callback=respond) as session:
                initialized = await session.initialize()
                require(len((await session.list_tools()).tools) == 35)
                cases = []
                async def call(args, expected):
                    result = await session.call_tool(TOOL, args)
                    body = result.structuredContent
                    require(not result.isError and body['outcome'] == expected)
                    require(len(forms) == len(cases) + 1)
                    shown = forms[-1]
                    require(shown['attempt_id'] == body['attempt_id'])
                    require(shown['supplied_fields'] == args['fields'])
                    defaults = {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'}
                    require(shown['omitted_fields_use_these_defaults'] == {
                        key: value for key, value in defaults.items() if key not in args['fields']})
                    target = args.get('destination', {'kind': 'builtin', 'id': 'Inbox'})
                    require(all(shown['destination'][key] == value for key, value in target.items()))
                    require(shown['destination']['name'] == {'Inbox': 'Inbox', 'project-a': 'Dev Roadmap'}[target['id']])
                    cases.append({'expected': expected, 'is_error': result.isError})
                    return body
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
                project = await call({'fields': {'title': 'Review architecture', 'notes': 'Review the diagram.',
                    'tags': ['Pending'], 'deadline': '2030-12-10'},
                    'destination': {'kind': 'project', 'id': 'project-a'}}, 'verified')
                tagged = await call({'fields': {'title': 'Synthetic Inbox tag', 'tags': ['Pending']}}, 'verified')
                dated = await call({'fields': {'title': 'Synthetic Inbox date', 'deadline': '2030-12-10'}}, 'verified')
                require(len({item['id'] for item in (first, project, tagged, dated)}) == 4)
                for extra in ('approved', 'elicitation_id', 'execution'):
                    invalid = await session.call_tool(TOOL, {**fields, extra: True})
                    require(invalid.isError and invalid.structuredContent['error']['code'] == 'INVALID_INPUT')
                legacy = await session.call_tool('things_create_task', {**fields, 'execution': 'execute'})
                require(legacy.isError and legacy.structuredContent['error']['code'] == 'READ_ONLY')
                info = (await session.call_tool('things_server_info', {})).structuredContent
                require(info['writes_enabled'] is False)
                require(info['approved_creation']['enabled'] is True)
                model = info['capabilities']['operation_capabilities']
                require(len(model['tools'][TOOL]) == 3)
                for name in model['tools'][TOOL]:
                    require(model['operations'][name]['execution_blockers'] == [])
                require(model['operations']['create.inbox']['execution_blockers'] == ['READ_ONLY'])
                require(len(requests) == len(set(requests)) == len(cases) == 7)
                require(len({form['attempt_id'] for form in forms}) == len(cases))
                report.update(status='PASS', form_requests=len(requests), distinct_request_ids=True,
                    exact_form_payloads=True, distinct_attempt_ids=True,
                    protocol_version=initialized.protocolVersion, schema_version=info['schema_version'],
                    synthetic_form_route_enabled=True,
                    replayed_old_response_did_not_authorize_new_request=True,
                    ordinary_writes_enabled=False, cases=cases, test_calls=len(cases) + 5,
                    diagnostic_calls=1, tool_calls_including_diagnostics=len(cases) + 6,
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
