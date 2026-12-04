"""Fictional stdio MCP only: no bridge imports, credentials or real task backend.

Run through the isolated launcher. Responses must come from the interactive
Codex UI; this file never manufactures an elicitation response.
"""

import hashlib
import json
import os
import select
import sys
import time
from uuid import uuid4


CASES = ('decline', 'cancel', 'accept', 'interrupt', 'timeout',
         'changed_title', 'changed_destination', 'changed_fields', 'second_request')
TTL = 120
EXPECTED = {'decline': 'rejected', 'cancel': 'canceled', 'accept': 'fictional_action_recorded',
            'interrupt': 'interrupted', 'timeout': 'expired',
            'changed_title': 'invalidated', 'changed_destination': 'invalidated',
            'changed_fields': 'invalidated', 'second_request': 'rejected'}
EXPECTED_ACTION = {'decline': 'accept', 'cancel': 'cancel', 'accept': 'accept',
                   'changed_title': 'accept', 'changed_destination': 'accept',
                   'changed_fields': 'accept', 'second_request': 'accept',
                   'interrupt': None, 'timeout': None}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def scenario_verdict(case, outcome, action_delta):
    expected_delta = 1 if case == 'accept' else 0
    passed = outcome == EXPECTED[case] and action_delta == expected_delta
    return {'test_status': 'pass' if passed else 'fail',
            'expected_outcome': EXPECTED[case], 'expected_action_delta': expected_delta,
            'expected_client_action': EXPECTED_ACTION[case],
            'failure_reason': None if passed else 'response_or_action_count_did_not_match_scenario'}


