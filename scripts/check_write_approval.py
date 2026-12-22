"""Synthetic stdio creation previews and fail-closed execution; no Things access.

Requests are scripted, not independent natural-language destination resolution.
There is no trusted approval provider: an execute request must remain blocked.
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

from check_mcp import require


ROOT = Path(__file__).resolve().parents[1]


async def check():
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'tests/fake_server.py')],
        cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    requests = [
        ('Add Buy milk to my Things Inbox.', {'fields': {'title': 'Buy milk'}}),
        ('Add Review architecture to my Dev Roadmap project.', {
            'fields': {'title': 'Review architecture'},
            'destination': {'kind': 'project', 'id': 'project-a'}}),
        ('Add Submit application to Inbox with the Pending tag.', {
            'fields': {'title': 'Submit application', 'tags': ['Pending']}}),
        ('Add Renew passport to Inbox with a December 10 deadline.', {
            'fields': {'title': 'Renew passport', 'deadline': '2030-12-10'}}),
        ('Scheduled creation remains blocked.', {'fields': {'title': 'Synthetic', 'when': '2032-02-29'}}),
    ]
    measurements = []
    with open(os.devnull, 'w') as errors:
        async with stdio_client(params, errlog=errors) as streams:
            async with ClientSession(*streams) as session:
                initialized = await session.initialize()
                info = (await session.call_tool('things_server_info', {'compact': True})).structuredContent
                require(info['writes_enabled'] is False and info['approved_creation']['enabled'] is False)
                blocked = await session.call_tool('things_create_task_approved', requests[0][1])
                require(blocked.isError and blocked.structuredContent['outcome'] == 'integration_disabled')
                require(blocked.structuredContent['code'] == 'APPROVAL_INTEGRATION_DISABLED')
                for prompt, request in requests:
                    for execution in ('preview', 'execute'):
                        start = perf_counter()
                        result = await session.call_tool('things_create_task', {**request, 'execution': execution})
                        elapsed = (perf_counter() - start) * 1000
                        body = result.structuredContent
                        if execution == 'preview':
                            require(not result.isError and body['mutated'] is False)
                            require(body['outcome'] == 'preview' and body['id'] is None)
                            if 'when' not in request['fields']:
                                require(body['normalized_request']['fields'] == request['fields'])
                                require(body['normalized_request']['destination'] == request.get('destination', {'kind': 'builtin', 'id': 'Inbox'}))
                            else:
                                require('SCHEDULING_UNVERIFIED' in body['execution_blockers'])
                        else:
                            require(result.isError and body['error']['code'] == 'READ_ONLY')
                        measurements.append({'prompt': prompt, 'execution': execution,
                            'latency_ms': round(elapsed, 3),
                            'response_bytes': len(result.model_dump_json(by_alias=True, exclude_none=True).encode()),
                            'status': 'PASS'})
    return {'status': 'PASS', 'evidence': 'synthetic_stdio_scripted_requests',
        'tool_calls': len(measurements) + 2, 'protocol_initializations': 1,
        'ordinary_writes_enabled': info['writes_enabled'], 'form_route_enabled': info['approved_creation']['enabled'],
        'protocol_version': initialized.protocolVersion, 'schema_version': info['schema_version'],
        'calls': measurements, 'things_mutations': 0, 'ui_actions': 0,
        'project_id': 'synthetic_fixture_project-a_not_live_Dev_Roadmap',
        'tag_eligibility': 'permissive_fake_preflight_native_validation_in_existing_regressions',
        'deadline_year': 'explicit_synthetic_2030_not_inferred_from_prompt',
        'project_discovery_calls': 0, 'inbox_discovery_calls': 0,
        'human_confirmation_friction': 'not_exercised',
        'approved_execution': blocked.structuredContent['code']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake', action='store_true', required=True)
    parser.parse_args()
    print(json.dumps(anyio.run(check), indent=2))
