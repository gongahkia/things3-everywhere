"""Server-held one-request creation; host form responses are the trust boundary."""

from functools import partial
import json
from time import monotonic
from threading import Event, Lock
from uuid import uuid4

import anyio

from .errors import BridgeError, unexpected_error
from .safety import _authorize_creation
from .tools import VALIDATORS
from . import validation as v


TOOL = 'things_create_task_approved'
TTL = 120
DISPLAY_BYTES = 65536
# Source gate: change only after production-style synthetic interactive acceptance.
PRODUCTION_READY = False


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def normalize(arguments):
    if type(arguments) is not dict or not VALIDATORS[TOOL].is_valid(arguments):
        v.invalid('Arguments do not match approved creation; approval tokens and execution flags are not accepted.')
    destination = v.destination(arguments.get('destination'))
    fields = v.creation_fields(arguments['fields'], destination)
    if 'when' in fields:
        raise BridgeError('SCHEDULING_UNVERIFIED', 'Scheduled creation remains blocked; confirmation cannot authorize it.')
    v.require_creation_support(fields, destination)
    return {'fields': fields, 'destination': destination}


def snapshot(preview):
    return {key: preview[key] for key in
            ('normalized_request', 'destination', 'default_properties', 'creation_backend')}


def display(preview, attempt_id):
    body = {'operation': 'Create a Things task', 'attempt_id': attempt_id,
            'destination': preview['destination'],
            'supplied_fields': preview['normalized_request']['fields'],
            'omitted_fields_use_these_defaults': preview['default_properties']}
    message = ('Create a Things task\n'
               'Confirming will create ONE REAL Things task with exactly the request below.\n'
               'True + Enter: authorize. False + Enter: reject. Esc: cancel.\n'
               'This is separate from permission to call the tool. Valid for 120 seconds.\n'
               + json.dumps(body, indent=2, ensure_ascii=True))
    if len(message.encode()) > DISPLAY_BYTES:
        raise BridgeError('APPROVAL_DISPLAY_LIMIT', 'The complete approval exceeds 64 KiB; no truncated approval or write is permitted.')
    return message


