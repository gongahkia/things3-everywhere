"""Bounded, non-atomic orchestration of the existing verified creation path."""
import json
from threading import Lock
from time import monotonic

from . import validation as v
from .errors import BridgeError

MAX_TASKS = 5
REQUEST_BYTES = 524288
NOTES_CHARACTERS = 100000
NOTES_BYTES = 262144
PREVIEW_BYTES = 750000
RECEIPT_BYTES = 350000
RESPONSE_BYTES = 2600000
RESULT_BYTES = 8000000
EXECUTION_SECONDS = 900
ITEM_RESERVE_SECONDS = 180
_attempt = Lock()

SEMANTICS = ('Sequential, non-atomic creation in caller order. Preflight is not a reservation or '
             'authorization. Stop on any nonverified result; no retry, rollback, repair or automatic restart.')
RECOVERY = ('Keep every item receipt and exact recovery ID private. Inspect acknowledged IDs read-only; '
            'unknown outcomes without an ID require human inspection. Never infer identity from a title. '
            'Do not retry or restart the remainder automatically. A new request requires separate approval.')


def size(value):
    return len(json.dumps(value, ensure_ascii=True, separators=(',', ':')).encode('utf-8'))


def limit_error():
    return BridgeError('CREATION_BATCH_LIMIT', 'Creation batch exceeds a documented resource limit.')


def envelope(tasks, execution):
    v.execution(execution)
    if type(tasks) is not list or not 1 <= len(tasks) <= MAX_TASKS:
        v.invalid('tasks must contain one to five task requests.')
    try:
        if size({'tasks': tasks, 'execution': execution}) > REQUEST_BYTES:
            raise limit_error()
    except (TypeError, ValueError, UnicodeError, RecursionError):
        v.invalid('tasks must contain bounded JSON task requests.')


def item_request(item):
    if type(item) is not dict or 'fields' not in item or set(item) - {'fields', 'destination'}:
        v.invalid('Each task requires fields and an optional destination; unknown arguments are rejected.')
    if 'destination' in item and item['destination'] is None:
        v.invalid('A supplied destination must be an object; omit it for the default destination.')
    destination = v.destination(item.get('destination'))
    fields = v.creation_fields(item['fields'], destination)
    # preserve omission for the singular scheduling preview contract.
    return {'fields': fields, **({'destination': destination} if 'destination' in item else {})}


def _error(item, error):
    item.update(outcome='rejected_before_dispatch', error=error.public())


def run(service, tasks, execution='preview', *, clock=monotonic):
    envelope(tasks, execution)
    if not _attempt.acquire(blocking=False):
        raise BridgeError('CREATION_BATCH_BUSY', 'Another process-local batch attempt is active; no request was queued.')
    locked = False
    try:
        locked = service._writes.acquire(blocking=False)
        if not locked:
            raise BridgeError('CREATION_BATCH_BUSY', 'Another write operation is active; no request was queued.')
        return _run_locked(service, tasks, execution, clock)
    finally:
        if locked:
            service._writes.release()
        _attempt.release()


