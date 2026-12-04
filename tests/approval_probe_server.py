"""Harmless wire fixture for a real Codex client; no Things imports or writes.

Even an accepted elicitation only returns diagnostic JSON. This is deliberately
not an authorization provider and cannot be selected by production startup.
"""

import json
import sys


def send(value):
    print(json.dumps({'jsonrpc': '2.0', **value}), flush=True)


def main():
    capabilities = {}
    pending = {}
    sequence = 0
    for line in sys.stdin:
        message = json.loads(line)
        method = message.get('method')
        params = message.get('params', {})
        identity = message.get('id')
        if method == 'initialize':
            capabilities = params.get('capabilities', {})
            send({'id': identity, 'result': {
                'protocolVersion': params['protocolVersion'],
                'capabilities': {'tools': {}},
                'serverInfo': {'name': 'things37-harmless-probe', 'version': '1'},
            }})
        elif method == 'tools/list':
            send({'id': identity, 'result': {'tools': [{
                'name': 'probe', 'description': 'Synthetic approval diagnostic. Never mutates anything.',
                'inputSchema': {'type': 'object', 'properties': {
                    'elicit': {'type': 'boolean'}, 'title': {'type': 'string'},
                }, 'additionalProperties': False},
                'annotations': {'readOnlyHint': False, 'destructiveHint': True},
            }]}})
        elif method == 'tools/call':
            body = {'received_params': params, 'client_capabilities': capabilities,
                    'mutated': False, 'authorization_granted': False}
            if params.get('arguments', {}).get('elicit'):
                sequence += 1
                request_id = f'fixture-{sequence}'
                pending[request_id] = (identity, body)
                send({'id': request_id, 'method': 'elicitation/create', 'params': {
                    'mode': 'form',
                    'message': 'SYNTHETIC ONLY: Create task Buy milk in Inbox. No notes, tags or deadline. Defaults: open status. No real task will be created.',
                    'requestedSchema': {'type': 'object', 'properties': {
                        'confirm': {'type': 'boolean', 'title': 'Approve synthetic request'},
                    }, 'required': ['confirm']},
                }})
            else:
                respond(identity, body)
        elif identity in pending:
            original_id, body = pending.pop(identity)
            body['elicitation_response'] = message.get('result', message.get('error'))
            respond(original_id, body)
        elif method == 'notifications/cancelled':
            pending = {key: value for key, value in pending.items()
                       if value[0] != params.get('requestId')}
        elif identity is not None:
            send({'id': identity, 'error': {'code': -32601, 'message': 'Unsupported synthetic method'}})


def respond(identity, body):
    send({'id': identity, 'result': {
        'content': [{'type': 'text', 'text': json.dumps(body)}],
        'structuredContent': body, 'isError': False,
    }})


if __name__ == '__main__':
    main()
