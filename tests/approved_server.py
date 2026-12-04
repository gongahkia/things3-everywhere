"""Production MCP server with exclusively synthetic native/URL I/O.

No automated approval callback. The real client supplies each form response.
"""

import json
from pathlib import Path
import sys
import time

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests'),
               str(ROOT / '.venv/lib/python3.11/site-packages')]

import anyio
from mcp.server.stdio import stdio_server
from things3_everywhere import server
from approved_creation_fixture import Fixture


async def main():
    fixture = Fixture()
    fixture.adapter.check_creation_backend('applescript')
    fixture.adapter.check_creation_backend('things_url')
    log = open(sys.argv[2], 'a', buffering=1) if len(sys.argv) > 2 else None
    requests = {}

    def record(event, **fields):
        if log:
            log.write(json.dumps({'event': event, 'unix_time': time.time(),
                                  'synthetic_dispatches': len(fixture.writes), **fields}) + '\n')

    class Input:
        async def __aiter__(self):
            stream = anyio.wrap_file(sys.stdin)
            async for line in stream:
                value = json.loads(line)
                if value.get('method') == 'tools/call':
                    args = value.get('params', {}).get('arguments', {})
                    requests[value['id']] = time.monotonic()
                    record('tool_called', request_id=value['id'], tool=value['params']['name'],
                           supplied_keys=sorted(args), field_names=sorted(args.get('fields', {})))
                elif 'result' in value:
                    result = value['result']
                    record('client_response', elicitation_id=value['id'],
                           action=result.get('action') if isinstance(result, dict) else None,
                           confirm=result.get('content', {}).get('confirm') if isinstance(result, dict) and isinstance(result.get('content'), dict) else None)
                yield line

    class Output:
        async def write(self, text):
            value = json.loads(text)
            if value.get('method') == 'elicitation/create':
                record('form_requested_not_ui_observed', elicitation_id=value['id'],
                       display_message=value['params']['message'])
            if value.get('id') in requests and 'result' in value:
                body = value['result'].get('structuredContent', {})
                record('tool_finished', request_id=value['id'], outcome=body.get('outcome'),
                       code=body.get('code', body.get('error', {}).get('code')),
                       task_id=body.get('id', body.get('error', {}).get('id')),
                       attempt_id=body.get('attempt_id'), response_bytes=len(text.encode()),
                       latency_ms=round((time.monotonic() - requests.pop(value['id'])) * 1000, 3),
                       production_writes_enabled=fixture.policy.enabled)
            sys.stdout.write(text)

        async def flush(self):
            sys.stdout.flush()

    server.configure_logging()
    record('started', things_access=False, automated_approval=False)
    instance = server.build_server(fixture.service)
    async with stdio_server(stdin=Input(), stdout=Output()) as streams:
        await instance.run(*streams, instance.create_initialization_options())


if __name__ == '__main__':
    anyio.run(main)