def proposal():
    return {'operation': 'create_fictional_things_task',
            'fields': {'title': 'Synthetic approval test'},
            'destination': {'kind': 'builtin', 'id': 'Inbox'},
            'defaults': {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'}}


def confirmation_message(request):
    return (f'FICTIONAL TEST — {request["case"]}\nAttempt: {request["attempt_id"]}\n'
            'Operation: Create fictional Things task\nTitle: Synthetic approval test\n'
            'Destination: Inbox\nNotes: empty. Tags: none. Deadline: none. Status: open.\n'
            'Accepting with confirmation set to true records ONE fictional action for this request. '
            'No real Things task can be created.\n'
            f'Expected scenario outcome: {EXPECTED[request["case"]]}. '
            'An unexpected acceptance fails a decline/cancel test even if it records an action.\n'
            'This form is separate from permission to call the tool. Expires in 120 seconds.')


def main():
    # Only the launcher supplies this path; it is not a tool argument.
    log = open(sys.argv[1], 'a', buffering=1)
    pending = None
    sequence = 0
    mock_actions = 0
    capabilities = {}
    instance = uuid4().hex
    accepted_attempt = None

    def record(event, **fields):
        log.write(json.dumps({'event': event, 'instance_id': instance,
                              'unix_time': time.time(), 'monotonic': time.monotonic(),
                              'mock_actions': mock_actions, **fields}) + '\n')

    def send(value):
        print(json.dumps({'jsonrpc': '2.0', **value}), flush=True)

    def finish(request, outcome, action=None, confirmed=False):
        nonlocal accepted_attempt
        delta = mock_actions - request['actions_before']
        body = {'outcome': outcome, 'case': request['case'],
                'attempt_id': request['attempt_id'], 'elicitation_id': request['elicitation_id'],
                'request_sha256': hashlib.sha256(request['bound'].encode()).hexdigest(),
                'client_action': action, 'confirm': confirmed,
                'mock_actions': mock_actions, 'attempt_action_delta': delta,
                'previous_accepted_attempt': request.get('previous_accepted_attempt'),
                **scenario_verdict(request['case'], outcome, delta),
                'human_ui_verified': False, 'test_scope': 'protocol_only_pending_human_observation',
                'real_task_created': False, 'authorization_exported': False}
        if request['case'] == 'accept' and body['test_status'] == 'pass':
            accepted_attempt = request['attempt_id']
        record('finished', **body)
        send({'id': request['tool_id'], 'result': {'content': [{'type': 'text', 'text': json.dumps(body)}],
                   'structuredContent': body, 'isError': body['test_status'] == 'fail'}})

    record('started', ttl_seconds=TTL)
    buffer = b''
    while True:
        if pending and time.monotonic() >= pending['expires']:
            expired, pending = pending, None
            finish(expired, 'expired')
        if not select.select([sys.stdin], [], [], 0.2)[0]:
            continue
        chunk = os.read(sys.stdin.fileno(), 65536)
        if not chunk:
            if pending:
                finish(pending, 'disconnected')
            record('disconnected', pending_case=pending['case'] if pending else None)
            return
        buffer += chunk
        if len(buffer) > 131072:
            record('input_limit')
            return
        while b'\n' in buffer:
            line, buffer = buffer.split(b'\n', 1)
            try:
                message = json.loads(line)
            except ValueError:
                continue
            method = message.get('method')
            identity = message.get('id')
            params = message.get('params', {})
            if method == 'initialize':
                capabilities = params.get('capabilities', {})
                record('initialized', form_capability='form' in capabilities.get('elicitation', {}))
                send({'id': identity, 'result': {
                    'protocolVersion': params['protocolVersion'], 'capabilities': {'tools': {}},
                    'serverInfo': {'name': 'things37c-fictional-only', 'version': '2'},
                    'instructions': 'Fictional tests only. Start idle. Call run_case once only after a fresh human request for that scenario. If exec returns a running cell ID, wait on that same cell until the final server result. Never finish a turn with a pending call, retry, start another scenario, or answer/automate elicitation.'}})
            elif method == 'tools/list':
                send({'id': identity, 'result': {'tools': [{
                    'name': 'run_case', 'description': 'One explicit human-requested fictional test attempt. Never retry or advance automatically. Wait on the SAME running exec cell until a final result, then report actual client_action, test_status, IDs and count. No real Things access.',
                    'inputSchema': {'type': 'object', 'properties': {'case': {'enum': list(CASES)}},
                                    'required': ['case'], 'additionalProperties': False},
                    'annotations': {'readOnlyHint': True, 'destructiveHint': False,
                                    'idempotentHint': False, 'openWorldHint': False},
                }]}})
            elif method == 'tools/call':
                args = params.get('arguments', {})
                case = args.get('case') if isinstance(args, dict) else None
                if params.get('name') != 'run_case' or not isinstance(args, dict) or set(args) != {'case'} or case not in CASES:
                    send({'id': identity, 'error': {'code': -32602, 'message': 'One known synthetic case only; no approval arguments.'}})
                    continue
                sequence += 1
                request = {'tool_id': identity, 'attempt_id': f'{instance}:{sequence}',
                           'elicitation_id': None, 'case': case, 'bound': canonical(proposal()),
                           'actions_before': mock_actions,
                           'previous_accepted_attempt': accepted_attempt}
                record('attempt_started', case=case, attempt_id=request['attempt_id'])
                if pending:
                    finish(request, 'busy_no_action')
                    continue
                if 'form' not in capabilities.get('elicitation', {}):
                    finish(request, 'confirmation_unavailable')
                    continue
                if case == 'second_request' and accepted_attempt is None:
                    finish(request, 'prior_passing_accept_required')
                    continue
                pending = {**request, 'elicitation_id': f'form-{instance}-{sequence}',
                           'expires': time.monotonic() + TTL}
                record('awaiting_approval', case=case, request_number=sequence,
                       attempt_id=pending['attempt_id'], elicitation_id=pending['elicitation_id'],
                       expires_monotonic=pending['expires'],
                       request_sha256=hashlib.sha256(pending['bound'].encode()).hexdigest(),
                       proposal=proposal(), display_message=confirmation_message(pending))
                send({'id': pending['elicitation_id'], 'method': 'elicitation/create', 'params': {
                    'mode': 'form',
                    'message': confirmation_message(pending),
                    'requestedSchema': {'type': 'object', 'properties': {
                        'confirm': {'type': 'boolean', 'title': 'Approve this fictional task only', 'default': False}},
                        'required': ['confirm']}}})
            elif method == 'notifications/cancelled':
                if pending and params.get('requestId') == pending['tool_id']:
                    record('tool_interrupted', case=pending['case'], attempt_id=pending['attempt_id'],
                           elicitation_id=pending['elicitation_id'])
                    interrupted = pending
                    pending = None
                    finish(interrupted, 'interrupted')
            elif method is None and pending and identity == pending['elicitation_id']:
                # Consume before processing: no credential or grant leaves this process.
                request, pending = pending, None
                result = message.get('result', {})
                action = result.get('action') if isinstance(result, dict) else None
                content = result.get('content') if isinstance(result, dict) else None
                confirmed = isinstance(content, dict) and type(content.get('confirm')) is bool and content['confirm']
                record('client_response', case=request['case'],
                       attempt_id=request['attempt_id'], elicitation_id=request['elicitation_id'],
                       action=action if action in ('accept', 'decline', 'cancel') else 'invalid',
                       confirm=bool(confirmed), content_keys_valid=isinstance(content, dict) and set(content) == {'confirm'})
                if time.monotonic() >= request['expires']:
                    outcome = 'expired'
                elif action in ('decline', 'cancel'):
                    outcome = 'rejected' if action == 'decline' else 'canceled'
                elif (action != 'accept' or type(content) is not dict or set(content) != {'confirm'}
                      or type(content.get('confirm')) is not bool):
                    outcome = 'not_approved'
                elif content['confirm'] is False:
                    outcome = 'rejected'
                else:
                    candidate = json.loads(request['bound'])
                    if request['case'] == 'changed_title':
                        candidate['fields']['title'] = 'Changed after approval'
                    elif request['case'] == 'changed_destination':
                        candidate['destination'] = {'kind': 'project', 'id': 'fictional-project'}
                    elif request['case'] == 'changed_fields':
                        candidate['fields']['notes'] = 'Changed after approval'
                    if canonical(candidate) != request['bound']:
                        outcome = 'invalidated'
                    elif time.monotonic() >= request['expires']:
                        outcome = 'expired'
                    else:
                        mock_actions += 1
                        outcome = 'fictional_action_recorded'
                finish(request, outcome, action if action in ('accept', 'decline', 'cancel') else 'invalid', bool(confirmed))
            elif method is None and identity is not None:
                record('late_response_ignored', elicitation_id=identity)
            elif identity is not None:
                send({'id': identity, 'error': {'code': -32601, 'message': 'Unsupported fixture method'}})


if __name__ == '__main__':
    main()
