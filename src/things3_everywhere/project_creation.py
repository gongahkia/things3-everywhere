"""One new project container; typed public verification, never task identity."""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
from threading import Lock
from time import monotonic
from urllib.parse import quote, urlencode

from . import validation as v
from .details import collection_record, collection_request
from .errors import BridgeError
from .url_creation import AddAttempt, CallbackAddress, CallbackResult, ProjectURLTransport, parse_callback

REQUEST_BYTES = 100000
RECEIPT_BYTES = 350000
RESPONSE_BYTES = 500000
EXECUTION_SECONDS = 300
ADMISSION_SECONDS = 180
_attempt = Lock()
BACKEND = 'things_url_add_project'
VERIFICATION = ['exact_returned_id', 'unique_application_project', 'actual_project_class',
                'exact_title_notes_tags_deadline_open_status', 'direct_area_relationship', 'zero_child_tasks']
RECOVERY = ('Keep the private receipt and exact returned ID. Inspect that ID read-only. Unknown creation '
            'without an ID requires human inspection. Never retry, fall back, compensate, delete or '
            'substitute a title. Any new attempt requires separate approval.')


def size(value):
    return len(json.dumps(value, ensure_ascii=True, separators=(',', ':')).encode('utf-8'))


def request_value(fields, area_id=None):
    fields = v.fields(fields, create=True)
    if len(fields.get('notes', '')) > 10000:
        raise BridgeError('URL_NOTES_LIMIT', 'Project URL notes support at most 10000 Unicode characters.')
    request = {'fields': fields}
    if area_id is not None:
        request['area_id'] = v.task_id(area_id)
    if size(request) > REQUEST_BYTES:
        raise BridgeError('PROJECT_LIMIT', 'Project request exceeds the 100000-byte serialized bound.')
    return request


def support_blockers(request):
    return ['PROJECT_AREA_UNVERIFIED'] if 'area_id' in request and set(request['fields']) != {'title'} else []


def require_support(request):
    if support_blockers(request):
        raise BridgeError('UNSUPPORTED_CREATION_COMBINATION',
                          'Project area execution supports supplied title only; optional area fields remain preview-only.')


