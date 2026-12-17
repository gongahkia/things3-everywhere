"""Title-only native area creation, with exact typed identity and no recovery writes."""
import json
from threading import Lock

from . import validation as v
from .details import collection_record, collection_request
from .errors import BridgeError

BACKEND = 'applescript_make_area'
REQUEST_BYTES = 8192
RESPONSE_BYTES = 200000
SCAN_CAP = 500
NAME_BYTES = 2000000
_attempt = Lock()
RECOVERY = ('Preserve the private receipt and any exact returned area ID. Inspect only that ID read-only. '
            'Never retry, search by title to reconstruct identity, fall back, repair or delete. '
            'Another creation requires new separate approval.')


def request_value(fields):
    if type(fields) is not dict or 'title' not in fields:
        v.invalid('Area creation requires a fields object with title.')
    if set(fields) != {'title'}:
        raise BridgeError('UNSUPPORTED_FIELD', 'Area creation supports title only; all other fields are rejected.')
    request = {'fields': {'title': v.text(fields['title'], 'title', 500, nonempty=True)}}
    if len(json.dumps(request, ensure_ascii=True).encode()) > REQUEST_BYTES:
        v.invalid('Area request exceeds the input budget.')
    return request


def preflight_record(response):
    try:
        row = response['preflight']
        if type(row) is not dict or set(row) != {'scanned_count', 'exact_name_matches', 'scope'}:
            raise ValueError()
        if (type(row['scanned_count']) is not int or not 0 <= row['scanned_count'] <= SCAN_CAP
                or type(row['exact_name_matches']) is not int
                or not 0 <= row['exact_name_matches'] <= row['scanned_count']
                or row['scope'] != 'application_areas'):
            raise ValueError()
        return row
    except (KeyError, TypeError, ValueError):
        raise BridgeError('INVALID_RESPONSE', 'Area preflight evidence is missing or invalid.') from None


def area_record(response, id):
    try:
        if (type(response['typed_matches']) is not int or response['typed_matches'] != 1
                or response['class_code'] != 'tsaa'):
            raise ValueError()
        area = collection_record(response, collection_request('area', id))
        if len(area['tags']) != len(set(area['tags'])):
            raise ValueError()
        for key in ('direct_task_count', 'project_count'):
            if type(response[key]) is not int or not 0 <= response[key] <= SCAN_CAP:
                raise ValueError()
        return {**area, 'class_code': 'tsaa', 'typed_matches': 1,
                'direct_task_count': response['direct_task_count'], 'project_count': response['project_count']}
    except (KeyError, TypeError, ValueError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Typed area identity, properties or child counts are unavailable or invalid.') from None


def run(service, fields, execution='preview'):
    request = request_value(fields)
    v.execution(execution)
    if execution == 'execute':
        service.policy.require(execution)
    if not _attempt.acquire(blocking=False):
        raise BridgeError('AREA_CREATION_BUSY', 'Another process-local area attempt is active; nothing was queued.')
    locked = False
    try:
        locked = service._writes.acquire(blocking=False)
        if not locked:
            raise BridgeError('AREA_CREATION_BUSY', 'Another write operation is active; nothing was queued.')
        preflight = service.adapter.prepare_area(**request)
        blocker = service.policy.preview_blocker('create_areas')
        blockers = [blocker] if blocker else []
        if preflight['exact_name_matches']:
            blockers.append('AREA_NAME_EXISTS')
        expected = {'name': request['fields']['title'], 'tags': [], 'direct_task_count': 0, 'project_count': 0}
        if execution == 'preview':
            return {'operation': 'create_area', 'outcome': 'preview', 'id': None,
                    'normalized_request': request, 'creation_backend': BACKEND, 'preflight': preflight,
                    'expected_properties': expected, 'supported_for_execution': True,
                    'execution_blockers': blockers, 'mutated': False, 'retry_safe': False,
                    'verification_requirements': ['exact_returned_id', 'unique_application_area', 'actual_tsaa_class',
                        'exact_name', 'empty_observed_tags', 'zero_direct_tasks', 'zero_assigned_projects'],
                    'authorization': 'Separate exact-request approval, process-local THINGS_ALLOW_WRITES=true and execution=execute.',
                    'semantics': 'Title maps to native name. Sequential non-atomic preflight is not a reservation. '
                                 'Preview dispatches no creation, binds no callback and performs no navigation.',
                    'recovery': RECOVERY}
        if preflight['exact_name_matches']:
            raise BridgeError('AREA_NAME_EXISTS', 'An exact name already exists in the supported typed areas collection.')
        try:
            id = service.adapter.create_area(**request, execution='execute')
        except BridgeError:
            raise
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNCERTAIN', 'Area creation outcome is unknown. ' + RECOVERY,
                              outcome='unknown') from None
        stage = 'receipt_validation'
        recovery_id = None
        try:
            recovery_id = v.task_id(id)
            stage = 'typed_area_readback'
            area = service.adapter.inspect_area(id)
            if area['id'] != id or area['kind'] != 'area' or area['membership'] != 'application_areas':
                raise ValueError()
            stage = 'area_postconditions'
            if any(area[key] != value for key, value in expected.items()):
                raise ValueError()
            return {'operation': 'create_area', 'outcome': 'verified', 'id': id, 'area': area,
                    'creation_backend': BACKEND, 'creation_acknowledged': True,
                    'content_verified': True, 'destination_verified': True, 'mutated': True,
                    'retry_safe': False, 'recovery': RECOVERY}
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNVERIFIED', 'Area creation was acknowledged but complete typed verification failed. ' + RECOVERY,
                              outcome='accepted_unverified', affected_id=recovery_id,
                              creation_acknowledged=True, verification_stage=stage,
                              verification_code='AREA_POSTCONDITION_UNVERIFIED') from None
    finally:
        if locked:
            service._writes.release()
        _attempt.release()
