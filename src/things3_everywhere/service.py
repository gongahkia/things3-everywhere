"""Reusable task operations for MCP, CLI and future interfaces."""

from threading import Lock, RLock

from .errors import BridgeError
from .handoff import Handoffs, VALUE_OMITTED
from .workspace import WorkspaceReads
from .diagnostics import RuntimeInfo
from .model import Adapter, Task
from .safety import WritePolicy, require_nonrepeating
from . import validation as v


VERIFICATION_CODES = frozenset({
    "INVALID_INPUT", "INVALID_RESPONSE", "NOT_FOUND", "ITEM_KIND_UNSUPPORTED",
    "TASK_LOOKUP_AMBIGUOUS", "PLACEMENT_UNVERIFIED", "PERMISSION_DENIED", "TIMEOUT",
    "SCRIPT_FAILED", "SCOPE_UNAVAILABLE", "APP_UNAVAILABLE", "APP_NOT_FOUND",
    "DICTIONARY_UNAVAILABLE", "UNSUPPORTED_INTERFACE", "SCRIPT_UNAVAILABLE",
})


def _expected_task_creation_properties(fields):
    return {'notes': '', 'tags': [], 'deadline': None, 'status': 'open', **fields}


class ThingsService:
    def __init__(self, adapter: Adapter, policy: WritePolicy = WritePolicy(), *, approved_creation=False):
        self.adapter = adapter
        self.policy = policy
        self._writes = RLock()
        self._approval_gate = Lock()
        self.approved_creation = approved_creation
        self.workspace = WorkspaceReads(adapter)
        self.handoffs = Handoffs(adapter)
        self.runtime_info = RuntimeInfo(self.handoffs, self.policy)

    def server_info(self):
        result = self.runtime_info.read()
        result['approved_creation'] = {'enabled': self.approved_creation}
        return result

    def list_collections(self, kind, page_size=25, cursor=None, include_open_counts=False):
        return self.workspace.collections(kind, page_size, cursor, include_open_counts)

    def query_tasks(self, scope, filters=None, page_size=25, include_notes=False, cursor=None, include_lifecycle_dates=False,
                    sort='stable_id_asc', include_activation_date=False):
        return self.workspace.tasks(scope, filters, page_size, include_notes, cursor, include_lifecycle_dates, sort, include_activation_date)

    def tag_usage(self, tag_id, scope, include_items=False, filters=None, page_size=25, cursor=None, expected_tag_name=None):
        return self.workspace.tag_usage(tag_id, scope, include_items, filters, page_size, cursor, expected_tag_name)

    def prepare_manual_change(self, id, operation, value=VALUE_OMITTED, destination=VALUE_OMITTED):
        return self.handoffs.prepare(id, operation, value, destination)

    def reveal_manual_change(self, session_id):
        return self.handoffs.reveal(session_id)

    def verify_manual_change(self, session_id):
        return self.handoffs.verify(session_id)

    def _page(self, page, limit: int, include_notes: bool) -> dict:
        return {"tasks": [t.public(include_notes=include_notes) for t in page.tasks[:limit]],
                "count": min(len(page.tasks), limit), "limit": limit,
                "has_more": page.has_more or len(page.tasks) > limit}

    def today(self, limit=50, include_notes=False):
        limit = v.limit(limit)
        v.boolean(include_notes, "include_notes")
        return self._page(self.adapter.list_tasks("Today", limit, include_notes=include_notes), limit, include_notes)

    def inbox(self, limit=50, include_notes=False):
        limit = v.limit(limit)
        v.boolean(include_notes, "include_notes")
        return self._page(self.adapter.list_tasks("Inbox", limit, include_notes=include_notes), limit, include_notes)

    def search(self, query, limit=50, include_notes=False):
        query = v.text(query, "query", 500, nonempty=True)
        limit = v.limit(limit)
        v.boolean(include_notes, "include_notes")
        return self._page(self.adapter.search(query, limit, include_notes=include_notes), limit, include_notes)

    def get_collection(self, kind, id, include_notes=False):
        return {"collection": self.adapter.get_collection(kind, id, include_notes)}

    def show_item(self, kind, id, execution='preview'):
        from .ui import show_request
        # caller must obtain explicit user intent; write opt-in is unrelated.
        return self.adapter.show_item(**show_request(kind, id, execution))

    def get_selected_tasks(self, include_notes=False):
        v.boolean(include_notes, 'include_notes')
        return self.adapter.get_selected_tasks(include_notes=include_notes)

    def get_tasks(self, ids, include_notes=False, include_parent=False, include_activation_date=False, include_membership=False):
        from .batch import request_value
        return self.adapter.get_tasks(**request_value(ids, include_notes, include_parent, include_activation_date, include_membership))

    def get_task(self, id, include_parent=False, include_notes=True, include_activation_date=False):
        v.boolean(include_parent, "include_parent")
        v.boolean(include_notes, "include_notes")
        id = v.task_id(id)
        v.boolean(include_activation_date, 'include_activation_date')
        projection = {'include_activation_date': True} if include_activation_date else {}
        if include_parent:
            task, parent = self.adapter.get_task_with_parent(id, include_notes=include_notes, **projection)
            return {"task": task.public(include_notes=include_notes, **projection), "parent_context": parent}
        return {"task": self._get(id, include_notes=include_notes, **projection).public(include_notes=include_notes, **projection)}

    def _get(self, id, *, include_notes=True, include_activation_date=False) -> Task:
        projection = {'include_activation_date': True} if include_activation_date else {}
        task = self.adapter.get_task(id, **projection) if include_notes else self.adapter.get_task(id, include_notes=False, **projection)
        if task is None:
            raise BridgeError("NOT_FOUND", "No task exists with that stable ID.")
        if task.id != id:
            raise BridgeError("INVALID_RESPONSE", "Things returned a different task ID.")
        return task

    def _preview(self, operation, fields, task=None):
        blockers = []
        if not self.policy.enabled:
            blockers.append("READ_ONLY")
        if task is not None and task.recurrence != "none":
            blockers.append("RECURRENCE_UNSAFE")
        return {"outcome": "preview", "operation": operation,
                "id": task.id if task else None, "fields": fields,
                "semantics": "Supplied fields replace values; omitted fields remain unchanged.",
                "execution_blockers": blockers, "mutated": False}

    def create_task(self, fields, execution="preview", destination=None):
        destination_supplied = destination is not None
        destination = v.destination(destination)
        fields = v.creation_fields(fields, destination)
        v.execution(execution)
        backend, support_blockers = v.creation_support(fields, destination)
        if execution == "execute":
            self.policy.require(execution)
            v.require_creation_support(fields, destination)
        with self._writes:
            content_fields = {k: val for k, val in fields.items() if k != 'when'}
            resolved = self.adapter.prepare_creation(destination, content_fields)
            if 'when' in fields:
                from .scheduled_creation import scheduling_preview
                return scheduling_preview(fields, destination if destination_supplied else None,
                                          resolved, self._preview('create', fields), support_blockers)
            if execution == "preview":
                expected = _expected_task_creation_properties(fields)
                result = self._preview("create", fields)
                result["execution_blockers"].extend(support_blockers)
                result.update(destination=resolved, creation_backend=backend,
                              backend_limits={"notes_characters": v.creation_notes_limit(destination)},
                              normalized_request={"fields": fields, "destination": destination},
                              default_properties={k: value for k, value in expected.items() if k not in fields},
                              semantics="One direct creation; supplied properties and listed defaults are verified. Recurrence is unknown. Preview is not a lock or human authorization.")
                return result
            return self._create_and_verify(fields, destination, backend)

    def _create_and_verify(self, fields, destination, backend):
        expected = _expected_task_creation_properties(fields)
        result = self._write_and_verify(
            lambda: self.adapter.create_task(fields, execution='execute', destination=destination),
            expected, destination=destination)
        result.update(destination=destination, creation_backend=backend,
                      verified_properties=list(expected) + ['id', 'kind', 'destination'])
        return result

    def create_task_approved(self, fields, destination=None):
        raise BridgeError('APPROVAL_UNAVAILABLE', 'Approved creation requires a supported interactive MCP session; no write was attempted.')

    def create_project(self, fields, execution="preview", area_id=None):
        from .project_creation import run
        return run(self, fields, execution, area_id)

    def create_tag(self, fields, execution="preview"):
        from .tag_creation import run
        return run(self, fields, execution)

    def create_area(self, fields, execution="preview"):
        from .area_creation import run
        return run(self, fields, execution)

    def create_tasks(self, tasks, execution="preview"):
        from .batch_creation import run
        return run(self, tasks, execution)

    def update_task(self, id, fields, execution="preview"):
        id, fields = v.task_id(id), v.fields(fields)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        with self._writes:
            task = self._get(id, include_notes=execution != "preview")
            if execution == "preview":
                return self._preview("update", fields, task)
            require_nonrepeating(task)
            expected = {**task.public(), **fields}
            return self._write_and_verify(
                lambda: self.adapter.update_task(id, fields, execution=execution), expected, id)

    def complete_task(self, id, execution="preview"):
        id = v.task_id(id)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        with self._writes:
            task = self._get(id, include_notes=execution != "preview")
            if execution == "preview":
                return self._preview("complete", {"status": "completed"}, task)
            require_nonrepeating(task)
            expected = {**task.public(), "status": "completed"}
            return self._write_and_verify(
                lambda: self.adapter.complete_task(id, execution=execution), expected, id)

    def _write_and_verify(self, write, expected, target_id=None, destination=None):
        # Exactly one dispatch. A timeout or malformed receipt must never cause retry.
        try:
            affected_id = write()
        except BridgeError:
            raise
        except Exception:
            raise BridgeError("WRITE_UNCERTAIN", "The write outcome is unknown. Inspect Things "
                              "before any manual retry.", outcome="unknown") from None
        return self._verify_written_task(affected_id, expected, target_id, destination)

    def _verify_written_task(self, affected_id, expected, target_id=None, destination=None):
        """Read-only verification of an acknowledged ID; never dispatch a mutation."""
        recovery_id = None
        stage = "receipt_validation"
        content_verified = None
        destination_verified = None
        try:
            v.task_id(affected_id)
            recovery_id = affected_id
            if target_id is not None and affected_id != target_id:
                stage = "identity_comparison"
                raise ValueError()
            stage = "task_readback"
            if destination is not None:
                actual, placement = self.adapter.inspect_created_task(affected_id, destination)
            else:
                actual = self._get(affected_id)
            if actual.id != affected_id:
                stage = "identity_comparison"
                raise ValueError()
            stage = "content_comparison"
            content_verified = False
            for key, value in expected.items():
                observed = getattr(actual, key)
                if key == "tags":
                    if set(observed) != set(value):
                        raise ValueError()
                elif observed != value:
                    raise ValueError()
            content_verified = True
            if destination is not None:
                stage = "destination_comparison"
                destination_verified = False
                self.adapter.verify_creation_placement(destination, placement)
                destination_verified = True
        except (Exception, KeyboardInterrupt) as error:
            code = "UNCLASSIFIED"
            if isinstance(error, BridgeError) and isinstance(error.code, str) and error.code in VERIFICATION_CODES:
                code = error.code
                if code == "PLACEMENT_UNVERIFIED":
                    stage = "destination_comparison"
            elif isinstance(error, KeyboardInterrupt):
                code = "VERIFICATION_INTERRUPTED"
            elif isinstance(error, ValueError) and stage in ("identity_comparison", "content_comparison"):
                code = "POSTCONDITION_MISMATCH"
            raise BridgeError("WRITE_UNVERIFIED", "Things accepted the request, but the resulting "
                              "state could not be verified. Inspect Things before any manual retry.",
                              outcome="accepted_unverified", affected_id=recovery_id,
                              verification_stage=stage, verification_code=code,
                              creation_acknowledged=True if destination is not None else None,
                              content_verified=content_verified,
                              destination_verified=destination_verified) from None
        result = {"outcome": "verified", "id": affected_id, "task": actual.public(), "retry_safe": False}
        if destination is not None:
            result.update(creation_acknowledged=True, content_verified=True, destination_verified=True)
        return result
