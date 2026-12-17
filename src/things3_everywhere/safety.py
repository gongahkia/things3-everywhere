from dataclasses import dataclass
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
import json
from threading import get_ident

from .errors import BridgeError
from .model import Task
from . import validation as v


_creation_permit = ContextVar('things_creation_permit', default=None)


def creation_identity(fields, destination):
    return json.dumps({'operation': 'create_task', 'fields': fields, 'destination': destination},
                      sort_keys=True, ensure_ascii=True, separators=(',', ':'))


class _CreationPermit:
    def __init__(self, policy, fields, destination, expires, clock, cancellation=None):
        self.policy, self.owner = policy, get_ident()
        self.identity = creation_identity(fields, destination)
        self.expires, self.clock, self.consumed = expires, clock, False
        self.cancellation = cancellation

    def check(self, policy, creation):
        if policy is not self.policy or get_ident() != self.owner or creation is None:
            raise BridgeError('READ_ONLY', 'This operation is outside the exact approved creation.')
        if self.consumed:
            raise BridgeError('APPROVAL_CONSUMED', 'This creation authorization has already been consumed.')
        if self.cancellation is not None and self.cancellation[0].is_set():
            raise BridgeError('APPROVAL_INTERRUPTED', 'Creation was interrupted before dispatch.')
        if self.clock() >= self.expires:
            raise BridgeError('APPROVAL_EXPIRED', 'Creation approval expired before dispatch.')
        if creation_identity(*creation) != self.identity:
            raise BridgeError('APPROVAL_INVALIDATED', 'Creation differs from the approved request.')


@contextmanager
def _authorize_creation(policy, fields, destination, expires, clock, *, cancellation=None):
    # only the server-held approval coordinator enters this scope; no public token.
    if _creation_permit.get() is not None:
        raise BridgeError('READ_ONLY', 'Nested creation authorization is unavailable.')
    permit = _CreationPermit(policy, fields, destination, expires, clock, cancellation)
    token = _creation_permit.set(permit)
    try:
        yield permit
    finally:
        _creation_permit.reset(token)


@dataclass(frozen=True)
class WritePolicy:
    enabled: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str]):
        # Fail closed: TRUE, yes, 1 and whitespace are not opt-ins.
        return cls(enabled=env.get("THINGS_ALLOW_WRITES") == "true")

    def require(self, execution: str, *, creation=None):
        v.execution(execution)
        if execution != "execute":
            raise BridgeError("EXECUTION_REQUIRED", "A mutation requires execution='execute'.")
        permit = _creation_permit.get()
        if permit is not None:
            permit.check(self, creation)
            return
        if self.enabled is not True:
            raise BridgeError("READ_ONLY", "Live writes are disabled. Set THINGS_ALLOW_WRITES=true "
                              "only for an explicitly authorized write session.")

    def creation_dispatch(self, fields, destination):
        permit = _creation_permit.get()
        if permit is not None and permit.cancellation is not None:
            with permit.cancellation[1]:
                self.require('execute', creation=(fields, destination))
                permit.consumed = True
        else:
            self.require('execute', creation=(fields, destination))
            if permit is not None:
                permit.consumed = True
        return True

    def dispatch(self, capability):
        self.require('execute')
        return True

    def preview_blocker(self, capability):
        return None if self.enabled else 'READ_ONLY'


def require_nonrepeating(task: Task):
    if task.recurrence != "none":
        raise BridgeError("RECURRENCE_UNSAFE", "The supported interface cannot establish a safe "
                          "nonrepeating target. Existing-task execution is blocked.")

