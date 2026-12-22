"""Process-local MCP permissions. Tool arguments request authority; the host grants it."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock
from time import monotonic, time

from . import validation as v
from .errors import BridgeError


DELETE = {'things_delete_task': 'delete_tasks', 'things_delete_project': 'delete_projects'}
RESTORE = {'things_restore_task': 'restore_tasks', 'things_restore_project': 'restore_projects'}
CREATE = {
    'things_create_task': 'create_tasks', 'things_create_tasks': 'create_tasks',
    'things_create_task_approved': 'create_tasks', 'things_create_project': 'create_projects',
    'things_create_area': 'create_areas', 'things_create_tag': 'create_tags',
    'things_create_task_under_heading': 'create_tasks',
    'things_create_project_with_headings': 'create_projects',
}
TASK_FIELDS = {
    'title': 'edit_tasks', 'notes': 'edit_tasks', 'tags': 'edit_tasks',
    'when': 'schedule_tasks', 'deadline': 'change_deadlines',
    'project_id': 'move_tasks', 'destination': 'move_tasks', 'area_id': 'move_tasks',
}
LIFECYCLE = {'open': 'reopen_tasks', 'completed': 'complete_tasks', 'canceled': 'cancel_tasks'}
PROJECT_FIELDS = {'title': 'edit_projects', 'notes': 'edit_projects', 'tags': 'edit_projects',
                  'deadline': 'edit_projects', 'when': 'edit_projects', 'area_id': 'move_projects'}
AREA = {'things_update_area': 'edit_areas', 'things_update_tag': 'edit_tags'}
PROJECT_LIFECYCLE = {'open': 'reopen_projects', 'completed': 'complete_projects', 'canceled': 'cancel_projects'}
# Added after the legacy write flag's scope was fixed; they must be named or approved.
NAMED_ONLY = (set(DELETE.values()) | set(RESTORE.values()) | set(PROJECT_FIELDS.values())
              | set(PROJECT_LIFECYCLE.values()) | set(AREA.values()))
CAPABILITIES = tuple(sorted(set(CREATE.values()) | set(TASK_FIELDS.values()) | set(LIFECYCLE.values())
                            | NAMED_ONLY))
_active = ContextVar('things_native_permission', default=None)


class PermissionRejected(BridgeError):
    """A rejection from before the native dispatch boundary."""


def existing_capability(fields):
    if 'status' in fields:
        return LIFECYCLE.get(fields['status'])
    return TASK_FIELDS.get(next(iter(fields), ''))


def project_capability(fields):
    if 'status' in fields:
        return PROJECT_LIFECYCLE.get(fields['status'])
    return PROJECT_FIELDS.get(next(iter(fields), ''))


def mutation_capability(name, args):
    if name in CREATE:
        return CREATE[name]
    if name in DELETE:
        return DELETE[name]
    if name in RESTORE:
        return RESTORE[name]
    if name == 'things_complete_task':
        return 'complete_tasks'
    if name == 'things_update_task':
        return existing_capability(args['fields'])
    if name == 'things_update_project':
        return project_capability(args['fields'])
    if name in AREA:
        return AREA[name]
    return None


def form_supported(session):
    params = session.client_params
    return params is not None and params.capabilities.elicitation is not None and (
        params.capabilities.elicitation.form is not None
        or not params.capabilities.elicitation.model_fields_set
    )


@dataclass
class Permit:
    policy: object
    generation: int
    capability: str
    expires: float | None
    remaining: int
    canceled: bool = False


class SessionPolicy:
    def __init__(self, env, *, clock=monotonic):
        self.clock = clock
        self.lock = RLock()
        self.connection = None
        self.form = None
        self.generation = 0
        self.expires = None
        self.capabilities = frozenset()
        self.config_error = None
        self.local_approval = None  # set by the MCP server when Touch ID approval is available
        legacy = env.get('THINGS_ALLOW_WRITES')
        profile = env.get('THINGS_PERMISSION_PROFILE')
        if legacy is not None and legacy != 'true':
            profile = 'read-only'
        elif profile is None:
            profile = 'trusted-session' if legacy == 'true' else 'interactive'
            if legacy == 'true':
                # The legacy flag keeps its original scope; later capabilities must be named or approved.
                self.capabilities = frozenset(CAPABILITIES) - NAMED_ONLY
        if profile == 'trusted-session' and 'THINGS_WRITE_CAPABILITIES' in env:
            self.capabilities = frozenset(env['THINGS_WRITE_CAPABILITIES'].split(','))
        if profile not in ('read-only', 'interactive', 'trusted-session') or (
            profile == 'trusted-session' and (not self.capabilities or self.capabilities - set(CAPABILITIES))
        ):
            self.config_error = 'Set THINGS_PERMISSION_PROFILE and valid comma-separated THINGS_WRITE_CAPABILITIES as documented.'
            profile = 'read-only'
        self.startup_profile = self.profile = profile
        if profile != 'trusted-session':
            self.capabilities = frozenset()
        self.ceiling = frozenset(CAPABILITIES) if profile == 'interactive' else self.capabilities

    def bind(self, session):
        with self.lock:
            if self.connection is None:
                self.connection = session
                self.form = form_supported(session)
            elif self.connection is not session:
                raise PermissionRejected('PERMISSION_CONNECTION_MISMATCH', 'Use a separate stdio server for this connection.')

    @property
    def enabled(self):
        with self.lock:
            return self.profile == 'trusted-session' and not self._expired()

    def _expired(self):
        return self.expires is not None and self.clock() >= self.expires

    def status(self):
        with self.lock:
            expired = self._expired()
            expires_at = (datetime.fromtimestamp(time() + self.expires - self.clock(), timezone.utc).isoformat()
                          if self.expires is not None else None)
            return {'profile': 'read-only' if expired else self.profile,
                    'startup_profile': self.startup_profile, 'capabilities': sorted(self.ceiling),
                    'approved_capabilities': [] if expired else sorted(self.capabilities),
                    'expires_at': expires_at, 'expired': expired,
                    'client_form_approval': self.form, 'configuration_issue': self.config_error,
                    'scope': 'this stdio connection and process; shared across conversations using it'}

    def reduce(self, profile='read-only'):
        with self.lock:
            if profile == 'interactive' and self.startup_profile != 'interactive':
                raise PermissionRejected('PERMISSION_SCOPE', 'The startup profile does not allow interactive mode.')
            self.profile = profile
            self.capabilities = frozenset()
            self.expires = None
            self.generation += 1

    def restrict(self, capabilities):
        requested = frozenset(capabilities)
        with self.lock:
            if self.profile != 'trusted-session' or self._expired() or not requested <= self.capabilities:
                raise PermissionRejected('PERMISSION_SCOPE', 'Restriction must be a subset of the current session grant.')
            self.capabilities = requested
            self.generation += 1

    def preview_blocker(self, capability):
        with self.lock:
            permit = _active.get()
            if permit is not None and permit.policy is self and permit.capability == capability:
                try:
                    self._check(capability)
                except PermissionRejected as error:
                    return error.code
                return None
            if self._expired():
                return 'PERMISSION_EXPIRED'
            if self.profile == 'read-only':
                return 'READ_ONLY'
            if self.profile == 'interactive':
                local = self.local_approval is not None and self.local_approval()
                return 'APPROVAL_REQUIRED' if self.form or local else 'APPROVAL_UNAVAILABLE'
            return None if capability in self.capabilities else 'PERMISSION_SCOPE'

    def request_scope(self, capabilities):
        with self.lock:
            if self.startup_profile == 'read-only' or not set(capabilities) <= self.ceiling:
                raise PermissionRejected('PERMISSION_SCOPE', 'The startup configuration blocks this permission scope.')
            return self.generation

    def grant(self, generation, capabilities, minutes):
        with self.lock:
            self._current(generation)
            self.profile = 'trusted-session'
            self.capabilities = frozenset(capabilities)
            self.expires = self.clock() + minutes * 60 if minutes is not None else None
            self.generation += 1

    def _current(self, generation):
        if generation != self.generation:
            raise PermissionRejected('PERMISSION_REVOKED', 'Permissions changed before native dispatch. Make a new request.')

    def plan(self, capability, count, *, force_form=False):
        with self.lock:
            if self._expired():
                raise PermissionRejected('PERMISSION_EXPIRED', 'The grant expired. Request a new scope or return to interactive mode.')
            if self.profile == 'read-only':
                raise PermissionRejected('READ_ONLY', 'Native writes are disabled by the current permission profile.')
            if self.profile == 'trusted-session' and capability not in self.capabilities:
                raise PermissionRejected('PERMISSION_SCOPE', 'The requested operation is outside the approved scope.')
            opted_in = self.profile == 'trusted-session' and not force_form
            return Permit(self, self.generation, capability, self.expires, count), not opted_in

    @contextmanager
    def use(self, permit):
        token = _active.set(permit)
        try:
            yield
        finally:
            _active.reset(token)
            with self.lock:
                permit.canceled = True

    def _check(self, capability=None, *, consume=False):
        with self.lock:
            permit = _active.get()
            if permit is None or permit.policy is not self:
                raise PermissionRejected('READ_ONLY', 'Native writes require authorization on this MCP connection.')
            self._current(permit.generation)
            if permit.canceled:
                raise PermissionRejected('APPROVAL_INTERRUPTED', 'The request ended before native dispatch.')
            if permit.expires is not None and self.clock() >= permit.expires:
                raise PermissionRejected('PERMISSION_EXPIRED', 'The permission expired before native dispatch.')
            if capability is not None and capability != permit.capability:
                raise PermissionRejected('PERMISSION_SCOPE', 'The native operation differs from the approved scope.')
            if permit.remaining < 1:
                raise PermissionRejected('APPROVAL_CONSUMED', 'The approved native dispatch was already consumed.')
            if consume:
                permit.remaining -= 1

    def require(self, execution, *, creation=None):
        v.execution(execution)
        if execution != 'execute':
            raise BridgeError('EXECUTION_REQUIRED', 'A mutation requires explicit execution.')
        self._check()

    def dispatch(self, capability):
        self._check(capability, consume=True)
        return True

    def creation_dispatch(self, fields, destination):
        return self.dispatch('create_tasks')
