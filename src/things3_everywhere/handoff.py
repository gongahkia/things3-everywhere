"""Bounded process-local snapshots for human edits; no mutation dispatch."""

from copy import deepcopy
from secrets import token_urlsafe, token_hex
from hashlib import sha256
import re
from threading import RLock
from time import monotonic

from .adapter import parse_task
from .errors import BridgeError, recovery
from . import validation as v

VALUE_OMITTED = object()


class Handoffs:
    TTL = 900
    CAPACITY = 32
    TOMBSTONE_CAPACITY = 128
    FIELDS = ('title', 'notes', 'tags', 'deadline', 'status')

    def __init__(self, adapter, *, clock=monotonic):
        self.adapter = adapter
        self.clock = clock
        self._sessions = {}
        self.instance_id = token_hex(16)
        self._tombstones = {}
        self._lock = RLock()

    def _read(self, id, *, allow_logbook=False):
        task = self.adapter.get_handoff_task(id, allow_logbook=allow_logbook)
        if task.id != id:
            raise BridgeError('INVALID_RESPONSE', 'Things returned a different task ID.')
        checked = parse_task([task.id, task.title, task.notes, task.status, task.tags, task.deadline])
        return {key: deepcopy(getattr(checked, key)) for key in self.FIELDS}

    def _retire(self, token, reason):
        self._sessions.pop(token, None)
        key = sha256(token.encode('ascii')).hexdigest()
        self._tombstones.pop(key, None)
        self._tombstones[key] = (reason, self.clock() + self.TTL)
        while len(self._tombstones) > self.TOMBSTONE_CAPACITY:
            del self._tombstones[next(iter(self._tombstones))]

    def _expire(self):
        now = self.clock()
        for key, (_, expires) in list(self._tombstones.items()):
            if now >= expires:
                del self._tombstones[key]
        for token, session in list(self._sessions.items()):
            if now >= session['expires']:
                self._retire(token, 'SESSION_EXPIRED')

    def _session(self, session_id):
        self._expire()
        if not isinstance(session_id, str) or not re.fullmatch(
                r'h1\.[0-9a-f]{32}\.[A-Za-z0-9_-]{32}', session_id):
            return None, 'SESSION_HANDLE_INVALID'
        if session_id.split('.')[1] != self.instance_id:
            # this identifies a namespace mismatch, not proof of prior issuance or restart.
            return None, 'SESSION_INSTANCE_MISMATCH'
        session = self._sessions.get(session_id)
        if session is not None:
            return session, None
        key = sha256(session_id.encode('ascii')).hexdigest()
        return None, self._tombstones.get(key, ('SESSION_UNKNOWN', None))[0]

    @staticmethod
    def _equal(before, after, key):
        return set(before[key]) == set(after[key]) if key == 'tags' else before[key] == after[key]

    @staticmethod
    def _result(outcome, reason=None, **details):
        result = {'outcome': outcome, 'reason': reason, 'mutated': False, **details}
        if recovery(reason):
            result['recovery'] = recovery(reason)
        return result

    @staticmethod
    def _failure(error, *, movement=False):
        # Do not forward arbitrary adapter exception messages or error codes.
        code = error.code if isinstance(error, BridgeError) else 'INTERNAL_ERROR'
        if code == 'TASK_LOOKUP_AMBIGUOUS' or (movement and code in {
                'IDENTITY_CONFLICT', 'MOVEMENT_READ_CONFLICT', 'DESTINATION_INELIGIBLE'}):
            return Handoffs._result('inconclusive', code)
        allowed = {'NOT_FOUND', 'PERMISSION_DENIED', 'TIMEOUT', 'APP_UNAVAILABLE',
                   'INVALID_RESPONSE', 'ITEM_KIND_UNSUPPORTED', 'SCRIPT_FAILED',
                   'APP_NOT_FOUND', 'MACOS_REQUIRED', 'INVALID_CONFIG',
                   'DICTIONARY_UNAVAILABLE', 'UNSUPPORTED_INTERFACE', 'SCRIPT_UNAVAILABLE'}
        if movement:
            allowed |= {'PROPERTY_UNAVAILABLE', 'PROPERTY_LIMIT'}
        return Handoffs._result('unavailable', code if code in allowed else 'READ_FAILED')

    def prepare(self, id, operation, value=VALUE_OMITTED, destination=VALUE_OMITTED):
        id = v.task_id(id)
        if operation == 'move':
            from .details import movement_destination
            if value is not VALUE_OMITTED:
                v.invalid('Manual movement requires omission of value.')
            return self._prepare_move(id, movement_destination(destination))
        if destination is not VALUE_OMITTED:
            v.invalid('Only manual movement accepts a destination.')
        mapping = {'rename': 'title', 'replace_notes': 'notes', 'change_deadline': 'deadline'}
        if operation == 'clear_deadline':
            if value is not VALUE_OMITTED:
                v.invalid('Deadline clearing requires omission of value.')
            field, value = 'deadline', None
        elif operation == 'cancel':
            if value is not VALUE_OMITTED:
                v.invalid('Cancellation requires omission of value.')
            field, value = 'status', 'canceled'
        elif operation == 'complete':
            if value is VALUE_OMITTED:
                value = None
            if value is not None:
                v.invalid('Completion takes no replacement value.')
            field, value = 'status', 'completed'
        elif isinstance(operation, str) and operation in mapping:
            field = mapping[operation]
            value = v.fields({field: value})[field]
        else:
            v.invalid('Unsupported manual proposal operation.')
        with self._lock:
            self._expire()
            if len(self._sessions) >= self.CAPACITY:
                raise BridgeError('HANDOFF_LIMIT', 'Too many active handoffs; wait for expiration.')
            try:
                before = self._read(id)
            except Exception as error:
                return self._failure(error)
            if operation == 'cancel' and before['status'] == 'canceled':
                return self._result('inconclusive', 'ALREADY_CANCELED',
                                    operation=operation, id=id, current={'status': 'canceled'},
                                    proposed={'status': 'canceled'}, automatic_execution=False,
                                    message='The task is already canceled. No handoff session was created.')
            if operation in ('complete', 'cancel') and before['status'] != 'open':
                return self._result('inconclusive', 'INITIAL_STATUS_NOT_OPEN')
            if operation == 'clear_deadline' and before['deadline'] is None:
                return self._result('inconclusive', 'NO_DEADLINE_TO_CLEAR',
                                    operation=operation, id=id, current={'deadline': None},
                                    proposed={'deadline': None}, automatic_execution=False,
                                    message='There is no deadline to clear. No handoff session was created.')
            token = 'h1.' + self.instance_id + '.' + token_urlsafe(24)
            self._sessions[token] = {'id': id, 'before': before, 'field': field,
                                     'value': value, 'expires': self.clock() + self.TTL,
                                     'reveal_attempted': False}
            return self._result('prepared', session_id=token, expires_in_seconds=self.TTL,
                                operation=operation, id=id, title=before['title'],
                                current={field: deepcopy(before[field])}, proposed={field: value},
                                preserve_fields=[key for key in self.FIELDS if key != field],
                                instructions={
                                    'rename': 'In Things, replace only the title with the proposed title.',
                                    'replace_notes': 'In Things, replace all notes with the proposed notes; empty text clears them.',
                                    'change_deadline': 'In Things, set the deadline to the proposed local calendar date, not the start date.',
                                    'clear_deadline': 'In Things, remove only the deadline from this exact to-do. Leave Start/When and every other field unchanged.',
                                    'complete': 'In Things, mark this exact to-do completed, not canceled; verification also checks Logbook.',
                                    'cancel': 'After separate reveal approval, manually cancel this exact to-do in Things, not complete or delete it. Preserve title, notes, tags, deadline and Start/When; verification also checks Logbook.',
                                }[operation],
                                next_step='Request approval before revealing. After the manual change, verify once with this session_id; no separate task read is needed.',
                                limitations='Only title, notes, observed tags, deadline and status are compared. Recurrence and tag inheritance remain unknown; verification does not prove who made a change.',
                                already_matches=before[field] == value,
                                recurrence='unknown', automatic_execution=False)

    def _prepare_move(self, id, destination):
        with self._lock:
            self._expire()
            if len(self._sessions) >= self.CAPACITY:
                raise BridgeError('HANDOFF_LIMIT', 'Too many active handoffs; wait for expiration.')
            try:
                snapshot = self.adapter.get_movement_snapshot(id, destination)
            except Exception as error:
                return self._failure(error, movement=True)
            if snapshot['fields']['status'] != 'open':
                return self._result('inconclusive', 'INITIAL_STATUS_NOT_OPEN')
            current = deepcopy(snapshot['parent'])
            proposed = {'project_id': destination['id'], 'area_id': None}
            if current == proposed:
                return self._result('inconclusive', 'ALREADY_IN_DESTINATION', id=id,
                                    operation='move', current=current, proposed=proposed,
                                    automatic_execution=False)
            token = 'h1.' + self.instance_id + '.' + token_urlsafe(24)
            self._sessions[token] = {'id': id, 'before': deepcopy(snapshot['fields']),
                                     'movement': deepcopy(snapshot), 'destination': deepcopy(destination),
                                     'expires': self.clock() + self.TTL, 'reveal_attempted': False}
            return self._result('prepared', session_id=token, expires_in_seconds=self.TTL,
                                operation='move', id=id, title=snapshot['fields']['title'],
                                source_parent=current, destination=deepcopy(snapshot['destination']),
                                current=current, proposed=proposed, preserve_fields=list(self.FIELDS),
                                instructions='After separate reveal approval, manually move this exact to-do to the identified project in Things. Preserve title, full notes, deadline, status, direct tags and Start/When. Do not change tags to compensate for inheritance.',
                                next_step='Request separate reveal approval. Only the user moves the task; after they report completion, verify once with this session_id.',
                                limitations='Bounded sequential revalidation is not atomic and cannot establish the actor. Observed tag provenance is unknown; changed tags block complete verification. Start/When, recurrence and unsupported fields are not compared.',
                                consistency='bounded_revalidation_non_atomic',
                                recurrence='unknown', automatic_execution=False)

    def reveal(self, session_id):
        with self._lock:
            session, reason = self._session(session_id)
            if session is None:
                return self._result('inconclusive', reason)
            if session['reveal_attempted']:
                return self._result('inconclusive', 'REVEAL_ALREADY_ATTEMPTED')
            session['reveal_attempted'] = True
            try:
                movement = session.get('movement')
                observed = self.adapter.get_movement_snapshot(session['id'], session['destination']) if movement else None
                after = observed['fields'] if movement else self._read(session['id'])
                changed = [key for key in self.FIELDS if not self._equal(session['before'], after, key)]
                if movement:
                    if movement['parent'] != observed['parent']:
                        changed.append('parent_context')
                    if movement['destination'] != observed['destination']:
                        changed.append('destination')
                if changed:
                    self._retire(session_id, 'STATE_CHANGED_BEFORE_REVEAL')
                    return self._result('inconclusive', 'STATE_CHANGED_BEFORE_REVEAL',
                                        changed_fields=changed,
                                        message='The baseline changed before reveal. Stop and review the exact task; this session is retired.')
                if self.clock() >= session['expires']:
                    self._retire(session_id, 'SESSION_EXPIRED')
                    return self._result('inconclusive', 'SESSION_EXPIRED')
                returned_id = self.adapter.reveal_task(session['id'])
                if returned_id != session['id']:
                    raise BridgeError('INVALID_RESPONSE', 'Reveal returned a different task ID.')
            except Exception as error:
                if session.get('movement'):
                    self._retire(session_id, 'REVEAL_FAILED')
                return self._failure(error, movement=bool(session.get('movement')))
            return self._result('revealed', 'MANUAL_EDIT_REQUIRED',
                                message='Make only the prepared change in Things, then verify once with the same session_id.')

    def verify(self, session_id):
        with self._lock:
            session, reason = self._session(session_id)
            if session is None:
                return self._result('inconclusive', reason)
            # Consume on every verification attempt, including failed reads.
            self._retire(session_id, 'SESSION_CONSUMED')
            if session.get('movement'):
                return self._verify_move(session_id, session)
            try:
                after = self._read(session['id'], allow_logbook=True)
            except Exception as error:
                return self._failure(error)
            if self.clock() >= session['expires']:
                self._retire(session_id, 'SESSION_EXPIRED')
                return self._result('inconclusive', 'SESSION_EXPIRED')
            field = session['field']
            def equal(key):
                return self._equal(session['before'], after, key)
            changed = [key for key in self.FIELDS if not equal(key)]
            extra = [key for key in changed if key != field]
            matched = after[field] == session['value']
            outcome = 'verified' if matched and not extra else 'mismatched'
            reason = None
            message = 'The proposed value was observed on the same ID; all other compared fields are unchanged.'
            if extra:
                reason = 'UNEXPECTED_FIELDS_CHANGED'
                message = 'Other compared fields changed. Review them manually; this result cannot attribute changes to a person or process.'
            elif not matched:
                reason = 'PROPOSED_VALUE_NOT_OBSERVED'
                message = 'The proposed value was not observed. Review the exact task manually; this verification session is consumed.'
            if matched and session['before'][field] == session['value'] and not extra:
                outcome, reason = 'inconclusive', 'ALREADY_MATCHED_BEFORE'
                message = 'The value already matched at preparation; no new change can be established.'
            return self._result(outcome, reason, message=message,
                                expected_change_observed=matched and field in changed,
                                changed_fields=changed, unexpected_fields=extra,
                                compared_fields=list(self.FIELDS))

    def _verify_move(self, session_id, session):
        try:
            observed = self.adapter.get_movement_snapshot(session['id'], session['destination'])
        except Exception as error:
            return {**self._failure(error, movement=True), 'placement_verified': None,
                    'content_fields_preserved': None, 'observed_tags_changed': None,
                    'overall_verification': 'inconclusive'}
        if self.clock() >= session['expires']:
            self._retire(session_id, 'SESSION_EXPIRED')
            return self._result('inconclusive', 'SESSION_EXPIRED', placement_verified=None,
                                content_fields_preserved=None, observed_tags_changed=None,
                                overall_verification='inconclusive')
        before, after = session['before'], observed['fields']
        changed = [key for key in self.FIELDS if not self._equal(before, after, key)]
        placement = (after['status'] == 'open' and observed['parent'] == {
            'project_id': session['destination']['id'], 'area_id': None})
        content = not any(key in changed for key in ('title', 'notes', 'deadline'))
        tags_changed = 'tags' in changed
        outcome, reason = 'verified', None
        if not placement:
            outcome, reason = 'mismatched', 'PROPOSED_PLACEMENT_NOT_OBSERVED'
        elif not content:
            outcome, reason = 'mismatched', 'UNEXPECTED_FIELDS_CHANGED'
        elif tags_changed:
            outcome, reason = 'inconclusive', 'OBSERVED_TAGS_CHANGED'
        return self._result(outcome, reason, placement_verified=placement,
                            content_fields_preserved=content, observed_tags_changed=tags_changed,
                            observed_tag_difference={'added': sorted(set(after['tags']) - set(before['tags'])),
                                                     'removed': sorted(set(before['tags']) - set(after['tags']))},
                            overall_verification=outcome, expected_change_observed=placement,
                            current_parent=observed['parent'], changed_fields=changed,
                            unexpected_fields=changed, compared_fields=[*self.FIELDS, 'parent_context'],
                            consistency='bounded_revalidation_non_atomic',
                            message='Placement and supported fields were compared on the same exact ID. Changed observed tags may reflect inheritance or edits; direct-tag integrity and the actor cannot be established. No corrective action was performed.')