def _run_locked(service, tasks, execution, clock):
    deadline = clock() + EXECUTION_SECONDS
    items, normalized, titles = [], [], {}
    note_characters = note_bytes = 0
    # validate every entry before any backend read or creation.
    for index, raw in enumerate(tasks):
        item = {'index': index, 'outcome': 'not_attempted'}
        items.append(item)
        try:
            request = item_request(raw)
            normalized.append(request)
            title = request['fields']['title']
            titles.setdefault(title, []).append(index)
            notes = request['fields'].get('notes', '')
            note_characters += len(notes)
            note_bytes += len(notes.encode('utf-8'))
        except BridgeError as error:
            normalized.append(None)
            _error(item, error)
    for indices in titles.values():
        if len(indices) > 1:
            for index in indices:
                _error(items[index], BridgeError('DUPLICATE_TITLE', 'Task titles must be distinct within a batch (exact Unicode comparison).'))
    if note_characters > NOTES_CHARACTERS or note_bytes > NOTES_BYTES:
        for item in items:
            _error(item, limit_error())
    for item, request in zip(items, normalized):
        if item['outcome'] == 'rejected_before_dispatch':
            continue
        try:
            if clock() >= deadline:
                raise BridgeError('CREATION_BATCH_TIMEOUT', 'Batch preflight lifetime expired; no creation was dispatched.')
            preview = service.create_task(**request, start_lists=False)
            service.adapter.check_creation_backend(preview['creation_backend'])
            blockers = list(preview['execution_blockers'])
            if v.destination(request.get('destination'))['kind'] == 'area':
                blockers.append('BATCH_AREA_UNVERIFIED')
            item.update(normalized_request=preview['normalized_request'], destination=preview['destination'],
                        creation_backend=preview['creation_backend'], backend_limits=preview['backend_limits'],
                        expected_properties={**preview['fields'], **preview['default_properties']},
                        execution_blockers=blockers,
                        supported_for_execution=not any(code not in {
                            'READ_ONLY', 'APPROVAL_REQUIRED', 'APPROVAL_UNAVAILABLE',
                            'PERMISSION_SCOPE', 'PERMISSION_EXPIRED', 'PERMISSION_REVOKED',
                        } for code in blockers))
        except BridgeError as error:
            _error(item, error)
        except Exception:
            _error(item, BridgeError('PREFLIGHT_UNAVAILABLE', 'Creation preflight could not be completed.'))
    result = {'operation': 'create_batch', 'outcome': 'preview', 'requested_count': len(tasks),
              'items': items, 'verified_count': 0, 'attempted_count': 0, 'retry_safe': False,
              'mutated': False, 'semantics': SEMANTICS, 'recovery': RECOVERY,
              'authorization': 'Separate explicit approval of the exact batch, process-local THINGS_ALLOW_WRITES=true, and execution=execute. Preview grants no approval.',
              'execution_blockers': sorted({code for item in items for code in item.get('execution_blockers', [])})}
    rejected = any(item['outcome'] == 'rejected_before_dispatch' for item in items)
    if rejected:
        result['outcome'] = 'rejected_before_dispatch'
        result['execution_blockers'].append('BATCH_PREFLIGHT_FAILED')
    if size(result) > PREVIEW_BYTES:
        raise limit_error()
    if execution == 'preview' or rejected:
        return result
    if result['execution_blockers']:
        for item in items:
            if item.get('execution_blockers'):
                _error(item, BridgeError('BATCH_EXECUTION_BLOCKED', 'Item execution requirements are not satisfied.'))
        result['outcome'] = 'rejected_before_dispatch'
        return result
    service.policy.require(execution)
    for item, request in zip(items, normalized):
        if deadline - clock() < ITEM_RESERVE_SECONDS:
            _error(item, BridgeError('CREATION_BATCH_TIMEOUT', 'Insufficient batch lifetime remains for another bounded creation.'))
            result['outcome'] = 'stopped'
            break
        # singular creation repeats eligibility/tag checks immediately before dispatch.
        try:
            service.adapter.check_creation_backend(item['creation_backend'])
        except BridgeError as error:
            _error(item, error)
            result['outcome'] = 'stopped'
            break
        except (Exception, KeyboardInterrupt):
            _error(item, BridgeError('PREFLIGHT_UNAVAILABLE', 'Dispatch prerequisites could not be rechecked.'))
            result['outcome'] = 'stopped'
            break
        if deadline - clock() < ITEM_RESERVE_SECONDS:
            _error(item, BridgeError('CREATION_BATCH_TIMEOUT', 'Insufficient batch lifetime remains after prerequisite checks.'))
            result['outcome'] = 'stopped'
            break
        try:
            receipt = service.create_task(**request, execution='execute', start_lists=False)
            item['outcome'] = receipt['outcome']
            item['receipt'] = receipt
        except BridgeError as error:
            item['outcome'] = error.outcome if error.outcome in ('accepted_unverified', 'unknown') else 'rejected_before_dispatch'
            item['receipt'] = {'error': error.public()}
        except (Exception, KeyboardInterrupt):
            item['outcome'] = 'unknown'
            item['receipt'] = {'error': BridgeError('WRITE_UNCERTAIN', 'Batch creation was interrupted; inspect Things before any manual retry.', outcome='unknown').public()}
        if item['outcome'] != 'rejected_before_dispatch':
            result['attempted_count'] += 1
        # retain bounded receipts and recovery identity even if a backend violates its output contract.
        if size(item['receipt']) > RECEIPT_BYTES:
            receipt = item['receipt']
            recovery_id = receipt.get('id', receipt.get('error', {}).get('id'))
            item['receipt'] = {'error': BridgeError('WRITE_UNVERIFIED', 'Receipt exceeded its resource limit; inspect the exact recovery ID.',
                               outcome='accepted_unverified', affected_id=recovery_id).public()}
            item['outcome'] = 'accepted_unverified'
        if item['outcome'] == 'verified' and any(
                previous.get('receipt', {}).get('id') == item['receipt']['id']
                for previous in items[:item['index']]):
            item['outcome'] = 'accepted_unverified'
            item['error'] = BridgeError('DUPLICATE_CREATED_ID', 'Creation returned an earlier item identity; inspect the retained receipts.',
                                        outcome='accepted_unverified', affected_id=item['receipt']['id']).public()
        if item['outcome'] == 'verified':
            result['verified_count'] += 1
        else:
            result['outcome'] = 'stopped'
            break
    else:
        result['outcome'] = 'verified'
    # unknown dispatch cannot truthfully be described as no mutation.
    result['mutated'] = None if any(item['outcome'] in ('unknown', 'accepted_unverified') for item in items) else result['verified_count'] > 0
    return result
