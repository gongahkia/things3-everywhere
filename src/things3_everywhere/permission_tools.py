"""Connect permissions to the client's MCP form approval channel."""

from functools import partial
import hashlib
import json

import anyio

from .approved_creation import DISPLAY_BYTES, TTL
from .errors import BridgeError
from .permissions import mutation_capability
from .tools import dispatch, validate_call


async def confirm(service, context, message):
    if not service.policy.form:
        raise BridgeError('APPROVAL_UNAVAILABLE',
                          'This client does not offer MCP forms. Set up Touch ID approval with `things3-everywhere approval setup`, use a form-capable client, or configure a scoped trusted session locally.')
    if len(message.encode('utf-8')) > DISPLAY_BYTES:
        raise BridgeError('APPROVAL_DISPLAY_LIMIT', 'The complete request exceeds the approval display limit.')
    if not service._approval_gate.acquire(blocking=False):
        raise BridgeError('APPROVAL_BUSY', 'Answer the current approval form before requesting another.')
    try:
        with anyio.fail_after(TTL):
            response = await context.session.elicit_form(
                message, {'type': 'object', 'properties': {'confirm': {
                    'type': 'boolean', 'title': 'Approve this Things request', 'default': False}},
                    'required': ['confirm']}, related_request_id=context.request_id)
    except TimeoutError:
        raise BridgeError('APPROVAL_EXPIRED', 'The confirmation form expired.') from None
    except Exception:
        raise BridgeError('APPROVAL_UNAVAILABLE', 'The client could not complete the form. No permission was granted.') from None
    finally:
        service._approval_gate.release()
    if response.action == 'cancel':
        raise BridgeError('APPROVAL_CANCELED', 'The confirmation was canceled.')
    if response.action != 'accept' or type(response.content) is not dict or (
        set(response.content) != {'confirm'} or response.content['confirm'] is not True
    ):
        raise BridgeError('APPROVAL_DENIED', 'The requested permission was not approved.')


def _local(service):
    gate = getattr(service, 'mcp_approval', None)
    return gate if gate is not None and gate.active() else None


def _client(context):
    try:
        info = context.session.client_params.clientInfo
        name = ' '.join(str(info.name).split())[:40]
        return name or None
    except AttributeError:
        return None


async def touch_id(service, method, *args):
    """Run one Touch ID approval off the event loop; one prompt at a time."""
    if not service._approval_gate.acquire(blocking=False):
        raise BridgeError('APPROVAL_BUSY', 'Answer the current approval before requesting another.')
    try:
        await anyio.to_thread.run_sync(partial(method, *args))
    finally:
        service._approval_gate.release()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode('ascii')).hexdigest()


async def manage(service, context, arguments):
    policy = service.policy
    action = arguments.get('action', 'status')
    if action == 'request':
        capabilities = arguments.get('capabilities')
        if not capabilities:
            raise BridgeError('INVALID_INPUT', 'A permission request needs explicit capabilities.')
        minutes = arguments.get('minutes')
        generation = policy.request_scope(capabilities)
        duration = f'{minutes} minutes' if minutes is not None else 'the lifetime of this MCP connection'
        started = policy.clock()
        gate = _local(service)
        if gate is not None:
            await touch_id(service, gate.approvals.approve_grant,
                           _digest({'capabilities': sorted(capabilities), 'minutes': minutes}),
                           capabilities, minutes, _client(context))
        else:
            await confirm(service, context, 'Allow these Things capabilities for ' + duration +
                          ' on this connection, including any conversations sharing it?\n' +
                          '\n'.join(sorted(capabilities)) + '\nThis replaces the current session grant.')
            if policy.clock() >= started + TTL:
                raise BridgeError('APPROVAL_EXPIRED', 'The permission request expired.')
        policy.grant(generation, capabilities, minutes)
    elif action == 'restrict' and arguments.get('capabilities') and 'minutes' not in arguments:
        policy.restrict(arguments['capabilities'])
    elif action == 'restrict' or 'capabilities' in arguments or 'minutes' in arguments:
        raise BridgeError('INVALID_INPUT', 'Capabilities and minutes are only accepted for a scope request.')
    elif action in ('read_only', 'interactive'):
        policy.reduce('read-only' if action == 'read_only' else 'interactive')
    status = policy.status()
    gate = getattr(service, 'mcp_approval', None)
    if gate is not None:
        status['approval_method'] = 'touch_id' if gate.active() else 'client_form'
    return {'permissions': status}, False


async def run(service, context, name, arguments):
    policy = service.policy
    try:
        policy.bind(context.session)
        if name == 'things_permissions':
            validate_call(name, arguments)
            return await manage(service, context, arguments)
        if name == 'things_change' and isinstance(arguments, dict) and arguments.get('apply') is True:
            from .changes import run_mcp
            validate_call(name, arguments)
            return await run_mcp(service, context, arguments)
        force_form = name == 'things_create_task_approved'
        if force_form or (isinstance(arguments, dict) and arguments.get('execution') == 'execute'):
            validate_call(name, arguments)
            capability = mutation_capability(name, arguments)
            if capability is not None:
                count = len(arguments['tasks']) if name == 'things_create_tasks' else 1
                permit, needs_form = policy.plan(capability, count, force_form=force_form)
                if force_form:
                    name, arguments = 'things_create_task', {**arguments, 'execution': 'execute'}
                gate = _local(service) if needs_form else None
                if gate is not None:
                    # Same Touch ID window as the command line, naming the exact change.
                    preview, failed = await anyio.to_thread.run_sync(
                        partial(dispatch, service, name, {**arguments, 'execution': 'preview'}))
                    if failed:
                        return preview, True
                    from .assistant import describe
                    try:
                        summary = describe(service, name, arguments, preview)
                    except Exception:
                        summary = name + ' ' + json.dumps(arguments, ensure_ascii=True)
                    session_expiry = permit.expires
                    await touch_id(service, gate.approvals.approve_request,
                                   _digest({'tool': name, 'arguments': arguments}), summary, capability,
                                   _client(context))
                    permit.expires = policy.clock() + TTL
                    if session_expiry is not None:
                        permit.expires = min(permit.expires, session_expiry)
                elif needs_form:
                    expires = policy.clock() + TTL
                    if permit.expires is not None:
                        expires = min(expires, permit.expires)
                    permit.expires = expires
                    summary = ''
                    if name in ('things_delete_task', 'things_delete_project', 'things_restore_task', 'things_restore_project',
                                'things_update_project', 'things_update_area', 'things_update_tag', 'things_create_task_under_heading',
                                'things_create_project_with_headings'):
                        # Name what is deleted; an ID alone is not informed approval.
                        from .assistant import describe
                        preview, failed = await anyio.to_thread.run_sync(
                            partial(dispatch, service, name, {**arguments, 'execution': 'preview'}))
                        if failed:
                            return preview, True
                        summary = describe(service, name, arguments, preview) + '\n'
                    await confirm(service, context, 'Execute this exact Things request once?\n' + summary +
                                  json.dumps({'tool': name, 'arguments': arguments}, indent=2, ensure_ascii=True))
                with policy.use(permit):
                    return await anyio.to_thread.run_sync(partial(dispatch, service, name, arguments),
                                                          abandon_on_cancel=True)
        return await anyio.to_thread.run_sync(partial(dispatch, service, name, arguments))
    except BridgeError as error:
        return {'error': error.public()}, True
