"""Things adapter: supported AppleScript reads/Inbox creation and URL project/direct-area creation."""

from .errors import BridgeError
from .model import Page, Task
from .safety import WritePolicy
from .transport import AppleScriptTransport
from . import validation as v


def parse_task(row, *, include_notes=True, include_activation_date=False) -> Task:
    v.boolean(include_notes, "include_notes")
    v.boolean(include_activation_date, "include_activation_date")
    try:
        if type(row) is not list or len(row) != (6 if include_notes else 5) + int(include_activation_date):
            raise ValueError()
        observation = {}
        if include_activation_date:
            from .scheduling import activation_value
            observation = activation_value(row[-1])
            row = row[:-1]
        if include_notes:
            id, title, notes, status, tags, deadline = row
            if not isinstance(notes, str):
                raise ValueError()
        else:
            id, title, status, tags, deadline = row
            notes = None
        v.task_id(id)
        if not isinstance(title, str):
            raise ValueError()
        if status not in {"open", "completed", "canceled"}:
            raise ValueError()
        if type(tags) is not list or any(not isinstance(t, str) for t in tags):
            raise ValueError()
        if deadline is not None:
            v.iso_date(deadline)
        return Task(id, title, notes, tags, deadline, status, "unknown", **observation)
    except (ValueError, TypeError, BridgeError):
        raise BridgeError("INVALID_RESPONSE", "Things returned an incomplete or invalid task record.") from None