async def run(service, arguments, session, *, clock=monotonic):
    attempt_id = uuid4().hex
    phase = 'validate'
    dispatched = False
    cancellation = (Event(), Lock())

    def receipt(outcome, code=None):
        body = {'outcome': outcome, 'attempt_id': attempt_id, 'phase': phase,
                'mutated': False, 'retry_safe': False, 'authorization_exported': False}
        if code:
            body['code'] = code
        return body, code is not None

    try:
        normalized = normalize(arguments)
        if not service.approved_creation:
            return receipt('integration_disabled', 'APPROVAL_INTEGRATION_DISABLED')
        capabilities = session.client_params.capabilities.elicitation if session.client_params else None
        if capabilities is None or capabilities.form is None:
            return receipt('unsupported_client', 'APPROVAL_UNAVAILABLE')
        if not service._approval_gate.acquire(blocking=False):
            return receipt('rejected', 'APPROVAL_BUSY')
    except BridgeError as error:
        return {'error': error.public()}, True
    except Exception:
        return receipt('unsupported_client', 'APPROVAL_UNAVAILABLE')

    try:
        envelope = canonical(normalized)
        phase = 'preflight'
        preview = await anyio.to_thread.run_sync(partial(service.create_task, **json.loads(envelope)))
        bound = canonical(snapshot(preview))
        service.adapter.check_creation_backend(preview['creation_backend'])
        message = display(preview, attempt_id)
        expires = clock() + TTL
        phase = 'awaiting_approval'
        try:
            with anyio.fail_after(TTL):
                response = await session.elicit_form(message, {
                    'type': 'object', 'properties': {'confirm': {
                        'type': 'boolean', 'title': 'Create this real Things task', 'default': False}},
                    'required': ['confirm']})
        except TimeoutError:
            return receipt('expired', 'APPROVAL_EXPIRED')
        except Exception:
            return receipt('canceled', 'APPROVAL_UNAVAILABLE')
        if clock() >= expires:
            return receipt('expired', 'APPROVAL_EXPIRED')
        action, content = getattr(response, 'action', None), getattr(response, 'content', None)
        if action == 'cancel':
            return receipt('canceled')
        if action == 'decline':
            return receipt('rejected')
        if (action != 'accept' or type(content) is not dict or set(content) != {'confirm'}
                or type(content['confirm']) is not bool):
            return receipt('rejected', 'APPROVAL_RESPONSE_INVALID')
        if content['confirm'] is False:
            return receipt('rejected')

        phase = 'revalidate'

        def execute():
            nonlocal phase, dispatched
            # another thread may finish a legacy write during confirmation; never
            # hold the shared lock while awaiting a human or queue a stale grant.
            with service._writes:
                if clock() >= expires:
                    raise BridgeError('APPROVAL_EXPIRED', 'Creation approval expired before revalidation.')
                if canonical(normalize(arguments)) != envelope:
                    raise BridgeError('APPROVAL_INVALIDATED', 'Approved input changed before revalidation.')
                current = service.create_task(**json.loads(envelope), start_lists=False)
                if canonical(snapshot(current)) != bound:
                    raise BridgeError('APPROVAL_INVALIDATED', 'Preflight no longer matches the exact approved presentation.')
                request = json.loads(envelope)
                with _authorize_creation(service.policy, request['fields'], request['destination'], expires, clock,
                                         cancellation=cancellation) as permit:
                    phase = 'dispatching'
                    try:
                        result = service._create_and_verify(request['fields'], request['destination'], current['creation_backend'])
                    finally:
                        dispatched = permit.consumed
                    if not dispatched:
                        raise BridgeError('WRITE_UNCERTAIN', 'The backend did not produce a valid dispatch receipt.', outcome='unknown')
                phase = 'verified'
                result.update(attempt_id=attempt_id, phase=phase, authorization_exported=False)
                return result

        # Observe interruption while waiting for the worker. Before native
        # consumption it revokes this grant; afterward finish bounded readback.
        done, completed = anyio.Event(), {}
        async def worker():
            with anyio.CancelScope(shield=True):
                try:
                    completed['result'] = await anyio.to_thread.run_sync(execute)
                except BaseException as error:
                    completed['error'] = error
                finally:
                    done.set()
        try:
            async with anyio.create_task_group() as group:
                group.start_soon(worker)
                try:
                    await done.wait()
                except anyio.get_cancelled_exc_class():
                    with cancellation[1]:
                        cancellation[0].set()
                    with anyio.CancelScope(shield=True):
                        await done.wait()
        except anyio.get_cancelled_exc_class():
            pass
        if 'error' in completed:
            raise completed['error']
        return completed['result'], False
    except anyio.get_cancelled_exc_class():
        if dispatched:
            return {'error': BridgeError('WRITE_UNCERTAIN', 'Client interruption left an unknown creation outcome.', outcome='unknown').public()}, True
        return receipt('canceled', 'APPROVAL_INTERRUPTED')
    except BridgeError as error:
        if not dispatched and error.code == 'APPROVAL_INTERRUPTED':
            return receipt('canceled', error.code)
        if not dispatched and error.code in ('APPROVAL_INVALIDATED', 'APPROVAL_EXPIRED'):
            return receipt('expired' if error.code == 'APPROVAL_EXPIRED' else 'invalidated', error.code)
        if not dispatched and phase == 'revalidate':
            return receipt('invalidated', error.code)
        return {'error': error.public(), 'attempt_id': attempt_id, 'phase': phase}, True
    except Exception:
        if not dispatched:
            return receipt('invalidated', 'APPROVAL_INVALIDATED')
        return {'error': unexpected_error().public(), 'attempt_id': attempt_id, 'phase': phase}, True
    finally:
        service._approval_gate.release()
