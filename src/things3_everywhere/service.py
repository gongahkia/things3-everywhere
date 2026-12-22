"""Reusable task operations for MCP, CLI and future interfaces."""

from threading import Lock, RLock

from .errors import BridgeError
from .handoff import Handoffs, VALUE_OMITTED
from .workspace import WorkspaceReads
from .diagnostics import RuntimeInfo
from .callback_config import CallbackConfig
from .permissions import SessionPolicy, existing_capability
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


def restored_place(row, destination):
    """Where a trashed item goes back to, in words: its container, then its start when that says more."""
    place = ("its heading" if row["heading"] is not None else "its project" if row["project"] is not None
             else "its area" if row["area"] is not None else None)
    start = destination if destination in ("Inbox", "Anytime", "Someday", "Today") else "Upcoming, starting " + destination
    return start if place is None else place if destination == "Anytime" else f"{place}, in {start}"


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

    def server_info(self, compact=False):
        managed = isinstance(self.policy, SessionPolicy)
        approved = self.approved_creation or (
            managed and self.policy.form is True and self.policy.startup_profile != 'read-only')
        result = self.runtime_info.read(approved_creation=approved, compact=compact)
        if managed:
            result['permissions'] = self.policy.status()
        callback_config = getattr(self.adapter, 'callback_config', None)
        if isinstance(callback_config, CallbackConfig):
            result['callback'] = callback_config.status()
        from .transport import AppleScriptTransport
        transport = getattr(self.adapter, 'transport', None)
        if isinstance(transport, AppleScriptTransport):
            result['things']['automation'] = transport.automation
        return result

    def permissions(self, **request):
        raise BridgeError('APPROVAL_UNAVAILABLE', 'Permission changes require a running local MCP connection.')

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
        blocker = self.policy.preview_blocker('create_tasks' if operation == 'create' else existing_capability(fields))
        blockers = [blocker] if blocker else []
        if task is not None and task.recurrence != "none":
            blockers.append("RECURRENCE_UNSAFE")
        return {"outcome": "preview", "operation": operation,
                "id": task.id if task else None, "fields": fields,
                "semantics": "Supplied fields replace values; omitted fields remain unchanged.",
                "execution_blockers": blockers, "mutated": False}

    def create_task(self, fields, execution="preview", destination=None, *, start_lists=True):
        destination_supplied = destination is not None
        destination = v.destination(destination)
        fields = v.creation_fields(fields, destination, allow_checklist=start_lists)
        v.execution(execution)
        if start_lists and ('when' in fields or 'checklist' in fields):
            return self._create_started_task(fields, destination, execution)
        backend, support_blockers = v.creation_support(fields, destination)
        if execution == "execute":
            self.policy.require(execution)
            v.require_creation_support(fields, destination)
        with self._writes:
            if execution == "execute" and backend == "things_url":
                # the URL transport checks the exact destination before and after reserving its receiver.
                return self._create_and_verify(fields, destination, backend)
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

    def _native(self):
        from .native_observer import NativeObserver
        return NativeObserver.local(getattr(getattr(self.adapter, "transport", None), "app_path", None))

    def _create_started_task(self, fields, destination, execution):
        """One task with a start (a date or list) or a checklist, through Things' json link."""
        from . import json_creation as jc
        if 'when' in fields:
            jc.future_start(fields['when'])
        content = {k: val for k, val in fields.items() if k not in ('when', 'checklist')}
        if execution == 'execute':
            self.policy.require(execution)
        available = getattr(self.adapter, 'create_json', None) is not None
        with self._writes:
            resolved = self.adapter.prepare_creation(destination, content)
            if 'when' in fields and destination['kind'] == 'builtin':
                resolved = {'kind': 'unfiled', 'id': None}  # a start moves the task out of the Inbox
            result = {'operation': 'create', 'fields': fields, 'destination': resolved,
                      'creation_backend': 'things_json', 'retry_safe': False}
            if execution == 'preview':
                blocker = self.policy.preview_blocker('create_tasks')
                blockers = ([blocker] if blocker else []) + ([] if available else ['UNSUPPORTED_CREATION_COMBINATION'])
                return {**result, 'id': None, 'outcome': 'preview', 'mutated': False, 'execution_blockers': blockers,
                        'normalized_request': {'fields': fields, 'destination': destination},
                        'semantics': 'One json-link creation; content, start, checklist and placement are verified afterwards.'}
            if not available:
                raise BridgeError('UNSUPPORTED_CREATION_COMBINATION', 'A start or checklist on creation needs the Things link creator.')
            observer = self._native()
            affected = self.adapter.create_json(jc.task_data(fields, destination), 'create_tasks',
                                                lambda: self.adapter.prepare_creation(destination, content))
            expected = _expected_task_creation_properties(content)
            try:
                task = self._get(affected)
                actual = task.public()
                if task.id != affected or any((set(actual[k]) != set(val)) if k == 'tags' else actual[k] != val
                                              for k, val in expected.items()):
                    raise ValueError()
                with observer.snapshot() as db:
                    if not jc.verify_started_task(db, affected, fields, destination):
                        raise ValueError()
            except (BridgeError, ValueError, KeyError):
                raise BridgeError('WRITE_UNVERIFIED', 'Things created a task, but its content, start, checklist or placement could not be '
                                  'confirmed. Inspect it before any retry.', outcome='accepted_unverified',
                                  affected_id=affected, creation_acknowledged=True) from None
            return {**result, 'id': affected, 'task': actual, 'outcome': 'verified', 'mutated': True}

    def create_project_with_headings(self, fields, items, area_id=None, execution='preview'):
        """One project with headings and tasks, in order, through Things' json link."""
        from . import json_creation as jc
        request = jc.outline_request(fields, items, area_id)
        v.execution(execution)
        if execution == 'execute':
            self.policy.require(execution)
        observer = self._native()

        def check():
            with observer.snapshot() as db:
                jc.check_outline_targets(db, request)
        headings = sum(item['type'] == 'heading' for item in request['items'])
        result = {'operation': 'create_project_with_headings', 'project': request['project'], 'area_id': request['area_id'],
                  'items': request['items'], 'headings': headings, 'tasks': len(request['items']) - headings,
                  'creation_backend': 'things_json', 'retry_safe': False}
        with self._writes:
            if execution == 'preview':
                blocker = self.policy.preview_blocker('create_projects')
                blockers = [blocker] if blocker else []
                try:
                    check()
                except BridgeError as error:
                    blockers.append(error.code)
                return {**result, 'outcome': 'preview', 'mutated': False, 'execution_blockers': blockers}
            affected = self.adapter.create_json(jc.outline_data(request), 'create_projects', check)
            try:
                with observer.snapshot() as db:
                    if not jc.verify_outline(db, affected, request):
                        raise ValueError()
            except (BridgeError, ValueError, KeyError):
                raise BridgeError('WRITE_UNVERIFIED', 'Things created a project, but its headings and tasks could not be confirmed. '
                                  'Inspect it before any retry.', outcome='accepted_unverified',
                                  affected_id=affected, creation_acknowledged=True) from None
            return {**result, 'id': affected, 'outcome': 'verified', 'mutated': True}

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
        id, fields = v.task_id(id), v.update_fields(fields)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        if getattr(self.adapter, "native_existing_writes", False) is True and (
            self.policy.enabled or execution == 'execute' or isinstance(self.policy, SessionPolicy)
        ):
            return self._native_existing_change("update", id, fields, execution)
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
        if getattr(self.adapter, "native_existing_writes", False) is True and (
            self.policy.enabled or execution == 'execute' or isinstance(self.policy, SessionPolicy)
        ):
            return self._native_existing_change("complete", id, {"status": "completed"}, execution)
        with self._writes:
            task = self._get(id, include_notes=execution != "preview")
            if execution == "preview":
                return self._preview("complete", {"status": "completed"}, task)
            require_nonrepeating(task)
            expected = {**task.public(), "status": "completed"}
            return self._write_and_verify(
                lambda: self.adapter.complete_task(id, execution=execution), expected, id)

    def update_project(self, id, fields, execution="preview"):
        """Change one field of one exact project: title, notes, tags, deadline, when or status."""
        from .permissions import project_capability
        id, fields = v.task_id(id), v.project_update_fields(fields)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        validate = getattr(getattr(self.adapter, "transport", None), "_validate_project_target", None)
        with self._writes:
            read = getattr(self.adapter, "get_project_any", None) or (
                lambda id, include_notes: self.adapter.get_collection("project", id, include_notes))
            project = read(id, include_notes=True)
            parent = {"area_id": project["area_id"]}
            payload = {"id": id, "fields": fields, "status": project["status"], "parent_context": parent}
            public = {key: project[key] for key in ("id", "name", "status", "area_id", "deadline", "tags", "notes")}
            result = {"operation": "update_project", "id": id, "project": public, "changes": fields, "retry_safe": False}
            if fields.get("status") in ("completed", "canceled"):
                result["semantics"] = ("Things also marks every open task in this project " + fields["status"] +
                                       ". Reopening the project later does not reopen those tasks.")
            elif fields.get("status") == "open":
                result["semantics"] = "Reopens the project only; its completed and canceled tasks stay as they are."
            if execution == "preview":
                blocker = self.policy.preview_blocker(project_capability(fields))
                blockers = [blocker] if blocker else []
                try:
                    v.require_native_update(fields)
                    v.require_project_transition(fields, project["status"])
                    if validate is None:
                        raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Project edits need the native Things store on a reviewed build.")
                    result["contents"] = validate(payload)[2]
                except BridgeError as error:
                    blockers.append(error.code)
                return {**result, "outcome": "preview", "execution_blockers": blockers, "mutated": False}
            v.require_native_update(fields)
            v.require_project_transition(fields, project["status"])
            if validate is None:
                raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Project edits need the native Things store on a reviewed build.")
            try:
                self.adapter.update_project(id, fields, project["status"], parent, execution)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The project change outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            expected = dict(public)
            for key, value in fields.items():
                if key != "when":
                    expected["name" if key == "title" else key] = value
            try:
                after = read(id, include_notes=True)
                actual = {key: after[key] for key in public}
                if any((set(actual[k]) != set(expected[k])) if k == "tags" else actual[k] != expected[k] for k in public):
                    raise ValueError()
            except (BridgeError, ValueError):
                raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the project change, but reading it back did not match. Inspect the project before retrying.",
                                  outcome="accepted_unverified", affected_id=id) from None
            return {**result, "project": actual, "outcome": "verified", "mutated": True}

    def update_area(self, id, fields, execution="preview"):
        """Rename one exact area or replace its tags."""
        id, fields = v.task_id(id), v.area_update_fields(fields)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        validate = getattr(getattr(self.adapter, "transport", None), "_validate_area_target", None)
        with self._writes:
            area = self.adapter.get_collection("area", id)
            public = {key: area[key] for key in ("id", "name", "tags")}
            result = {"operation": "update_area", "id": id, "area": public, "changes": fields, "retry_safe": False}
            if execution == "preview":
                blocker = self.policy.preview_blocker("edit_areas")
                blockers = [blocker] if blocker else []
                try:
                    v.require_native_update(fields)
                    if validate is None:
                        raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Area edits need the native Things store on a reviewed build.")
                    validate({"id": id, "fields": fields})
                except BridgeError as error:
                    blockers.append(error.code)
                return {**result, "outcome": "preview", "execution_blockers": blockers, "mutated": False}
            v.require_native_update(fields)
            if validate is None:
                raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Area edits need the native Things store on a reviewed build.")
            try:
                self.adapter.update_area(id, fields, execution)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The area change outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            expected = {**public, **({"name": fields["title"]} if "title" in fields else {}),
                        **({"tags": fields["tags"]} if "tags" in fields else {})}
            try:
                after = self.adapter.get_collection("area", id)
                actual = {key: after[key] for key in public}
                if actual["name"] != expected["name"] or set(actual["tags"]) != set(expected["tags"]):
                    raise ValueError()
            except (BridgeError, ValueError):
                raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the area change, but reading it back did not match. Inspect the area before retrying.",
                                  outcome="accepted_unverified", affected_id=id) from None
            return {**result, "area": actual, "outcome": "verified", "mutated": True}

    def update_tag(self, id, fields, execution="preview"):
        """Rename one exact tag or put it under another; its items keep it."""
        id, fields = v.task_id(id), v.tag_update_fields(fields)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
            v.require_native_update(fields)
        validate = getattr(getattr(self.adapter, "transport", None), "_validate_tag_target", None)
        if validate is None:
            raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Tag edits need the native Things store on a reviewed build.")
        with self._writes:
            _, tags, usage = validate({"id": id, "fields": fields})

            def named(tag_id):
                return None if tag_id is None else {"id": tag_id, "name": tags[tag_id][0]}
            result = {"operation": "update_tag", "id": id,
                      "tag": {"id": id, "name": tags[id][0], "parent": named(tags[id][1])}, "changes": fields,
                      "used_by": usage, "retry_safe": False}
            if "parent_id" in fields:
                result["new_parent"] = named(fields["parent_id"])
                result["semantics"] = "Things' scripting cannot take a tag out of its parent again; that has to be done in Things."
            else:
                result["semantics"] = "Every item with this tag keeps it, under the new name."
            if execution == "preview":
                blocker = self.policy.preview_blocker("edit_tags")
                blockers = [blocker] if blocker else []
                if len(fields) != 1:
                    blockers.append("SINGLE_FIELD_REQUIRED")
                return {**result, "outcome": "preview", "execution_blockers": blockers, "mutated": False}
            try:
                self.adapter.update_tag(id, fields, execution)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The tag change outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            after = {"id": id, "name": fields.get("title", tags[id][0]), "parent": named(fields.get("parent_id", tags[id][1]))}
            return {**result, "tag": after, "outcome": "verified", "mutated": True}

    def get_headings(self, id):
        """Read one project's headings from the native store (read-only)."""
        from .native_observer import NativeObserver, trash_error
        id = v.task_id(id)
        app_path = getattr(getattr(self.adapter, "transport", None), "app_path", None)
        with NativeObserver.local(app_path).snapshot() as db:
            row = db.task(id)
            if row is None:
                raise BridgeError("NOT_FOUND", "No project exists with that stable ID.")
            if row["type"] != 1:
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "Only projects have headings.")
            headings = db.headings(id) if row["trashed"] == 0 else None
        if headings is None:
            raise trash_error(id, app_path) or BridgeError("IN_TRASH", "This project is in Things' Trash.")
        status = {0: "open", 2: "canceled", 3: "completed"}
        return {"project_id": id, "count": len(headings),
                "headings": [{"id": h["uuid"], "title": h["title"], "status": status.get(h["status"], "unknown"),
                              "tasks": h["tasks"], "open_tasks": h["open_tasks"]} for h in headings],
                "source": "native_store_read_only",
                "note": "Create a task under a heading with things_create_task and destination kind heading."}

    def create_task_under_heading(self, fields, heading_id, execution="preview"):
        """Create one task under an exact heading of an open project (Things link with heading-id)."""
        from . import json_creation as jc
        heading_id = v.task_id(heading_id)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        validate = getattr(getattr(self.adapter, "transport", None), "_validate_heading_destination", None)
        if validate is None:
            raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Headings need the native Things store on a reviewed build.")
        with self._writes:
            observer, heading, project_id = validate(heading_id)
            destination = {"kind": "project", "id": project_id}
            fields = v.creation_fields(fields, destination, allow_checklist=True)
            content = {k: val for k, val in fields.items() if k not in ("when", "checklist")}
            linked = content != fields  # a start or checklist needs Things' json link
            if "when" in fields:
                jc.future_start(fields["when"])
            _, support_blockers = v.creation_support(content, destination)
            if linked and getattr(self.adapter, "create_json", None) is None:
                support_blockers = support_blockers + ["UNSUPPORTED_CREATION_COMBINATION"]
            result = {"operation": "create_task_under_heading", "fields": fields,
                      "destination": {"kind": "heading", "id": heading_id, "title": heading["title"], "project_id": project_id},
                      "creation_backend": "things_json" if linked else "things_url_heading_id", "retry_safe": False}
            if execution == "preview":
                blocker = self.policy.preview_blocker("create_tasks")
                return {**result, "outcome": "preview", "mutated": False,
                        "execution_blockers": ([blocker] if blocker else []) + support_blockers}
            if support_blockers:
                raise BridgeError("UNSUPPORTED_CREATION_COMBINATION", "A start or checklist on creation needs the Things link creator.")

            def check():
                if validate(heading_id)[2] != project_id:
                    raise BridgeError("DESTINATION_INELIGIBLE", "The heading moved to another project. Preview again.")
                self.adapter.prepare_creation(destination, content)
            try:
                if linked:
                    affected = self.adapter.create_json(jc.task_data(fields, destination, heading_id), "create_tasks", check)
                else:
                    affected = self.adapter.create_task_under_heading(fields, project_id, heading_id)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The creation outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            expected = _expected_task_creation_properties(content)
            try:
                task = self._get(affected)
                actual = task.public()
                if task.id != affected or any(
                        (set(actual[key]) != set(value)) if key == "tags" else actual[key] != value
                        for key, value in expected.items()):
                    raise ValueError()
                with observer.snapshot() as db:
                    row = db.task(affected)
                    started = not linked or jc.verify_started_task(db, affected, fields, destination, heading_id)
                if not started or row is None or row["type"] != 0 or row["heading"] != heading_id or row["trashed"] != 0:
                    raise ValueError()
            except (BridgeError, ValueError, KeyError):
                raise BridgeError("WRITE_UNVERIFIED", "Things created a task, but its content, start, checklist or place under the heading could not be confirmed. "
                                  "Inspect it before any retry.", outcome="accepted_unverified", affected_id=affected,
                                  creation_acknowledged=True) from None
            return {**result, "id": affected, "task": actual, "outcome": "verified", "mutated": True}

    def get_checklist(self, id):
        """Read one task's checklist from the native store (read-only)."""
        from .native_observer import CHECKLIST_STATUS, NativeObserver, trash_error
        id = v.task_id(id)
        app_path = getattr(getattr(self.adapter, "transport", None), "app_path", None)
        observer = NativeObserver.local(app_path)
        with observer.snapshot() as db:
            row = db.task(id)
            if row is None:
                raise BridgeError("NOT_FOUND", "No task exists with that stable ID.")
            if row["type"] != 0:
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "Only tasks have checklists.")
            state, _ = db.trash_state(id)
            items = db.checklist(id)
        if state != "not_trashed":
            raise trash_error(id, app_path) or BridgeError("IN_TRASH", "This task is in Things' Trash.")
        return {"id": id, "count": len(items),
                "items": [{"id": item["uuid"], "title": item["title"],
                           "status": CHECKLIST_STATUS.get(item["status"], "unknown")} for item in items],
                "source": "native_store_read_only", "writable": False}

    def delete_task(self, id, execution="preview"):
        return self._delete("task", id, execution)

    def delete_project(self, id, execution="preview"):
        return self._delete("project", id, execution)

    def restore_task(self, id, execution="preview"):
        return self._restore("task", id, execution)

    def restore_project(self, id, execution="preview"):
        return self._restore("project", id, execution)

    def _restore(self, kind, id, execution):
        """Put one exact item back from Things' Trash to its original place (Things' Put Back)."""
        id = v.task_id(id)
        v.execution(execution)
        if execution == "execute":
            self.policy.require(execution)
        validate = getattr(getattr(self.adapter, "transport", None), "_validate_restore_target", None)
        if validate is None:
            raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Restoring needs the native Things store on a reviewed build.")
        with self._writes:
            _, row, contents, destination = validate(id, kind)
            name = self.adapter.inspect_trash(id, kind)
            place = restored_place(row, destination)
            result = {"operation": "restore_" + kind, "id": id,
                      kind: {"id": id, "title" if kind == "task" else "name": name},
                      "restored_to": place, "parent_context": {"project_id": row["parent_project"], "area_id": row["area"]}
                      if kind == "task" else {"area_id": row["area"]},
                      "semantics": "Puts this exact " + kind + " back where it was, like Put Back in Things.",
                      "retry_safe": False}
            if row["was_evening"]:
                result["not_restored"] = "This Evening: Things' scripting can only put it in Today."
            if contents is not None:
                result["contents"] = contents
            if execution == "preview":
                blocker = self.policy.preview_blocker("restore_tasks" if kind == "task" else "restore_projects")
                return {**result, "outcome": "preview", "execution_blockers": [blocker] if blocker else [], "mutated": False}
            try:
                self.adapter.restore_item(id, kind, destination, execution)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The restore outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            return {**result, "outcome": "verified", "mutated": True}

    def _delete(self, kind, id, execution):
        """Move one exact task or project to Things' Trash; never empties the Trash."""
        id = v.task_id(id)
        v.execution(execution)
        capability = "delete_tasks" if kind == "task" else "delete_projects"
        if execution == "execute":
            self.policy.require(execution)
        with self._writes:
            if kind == "task":
                task, parent = self.adapter.get_task_with_parent(id, include_notes=False)
                target = task.public(include_notes=False)
                status = task.status
            else:
                read = getattr(self.adapter, "get_project_any", None)
                target = read(id) if read is not None else self.adapter.get_collection("project", id)
                parent = {"area_id": target["area_id"]}
                status = target["status"]
            payload = {"id": id, "kind": kind, "status": status, "parent_context": parent}
            result = {"operation": "delete_" + kind, "id": id, kind: target,
                      "semantics": "Moves this exact " + kind + " to Things' Trash. Restore it in Things with "
                                   "Put Back until the Trash is emptied. The bridge never empties the Trash.",
                      "retry_safe": False}
            transport = getattr(self.adapter, "transport", None)
            validate = getattr(transport, "_validate_delete_target", None)
            if execution == "preview":
                blocker = self.policy.preview_blocker(capability)
                blockers = [blocker] if blocker else []
                try:
                    if validate is None:
                        raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Deletion needs the native Things store on a reviewed build.")
                    _, _, contents = validate(payload)
                    if contents is not None:
                        result["contents"] = contents
                except BridgeError as error:
                    blockers.append(error.code)
                return {**result, "outcome": "preview", "execution_blockers": blockers, "mutated": False}
            try:
                self.adapter.delete_item(id, kind, status, parent, execution)
            except BridgeError:
                raise
            except Exception:
                raise BridgeError("WRITE_UNCERTAIN", "The deletion outcome is unknown. Inspect Things before any manual retry.",
                                  outcome="unknown") from None
            return {**result, "outcome": "verified", "location": "trash", "mutated": True}

    def _native_existing_change(self, operation, id, fields, execution):
        with self._writes:
            if execution == "execute":
                v.require_native_update(fields)
            task, parent = self.adapter.get_task_with_parent(
                id, include_notes=execution == "execute", include_activation_date=execution == "execute",
            )
            payload = {"id": id, "fields": fields, "status": task.status, "parent_context": parent}
            if execution == "preview":
                result = self._preview(operation, fields, task)
                blocker = self.policy.preview_blocker(existing_capability(fields))
                result["execution_blockers"] = [blocker] if blocker else []
                try:
                    v.require_native_update(fields)
                    v.require_task_transition(fields, task.status)
                    self.adapter.transport._validate_existing_target(payload)
                except BridgeError as error:
                    result["execution_blockers"].append(error.code)
                return result
            expected = task.public(include_activation_date=True)
            when = fields.get("when")
            project_id = fields.get("project_id")
            moving = project_id is not None or "destination" in fields
            area_move = "area_id" in fields
            expected_parent = ({"project_id": project_id, "area_id": None} if moving else
                               {"project_id": None, "area_id": fields["area_id"]} if area_move else parent)
            # Today, Anytime and Someday are checked against the native store, not the activation date.
            date_when = when if when not in v.START_LISTS else None
            if when is not None:
                del expected["activation_date"]
                del expected["activation_date_state"]
            elif project_id is not None and parent == expected_parent:
                v.require_task_transition(fields, task.status)
                self.adapter.transport._validate_existing_target(payload)
                return {"outcome": "verified", "id": id, "task": task.public(), "retry_safe": False}
            elif not moving and not area_move and all(set(expected[key]) == set(value) if key == "tags" else expected[key] == value
                                    for key, value in fields.items()):
                return {"outcome": "verified", "id": id, "task": task.public(), "retry_safe": False}
            expected.update({key: value for key, value in fields.items() if key not in {"when", "project_id", "destination", "area_id"}})
            return self._write_and_verify(
                lambda: self.adapter.dispatch_existing_task(id, fields, task.status, parent, execution),
                expected, id, existing_projection=(expected_parent, date_when),
            )

    def _write_and_verify(self, write, expected, target_id=None, destination=None, *, existing_projection=None):
        # Exactly one dispatch. A timeout or malformed receipt must never cause retry.
        try:
            affected_id = write()
        except BridgeError:
            raise
        except Exception:
            raise BridgeError("WRITE_UNCERTAIN", "The write outcome is unknown. Inspect Things "
                              "before any manual retry.", outcome="unknown") from None
        return self._verify_written_task(affected_id, expected, target_id, destination,
                                         existing_projection=existing_projection)

    def _verify_written_task(self, affected_id, expected, target_id=None, destination=None, *, existing_projection=None):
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
            elif existing_projection is not None:
                actual, actual_parent = self.adapter.get_task_with_parent(affected_id, include_activation_date=True)
                expected_parent, when = existing_projection
            else:
                actual = self._get(affected_id)
            if actual.id != affected_id:
                stage = "identity_comparison"
                raise ValueError()
            stage = "content_comparison"
            content_verified = False
            if existing_projection is not None and (
                    actual_parent != expected_parent or
                    when is not None and (actual.activation_date_state != "available" or actual.activation_date[:10] != when)):
                raise ValueError()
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