class ThingsAppleScriptAdapter:
    def __init__(self, policy=WritePolicy(), *, transport=None, app_path=None, url_transport=None,
                 project_transport=None, callback_config=None):
        self.policy = policy
        self.transport = transport or AppleScriptTransport(policy, app_path=app_path)
        self.native_existing_writes = isinstance(self.transport, AppleScriptTransport)
        self.url_transport = url_transport
        self.project_transport = project_transport
        self.callback_config = callback_config

    def _page(self, response, limit, include_notes):
        rows = response.get("rows")
        if type(rows) is not list or type(response.get("has_more")) is not bool or len(rows) > limit:
            raise BridgeError("INVALID_RESPONSE", "Things returned an invalid task list.")
        return Page([parse_task(row, include_notes=include_notes) for row in rows], response["has_more"])

    def list_tasks(self, scope, limit=50, *, include_notes=True):
        if scope not in {"Today", "Inbox"}:
            raise BridgeError("UNSUPPORTED_OPERATION", "Only Today and Inbox are exposed as lists.")
        limit = v.limit(limit)
        v.boolean(include_notes, "include_notes")
        return self._page(self.transport.call(scope.lower(), {"limit": limit, "include_notes": include_notes}), limit, include_notes)

    def search(self, query, limit=50, *, include_notes=True):
        query, limit = v.text(query, "query", 500, nonempty=True), v.limit(limit)
        v.boolean(include_notes, "include_notes")
        return self._page(self.transport.call("search", {"query": query, "limit": limit, "include_notes": include_notes}), limit, include_notes)

    def get_task(self, id, *, include_notes=True, include_activation_date=False):
        id = v.task_id(id)
        v.boolean(include_notes, "include_notes")
        payload = {"id": id} if include_notes else {"id": id, "include_notes": False}
        v.boolean(include_activation_date, 'include_activation_date')
        if include_activation_date:
            payload['include_activation_date'] = True
        result = parse_task(self.transport.call("get", payload).get("row"), include_notes=include_notes,
                            include_activation_date=include_activation_date)
        if result.id != id:
            raise BridgeError("INVALID_RESPONSE", "Things returned a different task ID.")
        return result

    def get_tasks(self, ids, *, include_notes=False, include_parent=False, include_activation_date=False, include_membership=False):
        from .batch import checked_response, request_value
        request = request_value(ids, include_notes, include_parent, include_activation_date, include_membership)
        return checked_response(self.transport.call('get_tasks', request), request)

    def show_item(self, kind, id, execution='preview'):
        from .ui import show_request
        request = show_request(kind, id, execution)
        response = self.transport.call('prepare_show' if execution == 'preview' else 'show_item', request)
        expected = {'ok': True, 'kind': kind, 'id': id, 'shown': execution == 'show'}
        if (type(response) is not dict or response != expected or response.get('ok') is not True
                or type(response.get('shown')) is not bool):
            raise BridgeError('INVALID_RESPONSE', 'Things returned an invalid navigation receipt. Do not retry automatically.',
                              outcome='unknown' if execution == 'show' else 'not_attempted')
        return {'outcome': 'preview' if execution == 'preview' else 'shown', 'target': {'kind': kind, 'id': id},
                'proposed_action': 'Reveal the exact item in Things; selection and foreground focus may change.',
                'execution_blockers': ['EXPLICIT_USER_INTENT_REQUIRED'] if execution == 'preview' else [],
                'mutated': False, 'ui_action_attempted': execution == 'show', 'retry_safe': False,
                'semantics': 'UI navigation only. Preview is not authorization or a lock. No task data modification.'}

    def get_selected_tasks(self, include_notes=False):
        from .ui import selected_response
        v.boolean(include_notes, 'include_notes')
        return selected_response(self.transport.call('selected_tasks', {'include_notes': include_notes}), include_notes)

    def get_collection(self, kind, id, include_notes=False):
        from .details import collection_request, collection_record
        payload = collection_request(kind, id, include_notes)
        return collection_record(self.transport.call("get_collection", payload), payload)

    def get_task_with_parent(self, id, *, include_notes=True, include_activation_date=False):
        from .details import parent_record
        id = v.task_id(id)
        v.boolean(include_notes, "include_notes")
        payload = {"id": id} if include_notes else {"id": id, "include_notes": False}
        v.boolean(include_activation_date, 'include_activation_date')
        if include_activation_date:
            payload['include_activation_date'] = True
        response = self.transport.call("get_task_parent", payload)
        task = parse_task(response.get("row"), include_notes=include_notes, include_activation_date=include_activation_date)
        if task.id != id:
            raise BridgeError("INVALID_RESPONSE", "Things returned a different task ID.")
        return task, parent_record(response.get("parent_context"))

    def get_handoff_task(self, id, *, allow_logbook=False):
        id = v.task_id(id)
        operation = "verify_task" if allow_logbook else "inspect_task"
        response = self.transport.call(operation, {"id": id})
        if response.get("kind") != "to do":
            raise BridgeError("ITEM_KIND_UNSUPPORTED", "Target is not a verified to-do item.")
        rows = response.get("rows") if allow_logbook else [response.get("row")]
        if type(rows) is not list or not 1 <= len(rows) <= 2:
            raise BridgeError("INVALID_RESPONSE", "Things returned invalid handoff records.")
        tasks = [parse_task(row) for row in rows]
        if any(task.id != id for task in tasks):
            raise BridgeError("INVALID_RESPONSE", "Things returned a different task ID.")
        first = tasks[0]
        for other in tasks[1:]:
            if (first.title != other.title or first.notes != other.notes or first.status != other.status
                    or first.deadline != other.deadline or set(first.tags) != set(other.tags)):
                raise BridgeError("TASK_LOOKUP_AMBIGUOUS", "The stable ID has conflicting to-do records.")
        return first

    def get_movement_snapshot(self, id, destination):
        from .details import collection_record, movement_destination, parent_record
        id = v.task_id(id)
        destination = movement_destination(destination)
        request = {'id': id, 'destination': destination}

        def observe():
            response = self.transport.call('inspect_move', request)
            if (set(response) != {'ok', 'kind', 'row', 'parent_context', 'collection', 'destination_matches'}
                    or response['kind'] != 'to do'):
                raise BridgeError('INVALID_RESPONSE', 'Invalid movement observation.')
            task = parse_task(response['row'])
            if task.id != id:
                raise BridgeError('INVALID_RESPONSE', 'Things returned a different task ID.')
            parent = parent_record(response['parent_context'])
            project = collection_record(response, {**destination, 'include_notes': False})
            matches = response['destination_matches']
            if type(matches) is not int or matches != int(parent['project_id'] == destination['id']):
                raise BridgeError('IDENTITY_CONFLICT', 'Project membership conflicts with direct parent context.')
            return {'fields': {key: getattr(task, key) for key in ('title', 'notes', 'tags', 'deadline', 'status')},
                    'parent': parent, 'destination': project}

        # two bounded observations are revalidation, not a retry or an atomic snapshot.
        first, second = observe(), observe()
        for snapshot in (first, second):
            snapshot['fields']['tags'] = sorted(set(snapshot['fields']['tags']))
            snapshot['destination']['tags'] = sorted(set(snapshot['destination']['tags']))
        if first != second:
            raise BridgeError('MOVEMENT_READ_CONFLICT', 'Movement observations changed during revalidation.')
        if second['destination']['status'] != 'open':
            raise BridgeError('DESTINATION_INELIGIBLE', 'Manual movement requires an open project.')
        return second

    def reveal_task(self, id):
        id = v.task_id(id)
        response = self.transport.call("show_task", {"id": id})
        if response.get("kind") != "to do" or response.get("id") != id:
            raise BridgeError("INVALID_RESPONSE", "Things returned an invalid reveal receipt.")
        return id

    def workspace_scan(self, request):
        from .workspace import checked_rows
        if request['operation'] == 'collections':
            kind = request['kind']
            payload = {'kind': kind}
            if request.get('include_open_counts'):
                payload['include_open_counts'] = True
            response = self.transport.call('workspace_collections', payload)
            if request.get('include_open_counts'):
                from .project_summary import checked_summary
                return checked_summary(response)
        else:
            kind = 'task'
            payload = {'scope': request['scope']}
            project_id = request.get('filters', {}).get('project_id')
            if project_id is not None:
                payload['logbook_project_id'] = project_id
            if 'history' in request:
                payload['history'] = request['history']
            if request.get('include_activation_date'):
                payload['include_activation_date'] = True
            response = self.transport.call('workspace_tasks', payload)
        rows = checked_rows(response, kind, request.get('history', {}).get('fields', ()),
                            include_activation_date=request.get('include_activation_date', False))
        if request['operation'] == 'tasks' and 'logbook_project_id' in payload:
            if any(row['project_id'] != payload['logbook_project_id'] for row in rows):
                raise BridgeError('IDENTITY_CONFLICT', 'Logbook task parent conflicts with the requested exact project.')
        if request['operation'] == 'tasks' and request['scope']['kind'] in ('area', 'project'):
            scope = request['scope']
            for row in rows:
                if ((scope['kind'] == 'project' and row['project_id'] != scope['id'])
                        or (scope['kind'] == 'area' and (row['area_id'] != scope['id'] or row['project_id'] is not None))):
                    raise BridgeError('IDENTITY_CONFLICT', 'Task parent conflicts with the selected container.')
        return rows

    def workspace_notes(self, scope, ids, *, byte_limit=None):
        payload = {'scope': scope, 'ids': ids}
        if byte_limit is not None:
            payload['byte_limit'] = byte_limit
        response = self.transport.call('workspace_notes', payload)
        try:
            rows = response['rows']
            if type(rows) is not list or len(rows) > len(ids):
                raise ValueError()
            result = {}
            for row in rows:
                if type(row) is not list or len(row) != 2 or row[0] not in ids or row[0] in result:
                    raise ValueError()
                result[row[0]] = v.text(row[1], 'notes', 20000)
        except (KeyError, TypeError, ValueError, BridgeError):
            raise BridgeError('INVALID_RESPONSE', 'Things returned invalid page notes.') from None
        if byte_limit is not None and sum(len(s.encode('utf-8')) for s in result.values()) > byte_limit:
            raise BridgeError('NOTES_SEARCH_LIMIT', 'Task notes exceed the search text budget. Narrow the project, status, title or deadline filters.')
        return result

    def prepare_creation(self, destination, fields):
        destination = v.destination(destination)
        fields = v.creation_fields(fields, destination)
        response = self.transport.call("prepare_creation", {"destination": destination,
                                       "fields": {k: val for k, val in fields.items() if k != 'when'}})
        resolved = response.get("destination")
        if (type(resolved) is not dict or resolved.get("kind") != destination["kind"]
                or resolved.get("id") != destination["id"]
                or not isinstance(resolved.get("name"), str)
                or resolved.get("recurrence") != "unknown"
                or (destination["kind"] == "project" and resolved.get("status") != "open")):
            raise BridgeError("INVALID_RESPONSE", "Destination eligibility could not be verified.")
        return resolved

    def prepare_project(self, fields, area_id=None):
        from .project_creation import request_value, preflight_record
        request = request_value(fields, area_id)
        return preflight_record(self.transport.call('prepare_project', request), request)

    def check_tag_backend(self):
        import os
        from pathlib import Path
        if not os.access('/usr/bin/osascript', os.X_OK) or not os.access(Path(__file__).with_name('tag_creation.applescript'), os.R_OK):
            raise BridgeError('SCRIPT_UNAVAILABLE', 'The native tag dispatcher and verifier are unavailable.')

    def prepare_tag(self, fields):
        from .tag_creation import request_value, preflight_record
        return preflight_record(self.transport.call('prepare_tag', request_value(fields)))

    def inspect_tag(self, id):
        from .tag_creation import tag_record
        return tag_record(self.transport.call('inspect_tag', {'id': v.task_id(id)}), id)

    def inspect_tag_usage(self, id):
        from .tag_usage import checked_observation
        return checked_observation(self.transport.call('inspect_tag_usage', {'id': v.task_id(id)}), id)

    def create_tag(self, fields, *, execution='preview'):
        from .tag_creation import request_value, RECOVERY
        request = request_value(fields)
        self.policy.require(execution)
        response = self.transport.call('create_tag', {**request, 'execution': execution})
        if response.get('creation_acknowledged') is not True or response.get('write_started') is not True:
            raise BridgeError('WRITE_UNCERTAIN', 'Tag creation acknowledgment is incomplete. ' + RECOVERY, outcome='unknown')
        try:
            return v.task_id(response.get('id'))
        except BridgeError:
            raise BridgeError('WRITE_UNVERIFIED', 'Tag creation acknowledged without a reliable stable ID. ' + RECOVERY,
                              outcome='accepted_unverified', creation_acknowledged=True) from None

    def prepare_area(self, fields):
        from .area_creation import request_value, preflight_record
        return preflight_record(self.transport.call('prepare_area', request_value(fields)))

    def inspect_area(self, id):
        from .area_creation import area_record
        return area_record(self.transport.call('inspect_area', {'id': v.task_id(id)}), id)

    def create_area(self, fields, *, execution='preview'):
        from .area_creation import request_value, RECOVERY
        request = request_value(fields)
        self.policy.require(execution)
        response = self.transport.call('create_area', {**request, 'execution': execution})
        if response.get('creation_acknowledged') is not True or response.get('write_started') is not True:
            raise BridgeError('WRITE_UNCERTAIN', 'Area creation acknowledgment is incomplete. ' + RECOVERY,
                              outcome='unknown')
        try:
            id = v.task_id(response.get('id'))
            return id
        except (ValueError, BridgeError):
            raise BridgeError('WRITE_UNVERIFIED', 'Area creation returned no reliable acknowledgment and stable ID. ' + RECOVERY,
                              outcome='accepted_unverified', creation_acknowledged=True) from None

    def inspect_project(self, id, area_id=None):
        from .project_creation import project_record
        request = {'id': v.task_id(id)}
        if area_id is not None:
            request['area_id'] = v.task_id(area_id)
        return project_record(self.transport.call('inspect_project', request), id, area_id)

    def create_project(self, fields, *, execution='preview', area_id=None):
        from .project_creation import ProjectContainerURLTransport, request_value, require_support
        request = request_value(fields, area_id)
        self.policy.require(execution)
        require_support(request)
        transport = self.project_transport or ProjectContainerURLTransport(
            self.policy, validate_destination=self.prepare_project,
            receiver_factory=self.callback_config.receiver if self.callback_config else None)
        return transport.create_project(fields, area_id=area_id, execution=execution)

    def check_project_backend(self):
        import os
        from pathlib import Path
        if not os.access('/usr/bin/osascript', os.X_OK) or not os.access(Path(__file__).with_name('open_add_project_url.applescript'), os.R_OK):
            raise BridgeError('SCRIPT_UNAVAILABLE', 'The project creation dispatcher is unavailable.')

    def check_creation_backend(self, backend):
        """Check local dispatch prerequisites without binding or opening a URL.

        Destination preflight already exercises the native read transport. Callback
        availability at execution time cannot be established without reserving it.
        """
        import os
        from pathlib import Path
        if backend not in ('applescript', 'things_url'):
            raise BridgeError('UNSUPPORTED_CREATION_COMBINATION', 'Unknown creation backend.')
        script = 'things.applescript' if backend == 'applescript' else 'open_add_url.applescript'
        if not os.access('/usr/bin/osascript', os.X_OK) or not os.access(Path(__file__).with_name(script), os.R_OK):
            raise BridgeError('SCRIPT_UNAVAILABLE', 'The required local creation dispatcher is unavailable.')

    def inspect_created_task(self, id, destination):
        id, destination = v.task_id(id), v.destination(destination)
        response = self.transport.call("inspect_creation", {"id": id, "destination": destination})
        task = parse_task(response.get("row"))
        if task.id != id or response.get("kind") != "to do":
            raise BridgeError("INVALID_RESPONSE", "Creation returned an unsupported task identity.")
        return task, response.get("placement")

    @staticmethod
    def verify_creation_placement(destination, placement):
        destination = v.destination(destination)
        required = {"project_id", "area_id", "inbox", "inbox_matches"}
        if destination["kind"] == "project":
            required.add("project_matches")
        elif destination["kind"] == "area":
            required.update({'area_matches', 'area_collection_matches'})
        if type(placement) is not dict or not required <= placement.keys():
            raise BridgeError("INVALID_RESPONSE", "Placement properties or membership counts were not fetched.")
        if type(placement["inbox"]) is not bool or type(placement["inbox_matches"]) is not int:
            raise BridgeError("INVALID_RESPONSE", "Inbox membership is unavailable.")
        for key in ("project_id", "area_id"):
            if placement[key] is not None:
                v.task_id(placement[key])
        kind = destination["kind"]
        consistent_inbox = (placement["inbox_matches"] in (0, 1)
                            and placement["inbox"] == (placement["inbox_matches"] == 1))
        valid = (placement["inbox"] and placement["project_id"] is None and placement["area_id"] is None
                 if kind == "builtin" else
                 placement["project_id"] == destination["id"] and not placement["inbox"]
                 and type(placement["project_matches"]) is int and placement["project_matches"] == 1
                 if kind == "project" else
                 placement["area_id"] == destination["id"] and placement["project_id"] is None and not placement["inbox"]
                 and type(placement["area_matches"]) is int and placement["area_matches"] == 1
                 and type(placement['area_collection_matches']) is int and placement['area_collection_matches'] == 1)
        if not consistent_inbox or not valid:
            raise BridgeError("PLACEMENT_UNVERIFIED", "Observed direct placement or membership differs from the requested destination.")

    def get_created_task(self, id, destination):
        task, placement = self.inspect_created_task(id, destination)
        self.verify_creation_placement(destination, placement)
        return task

    def create_task(self, fields, *, execution="preview", destination=None):
        destination = v.destination(destination)
        fields = v.creation_fields(fields, destination)
        self.policy.require(execution, creation=(fields, destination))
        backend = v.require_creation_support(fields, destination)
        if backend == "things_url":
            if self.url_transport is None:
                from .url_creation import ProjectURLTransport
                self.url_transport = ProjectURLTransport(
                    self.policy, validate_destination=self.prepare_creation,
                    receiver_factory=self.callback_config.receiver if self.callback_config else None)
            return self.url_transport.create_task(fields, destination, execution=execution)
        response = self.transport.call("create", {"fields": fields, "execution": execution, "destination": destination})
        try:
            return v.task_id(response.get("id"))
        except BridgeError:
            raise BridgeError("WRITE_UNVERIFIED", "Things accepted creation but returned no valid stable ID. "
                              "Inspect Things before any manual retry.", outcome="accepted_unverified") from None

    def update_task(self, id, fields, *, execution="preview"):
        v.task_id(id)
        v.fields(fields)
        self.policy.require(execution)
        self._reject_existing_mutation()

    def complete_task(self, id, *, execution="preview"):
        v.task_id(id)
        self.policy.require(execution)
        self._reject_existing_mutation()

    def inspect_trash(self, id, kind):
        return self.transport.call("inspect_trash", {"id": id, "kind": kind})["name"]

    def restore_item(self, id, kind, destination, execution):
        response = self.transport.call("restore_existing", {
            "id": id, "kind": kind, "list": destination, "execution": execution,
        })
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact item. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    def get_project_any(self, id, include_notes=False):
        """One exact project, open or logged (Things leaves logged projects out of its projects list)."""
        from .details import collection_record
        try:
            return self.get_collection("project", id, include_notes)
        except BridgeError as error:
            if error.code not in ("ITEM_KIND_UNSUPPORTED", "NOT_FOUND"):
                raise
        request = {"kind": "project", "id": id, "include_notes": include_notes}
        return collection_record(self.transport.call("get_closed_project", {"id": id, "include_notes": include_notes}), request)

    def create_json(self, data, capability, check):
        """One json-link creation; returns the top-level item's ID from the callback."""
        if getattr(self, "json_transport", None) is None:
            from .json_creation import JSONTransport
            self.json_transport = JSONTransport(
                self.policy, receiver_factory=self.callback_config.receiver if self.callback_config else None)
        return self.json_transport.create(data, capability, check)

    def create_task_under_heading(self, fields, project_id, heading_id):
        """One Things-link creation into an exact project, under an exact heading."""
        if self.url_transport is None:
            from .url_creation import ProjectURLTransport
            self.url_transport = ProjectURLTransport(
                self.policy, validate_destination=self.prepare_creation,
                receiver_factory=self.callback_config.receiver if self.callback_config else None)
        return self.url_transport.create_task(fields, {"kind": "project", "id": project_id},
                                              execution="execute", heading_id=heading_id)

    def update_area(self, id, fields, execution):
        response = self.transport.call("mutate_area", {"id": id, "fields": fields, "execution": execution})
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact area. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    def update_tag(self, id, fields, execution):
        response = self.transport.call("mutate_tag", {"id": id, "fields": fields, "execution": execution})
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact tag. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    def update_project(self, id, fields, status, parent, execution):
        response = self.transport.call("mutate_project", {
            "id": id, "fields": fields, "status": status, "parent_context": parent, "execution": execution,
        })
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact project. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    def delete_item(self, id, kind, status, parent, execution):
        response = self.transport.call("delete_existing", {
            "id": id, "kind": kind, "status": status, "parent_context": parent, "execution": execution,
        })
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact item. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    def dispatch_existing_task(self, id, fields, status, parent, execution):
        response = self.transport.call("mutate_existing", {
            "id": id, "fields": fields, "status": status, "parent_context": parent, "execution": execution,
        })
        if response != {"ok": True, "id": id}:
            raise BridgeError("WRITE_UNVERIFIED", "The native acknowledgment did not match the exact task. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=id)
        return id

    @staticmethod
    def _reject_existing_mutation():
        # No caller assertion, title heuristic, or in-memory "created by us" list
        # can establish the current recurrence state. There is no bypass flag.
        raise BridgeError("RECURRENCE_UNSAFE", "AppleScript recurrence detection is unverified. "
                          "Existing-task writes are blocked, including tasks created by this bridge.")