def preflight_record(response, request):
    try:
        row = response['preflight']
        if type(row) is not dict or set(row) != {'exact_name_matches', 'unclassified_history_matches', 'tags_verified', 'area', 'duplicate_scope'}:
            raise ValueError()
        if type(row['exact_name_matches']) is not int or not 0 <= row['exact_name_matches'] <= 500:
            raise ValueError()
        if type(row['unclassified_history_matches']) is not int or not 0 <= row['unclassified_history_matches'] <= 500:
            raise ValueError()
        if row['tags_verified'] is not True or row['duplicate_scope'] != 'application_projects_and_logbook':
            raise ValueError()
        area = row['area']
        if 'area_id' not in request:
            if area is not None:
                raise ValueError()
        elif (type(area) is not dict or set(area) != {'kind', 'id', 'name', 'class_code', 'typed_matches', 'membership'}
              or area['kind'] != 'area' or area['id'] != request['area_id'] or area['class_code'] != 'tsaa'
              or type(area['typed_matches']) is not int or area['typed_matches'] != 1
              or area['membership'] != 'application_areas'):
            raise ValueError()
        else:
            v.text(area['name'], 'name', 500)
        return row
    except (KeyError, TypeError, ValueError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Project preflight returned incomplete or invalid evidence.') from None


def require_preflight(row):
    if row['exact_name_matches']:
        raise BridgeError('PROJECT_NAME_EXISTS', 'An exact project title already exists in the supported active/history collections.')
    if row['unclassified_history_matches']:
        raise BridgeError('PROJECT_HISTORY_NAME_UNVERIFIED', 'An exact historical title match has uncertain project classification; independent review is required.')


def area_membership_record(value, area_id):
    if (type(value) is not dict or set(value) != {'id', 'class_code', 'typed_matches', 'project_matches', 'source'}
            or value['id'] != area_id or value['class_code'] != 'tsaa'
            or type(value['typed_matches']) is not int or value['typed_matches'] != 1
            or type(value['project_matches']) is not int or not 0 <= value['project_matches'] <= 500
            or value['source'] != 'application_projects_direct_area_scan'):
        raise ValueError('typed area membership evidence required')
    return value


def project_record(response, id, area_id=None):
    try:
        if (response['typed_matches'] != 1 or type(response['typed_matches']) is not int
                or response['class_code'] != 'tspt'):
            raise ValueError()
        count = response['child_count']
        if type(count) is not int or count < 0:
            raise ValueError()
        project = collection_record(response, collection_request('project', id, True))
        result = {**project, 'typed_matches': 1, 'class_code': 'tspt', 'child_count': count}
        if area_id is not None:
            result['area_membership'] = area_membership_record(response['area_membership'], area_id)
        return result
    except (KeyError, TypeError, ValueError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Typed project identity or a required public property is unavailable or invalid.') from None


def expected_properties(request):
    return {'title': request['fields']['title'], 'notes': '', 'tags': [], 'deadline': None,
            'status': 'open', 'area_id': request.get('area_id'), 'child_count': 0, **request['fields']}


def verify(project, expected):
    if (project.get('typed_matches') != 1 or project.get('class_code') != 'tspt'
            or project.get('kind') != 'project' or project.get('membership') != 'application_projects'):
        raise ValueError('typed project required')
    for key, value in expected.items():
        observed = project['name' if key == 'title' else key]
        matches = set(observed) == set(value) if key == 'tags' else observed == value
        if not matches:
            raise ValueError('project postcondition mismatch')
    if expected.get('area_id') is not None:
        membership = area_membership_record(project['area_membership'], expected['area_id'])
        if membership['project_matches'] != 1:
            raise ValueError('project area membership mismatch')


def run(service, fields, execution='preview', area_id=None, *, clock=monotonic):
    v.execution(execution)
    request = request_value(fields, area_id)
    if execution == 'execute':
        service.policy.require(execution)
        require_support(request)
    if not _attempt.acquire(blocking=False):
        raise BridgeError('PROJECT_CREATION_BUSY', 'Another process-local project attempt is active; nothing was queued.')
    locked = False
    try:
        locked = service._writes.acquire(blocking=False)
        if not locked:
            raise BridgeError('PROJECT_CREATION_BUSY', 'Another write operation is active; nothing was queued.')
        deadline = clock() + EXECUTION_SECONDS
        preflight = service.adapter.prepare_project(**request)
        service.adapter.check_project_backend()
        expected = expected_properties(request)
        blocker = service.policy.preview_blocker('create_projects')
        blockers = ([blocker] if blocker else []) + support_blockers(request)
        if preflight['exact_name_matches']:
            blockers.append('PROJECT_NAME_EXISTS')
        if preflight['unclassified_history_matches']:
            blockers.append('PROJECT_HISTORY_NAME_UNVERIFIED')
        preview = {'operation': 'create_project', 'outcome': 'preview', 'id': None,
                   'normalized_request': request, 'creation_backend': BACKEND,
                   'backend_limits': {'notes_characters': 10000, 'request_bytes': REQUEST_BYTES},
                   'expected_properties': expected, 'preflight': preflight,
                   'execution_blockers': blockers, 'supported_for_execution': not support_blockers(request),
                   'verification_requirements': VERIFICATION, 'mutated': False, 'retry_safe': False,
                   'authorization': 'Separate approval of this exact project request, process-local THINGS_ALLOW_WRITES=true and execution=execute. Preview grants no approval.',
                   'semantics': 'Sequential non-atomic preflight and exact-ID readback; no title reservation or cross-process exactly-once guarantee. Unfiled area absence is a required observed postcondition, not inferred from omitted area-id. No children or scheduling parameters are sent.',
                   'recovery': RECOVERY}
        if 'area_id' in request:
            preview['verification_requirements'] = VERIFICATION + ['typed_exact_area', 'one_reverse_project_membership']
            preview['semantics'] = ('Exact area-id at creation; no later assignment. A bounded second application-project '
                                    'scan verifies direct area membership. Sequential public relationship reads are '
                                    'non-atomic, not independent data sources. No children or scheduling parameters are sent.')
        if size(preview) > RECEIPT_BYTES:
            raise BridgeError('PROJECT_LIMIT', 'Project preview exceeds the receipt bound.')
        if execution == 'preview':
            return preview
        require_preflight(preflight)
        if deadline - clock() < ADMISSION_SECONDS:
            raise BridgeError('PROJECT_TIMEOUT', 'Insufficient lifetime remains for one bounded project attempt.')
        try:
            id = service.adapter.create_project(**request, execution='execute')
        except BridgeError:
            raise
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNCERTAIN', 'Project creation outcome is unknown. Do not retry.', outcome='unknown') from None
        content_verified = destination_verified = None
        stage = 'receipt_validation'
        recovery_id = None
        try:
            recovery_id = v.task_id(id)
            stage = 'typed_project_readback'
            project = (service.adapter.inspect_project(id, area_id=request['area_id']) if 'area_id' in request
                       else service.adapter.inspect_project(id))
            if project['id'] != id:
                raise ValueError()
            stage = 'content_comparison'
            content_verified = False
            verify(project, {k: val for k, val in expected.items() if k not in ('area_id', 'child_count')})
            content_verified = True
            stage = 'organization_comparison'
            destination_verified = False
            verify(project, {k: expected[k] for k in ('area_id', 'child_count')})
            destination_verified = True
            result = {'operation': 'create_project', 'outcome': 'verified', 'id': id,
                      'project': project, 'creation_backend': BACKEND, 'creation_acknowledged': True,
                      'content_verified': True, 'destination_verified': True, 'mutated': True,
                      'retry_safe': False, 'verified_properties': preview['verification_requirements'], 'recovery': RECOVERY}
            if size(result) > RECEIPT_BYTES:
                stage = 'receipt_limit'
                raise ValueError()
            return result
        except (Exception, KeyboardInterrupt):
            raise BridgeError('WRITE_UNVERIFIED', 'Project creation was acknowledged but the complete request could not be verified. ' + RECOVERY,
                              outcome='accepted_unverified', affected_id=recovery_id,
                              verification_stage=stage, verification_code='PROJECT_POSTCONDITION_UNVERIFIED',
                              creation_acknowledged=True, content_verified=content_verified,
                              destination_verified=destination_verified) from None
    finally:
        if locked:
            service._writes.release()
        _attempt.release()


@dataclass(frozen=True)
class PreparedProject:
    fields_json: str = field(repr=False)
    area_id: str | None = field(repr=False)
    callbacks: CallbackAddress = field(repr=False)
    url: str = field(repr=False)

    @property
    def fields(self):
        return json.loads(self.fields_json)


def prepare_project_add(fields, area_id, callbacks):
    request = request_value(fields, area_id)
    fields = request['fields']
    if not isinstance(callbacks, CallbackAddress):
        v.invalid('Explicit loopback callbacks are required.')
    parameters = {'title': request['fields']['title']}
    for name in ('notes', 'deadline'):
        if name in fields:
            parameters[name] = fields[name]
    if 'tags' in fields:
        parameters['tags'] = ','.join(fields['tags'])
    if area_id is not None:
        parameters['area-id'] = area_id
    for event in ('success', 'error', 'cancel'):
        parameters['x-' + event] = callbacks.url(event)
    return PreparedProject(json.dumps(request['fields']), area_id, callbacks,
                           'things:///add-project?' + urlencode(parameters, quote_via=quote, safe=''))


class ProjectAttempt(AddAttempt):
    def _validate_prepared(self, prepared):
        if not isinstance(prepared, PreparedProject):
            v.invalid('A prepared project add request is required.')
        canonical = prepare_project_add(prepared.fields, prepared.area_id, prepared.callbacks)
        if canonical.url != prepared.url:
            v.invalid('Prepared URL differs from the validated project request.')

    def _require_support(self):
        require_support(request_value(self.prepared.fields, self.prepared.area_id))

    def receive(self, target, host):
        with self._lock:
            previous = self.result
            if previous is not None and previous.task_id is not None and host == self.prepared.callbacks.authority:
                current = parse_callback(target, self.prepared.callbacks)
                if current is not None and current.task_id is not None and current.task_id != previous.task_id:
                    self._result = CallbackResult('acknowledged_unverified', 'conflicting_callback', previous.task_id)
                    return 409
            return super().receive(target, host)


class ProjectContainerURLTransport(ProjectURLTransport):
    def _validate(self, fields, area_id):
        if self.validate_destination is None:
            raise BridgeError('PREFLIGHT_UNAVAILABLE', 'A supported project preflight read is required.')
        request = request_value(fields, area_id)
        row = preflight_record({'preflight': self.validate_destination(**request)}, request)
        require_preflight(row)

    def _send(self, prepared, execution, *, deadline):
        self.policy.require(execution)
        require_support(request_value(prepared.fields, prepared.area_id))
        if prepare_project_add(prepared.fields, prepared.area_id, prepared.callbacks).url != prepared.url:
            v.invalid('Prepared project URL differs from the validated request.')
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise BridgeError('WRITE_UNCERTAIN', 'Project callback deadline expired before dispatch.', outcome='unknown')
        self.policy.dispatch('create_projects')
        result = self.run(['/usr/bin/osascript', str(Path(__file__).with_name('open_add_project_url.applescript'))],
                          input=json.dumps({'url': prepared.url, 'execution': execution}).encode(),
                          capture_output=True, timeout=min(20, remaining), check=False,
                          env={**os.environ, 'THINGS_ALLOW_WRITES': 'true'})
        if result.returncode or result.stdout.strip() != b'dispatched':
            raise BridgeError('WRITE_UNCERTAIN', 'Project URL dispatch was not confirmed.', outcome='unknown')

    def create_project(self, fields, *, area_id=None, execution='preview'):
        request = request_value(fields, area_id)
        self.policy.require(execution)
        require_support(request)
        attempt = None
        try:
            self._validate(fields, area_id)
            with self._receiver() as receiver:
                prepared = prepare_project_add(fields, area_id, receiver.address(self.nonce_factory()))
                attempt = ProjectAttempt(prepared, self.policy, ttl=60, clock=self.clock)
                receiver.attach(attempt)
                self._validate(fields, area_id)
                attempt.dispatch_once(lambda url: self._send(prepared, execution, deadline=attempt.deadline), execution=execution)
                result = receiver.wait()
        except BaseException as error:
            known = attempt.result if attempt is not None else None
            if known is not None and known.task_id is not None:
                raise BridgeError('WRITE_UNVERIFIED', 'Project acknowledgment requires exact-ID recovery inspection. ' + RECOVERY,
                                  outcome='accepted_unverified', affected_id=known.task_id, creation_acknowledged=True,
                                  verification_stage='project_callback', verification_code='CALLBACK_INTERRUPTED') from None
            if attempt is not None and attempt.dispatched:
                raise BridgeError('WRITE_UNCERTAIN', 'Project creation outcome is unknown. ' + RECOVERY, outcome='unknown') from None
            if isinstance(error, BridgeError):
                raise
            raise BridgeError('CALLBACK_UNAVAILABLE', 'Project callback startup or pre-dispatch validation failed.') from None
        if result.event == 'success' and result.task_id is not None:
            return v.task_id(result.task_id)
        if result.outcome == 'acknowledged_unverified':
            raise BridgeError('WRITE_UNVERIFIED', 'Project callback did not establish one unambiguous ID. ' + RECOVERY,
                              outcome='accepted_unverified', affected_id=result.task_id, creation_acknowledged=True,
                              verification_stage='project_callback', verification_code='CALLBACK_ID_INVALID')
        raise BridgeError('WRITE_UNCERTAIN', 'Project callback failed or was missing. ' + RECOVERY, outcome='unknown',
                          verification_stage='project_callback', verification_code='CALLBACK_UNCONFIRMED')
