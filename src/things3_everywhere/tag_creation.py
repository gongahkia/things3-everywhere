"""One top-level native tag; exact returned identity, never name-based recovery."""
import json
import unicodedata
from threading import Lock

from . import validation as v
from .errors import BridgeError

BACKEND = 'applescript_make_tag'
REQUEST_BYTES = 8192
RESPONSE_BYTES = 200000
SCAN_CAP = 500
_attempt = Lock()
RECOVERY = ('Preserve the private receipt and any exact returned tag ID. Inspect only that ID read-only. '
            'Never retry, recover identity by name, fall back, repair or delete. A new attempt requires separate approval.')


def request_value(fields):
    if type(fields) is not dict or 'title' not in fields:
        v.invalid('Tag creation requires a fields object with title.')
    if set(fields) != {'title'}:
        raise BridgeError('UNSUPPORTED_FIELD', 'Tag creation supports title only; parent assignment is unsupported.')
    title = v.text(fields['title'], 'title', 80, nonempty=True)
    if title != title.strip() or any(c in title for c in ',\r\n\u0085\u2028\u2029'):
        v.invalid('One tag name must have no commas, line breaks or surrounding whitespace.')
    request = {'fields': {'title': title}}
    if len(json.dumps(request, ensure_ascii=True).encode()) > REQUEST_BYTES:
        v.invalid('Tag request exceeds the input budget.')
    return request


def folded(name):
    """Case- and Unicode-insensitive form for spotting names a person would read as the same."""
    return unicodedata.normalize('NFKC', name).casefold()


def validate_hierarchy(records):
    parents = {row['id']: row['parent_tag_id'] for row in records}
    for id in parents:
        seen = set()
        parent = id
        while parent is not None:
            if parent in seen or parent not in parents:
                raise BridgeError('TAG_HIERARCHY_INVALID', 'Tag hierarchy contains a cycle or missing ancestor; no partial results.')
            seen.add(parent)
            parent = parents[parent]


def preflight_record(response):
    try:
        row = response['preflight']
        if type(row) is not dict or set(row) != {'scanned_count', 'exact_name_matches', 'ambiguous_name_matches', 'scope', 'complete'}:
            raise ValueError()
        for key in ('scanned_count', 'exact_name_matches', 'ambiguous_name_matches'):
            if type(row[key]) is not int or not 0 <= row[key] <= SCAN_CAP:
                raise ValueError()
        if (row['scope'] != 'application_tags' or row['complete'] is not True
                or row['exact_name_matches'] + row['ambiguous_name_matches'] > row['scanned_count']):
            raise ValueError()
        return row
    except (KeyError, TypeError, ValueError):
        raise BridgeError('INVALID_RESPONSE', 'Complete bounded typed tag preflight evidence is required.') from None


def tag_record(response, id):
    try:
        row = response['tag']
        if (type(row) is not dict or set(row) != {'kind', 'id', 'name', 'parent_tag_id'}
                or row['kind'] != 'tag' or row['id'] != id
                or response['class_code'] != 'tstg' or type(response['typed_matches']) is not int
                or response['typed_matches'] != 1 or response['membership'] != 'application_tags'):
            raise ValueError()
        v.task_id(row['id'])
        v.text(row['name'], 'name', 20000)
        if row['parent_tag_id'] is not None:
            v.task_id(row['parent_tag_id'])
        return {**row, 'class_code': 'tstg', 'typed_matches': 1, 'membership': 'application_tags'}
    except (KeyError, TypeError, ValueError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Exact typed tag identity, name and explicit parent observation are required.') from None


def run(service, fields, execution='preview'):
    request = request_value(fields)
    v.execution(execution)
    if execution == 'execute':
        service.policy.require(execution)
    if not _attempt.acquire(blocking=False):
        raise BridgeError('TAG_CREATION_BUSY', 'Another process-local tag attempt is active; nothing was queued.')
    locked = False
    try:
        locked = service._writes.acquire(blocking=False)
        if not locked:
            raise BridgeError('TAG_CREATION_BUSY', 'Another write operation is active; nothing was queued.')
        service.adapter.check_tag_backend()
        preflight = service.adapter.prepare_tag(**request)
        blocker = service.policy.preview_blocker('create_tags')
        blockers = [blocker] if blocker else []
        if preflight['exact_name_matches']:
            blockers.append('TAG_NAME_EXISTS')
        if preflight['ambiguous_name_matches']:
            blockers.append('TAG_NAME_AMBIGUOUS')
        expected = {'name': request['fields']['title'], 'parent_tag_id': None}
        if execution == 'preview':
            return {'operation': 'create_tag', 'outcome': 'preview', 'id': None,
                    'normalized_request': request, 'creation_backend': BACKEND, 'preflight': preflight,
                    'expected_properties': expected, 'supported_for_execution': True,
                    'execution_blockers': blockers, 'mutated': False, 'retry_safe': False,
                    'verification_requirements': ['exact_returned_id', 'unique_application_tag', 'actual_tstg_class',
                                                  'exact_name', 'observed_parent_absent'],
                    'authorization': 'Separate exact-request approval, process-local THINGS_ALLOW_WRITES=true and execution=execute.',
                    'semantics': 'Title maps exactly to native name. Complete bounded sequential preflight is not a reservation. '
                                 'Preview dispatches no creation, binds no callback and performs no navigation. No usage count is inferred.',
                    'recovery': RECOVERY}
        if 'TAG_NAME_EXISTS' in blockers:
            raise BridgeError('TAG_NAME_EXISTS', 'An exact tag name exists; no existing tag is selected.')
        if 'TAG_NAME_AMBIGUOUS' in blockers:
            raise BridgeError('TAG_NAME_AMBIGUOUS', 'A case or Unicode-equivalent tag name exists.')
        try:
            id = service.adapter.create_tag(**request, execution='execute')
        except BridgeError:
            raise
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNCERTAIN', 'Tag creation outcome is unknown. ' + RECOVERY, outcome='unknown') from None
        recovery_id = None
        stage = 'receipt_validation'
        try:
            recovery_id = v.task_id(id)
            stage = 'typed_tag_readback'
            tag = service.adapter.inspect_tag(id)
            if tag_record({'tag': {k: tag[k] for k in ('kind', 'id', 'name', 'parent_tag_id')},
                           **{k: tag[k] for k in ('class_code', 'typed_matches', 'membership')}}, id) != tag:
                raise ValueError()
            stage = 'tag_postconditions'
            if any(tag[key] != value for key, value in expected.items()):
                raise ValueError()
            return {'operation': 'create_tag', 'outcome': 'verified', 'id': id, 'tag': tag,
                    'creation_backend': BACKEND, 'creation_acknowledged': True, 'content_verified': True,
                    'destination_verified': True, 'mutated': True, 'retry_safe': False, 'recovery': RECOVERY}
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNVERIFIED', 'Tag creation acknowledged but complete typed readback failed. ' + RECOVERY,
                              outcome='accepted_unverified', affected_id=recovery_id, creation_acknowledged=True,
                              verification_stage=stage, verification_code='TAG_POSTCONDITION_UNVERIFIED') from None
    finally:
        if locked:
            service._writes.release()
        _attempt.release()
