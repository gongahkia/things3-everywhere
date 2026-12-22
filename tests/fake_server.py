"""Subprocess fixture: always synthetic, never selectable by production config."""

from dataclasses import replace
import logging
import os
import sys

from unittest.mock import patch

from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere import server
from things3_everywhere.service import ThingsService
from test_service import FakeAdapter, sample
from workspace_fixture import WorkspaceFixture


class ManualFakeAdapter(FakeAdapter):
    def inspect_tag_usage(self, id):
        from tag_usage_fixture import TagUsageFixture
        if not hasattr(self, '_usage_fixture'):
            self._usage_fixture = TagUsageFixture()
        return self._usage_fixture.inspect_tag_usage(id)

    def tag_fixture(self):
        from tag_creation_fixture import TagFixture
        if not hasattr(self, '_tag_fixture'):
            self._tag_fixture = TagFixture(self.policy.enabled)
            failure = os.environ.get('TEST_TAG_FAILURE')
            if failure == 'timeout':
                import subprocess
                self._tag_fixture.native_error = subprocess.TimeoutExpired(['synthetic'], 20)
            elif failure == 'mismatch':
                self._tag_fixture.returned_id = 'wrong-tag'
        return self._tag_fixture

    def check_tag_backend(self):
        return self.tag_fixture().adapter.check_tag_backend()

    def prepare_tag(self, fields):
        return self.tag_fixture().adapter.prepare_tag(fields)

    def create_tag(self, fields, *, execution='preview'):
        return self.tag_fixture().adapter.create_tag(fields, execution=execution)

    def inspect_tag(self, id):
        return self.tag_fixture().adapter.inspect_tag(id)

    def area_fixture(self):
        from area_creation_fixture import AreaFixture
        if not hasattr(self, '_area_fixture'):
            self._area_fixture = AreaFixture(self.policy.enabled)
            failure = os.environ.get('TEST_AREA_FAILURE')
            if failure == 'timeout':
                import subprocess
                self._area_fixture.native_error = subprocess.TimeoutExpired(['synthetic'], 20)
            elif failure == 'mismatch':
                self._area_fixture.override = {'ok': True, 'collection': {
                    'kind': 'area', 'id': 'created-area', 'name': 'Wrong', 'tags': []},
                    'typed_matches': 1, 'class_code': 'tsaa', 'direct_task_count': 0, 'project_count': 0}
        return self._area_fixture

    def prepare_area(self, fields):
        return self.area_fixture().adapter.prepare_area(fields)

    def create_area(self, fields, *, execution='preview'):
        return self.area_fixture().adapter.create_area(fields, execution=execution)

    def inspect_area(self, id):
        return self.area_fixture().adapter.inspect_area(id)

    def create_task(self, *args, **kwargs):
        id = super().create_task(*args, **kwargs)
        number = len(self.writes)
        if number > 1:
            id = f'synthetic-new-{number}'
            self.tasks[id] = replace(self.tasks['synthetic-new'], id=id)
        if os.environ.get('TEST_BATCH_FAILURE_AT') == str(number):
            self.after_write_read_error = True
        return id

    def project_fixture(self):
        from project_container_fixture import ProjectFixture
        if not hasattr(self, '_project_fixture'):
            self._project_fixture = ProjectFixture(self.policy.enabled)
            failure = os.environ.get('TEST_PROJECT_FAILURE')
            if failure == 'timeout':
                self._project_fixture.url.event = 'timeout'
            elif failure == 'mismatch':
                self._project_fixture.after_dispatch = lambda fixture: fixture.project.update(notes='Unexpected')
        return self._project_fixture

    def prepare_project(self, fields, area_id=None):
        return self.project_fixture().adapter.prepare_project(fields, area_id)

    def check_project_backend(self):
        return self.project_fixture().adapter.check_project_backend()

    def inspect_project(self, id, area_id=None):
        return self.project_fixture().adapter.inspect_project(id, area_id)

    def create_project(self, fields, *, execution='preview', area_id=None):
        return self.project_fixture().adapter.create_project(fields, execution=execution, area_id=area_id)

    def ui_adapter(self):
        from things3_everywhere.adapter import ThingsAppleScriptAdapter
        owner = self
        class SyntheticUITransport:
            def call(self, operation, request):
                if operation == 'selected_tasks':
                    entries = []
                    for id in ('synthetic-a', 'synthetic-b'):
                        task = owner.get_task(id, include_notes=request['include_notes'])
                        entries.append({'id': id, 'kind': 'to do', 'outcome': 'found',
                                        'row': [id, task.title, *([task.notes] if request['include_notes'] else []),
                                                task.status, task.tags, task.deadline]})
                    return {'ok': True, 'results': entries}
                if operation not in ('prepare_show', 'show_item'):
                    raise AssertionError('Unexpected UI operation')
                if request['kind'] == 'task':
                    owner.get_task(request['id'], include_notes=False)
                else:
                    owner.get_collection(request['kind'], request['id'])
                return {'ok': True, 'id': request['id'], 'kind': request['kind'], 'shown': operation == 'show_item'}
        return ThingsAppleScriptAdapter(transport=SyntheticUITransport())

    def show_item(self, kind, id, execution='preview'):
        return self.ui_adapter().show_item(kind, id, execution)

    def get_selected_tasks(self, include_notes=False):
        return self.ui_adapter().get_selected_tasks(include_notes)

    def get_tasks(self, ids, *, include_notes=False, include_parent=False, include_activation_date=False, include_membership=False):
        from things3_everywhere.batch import checked_response, request_value
        request = request_value(ids, include_notes, include_parent, include_activation_date, include_membership)
        entries = []
        recurrences = {}
        for id in ids:
            try:
                task, parent = self.get_task_with_parent(id, include_notes=include_notes, include_activation_date=include_activation_date)
                recurrences[id] = task.recurrence
                row = [task.id, task.title, *([task.notes] if include_notes else []),
                       task.status, task.tags, task.deadline]
                if include_activation_date:
                    row.append(task.activation_date)
                entry = {'id': id, 'outcome': 'found', 'kind': 'to do', 'row': row}
                if include_parent:
                    entry['parent_context'] = parent
            except BridgeError as error:
                if error.code not in ('NOT_FOUND', 'ITEM_KIND_UNSUPPORTED'):
                    raise
                entry = {'id': id, 'outcome': 'not_found' if error.code == 'NOT_FOUND' else 'unsupported_kind',
                         'error_code': error.code}
            if include_membership:
                entry['membership'] = {'application': 'present' if entry['outcome'] == 'found' else 'not_observed',
                                       'logbook': 'not_observed', 'trash': 'not_observed'}
            entries.append(entry)
        result = checked_response({'ok': True, 'results': entries}, request)
        for entry in result['results']:
            if entry['outcome'] == 'found':
                entry['task']['recurrence'] = recurrences[entry['id']]
        return result

    def get_task(self, id, *, include_notes=True, include_activation_date=False):
        if id in ('project-a', 'project-b', 'area-a'):
            raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Synthetic collection is not a task.')
        task = (replace(sample(id), notes=sample(id).notes if include_notes else None)
                if id.startswith('task-') else super().get_task(id, include_notes=include_notes))
        if include_activation_date:
            from things3_everywhere.scheduling import activation_value
            missing_activation = id == 'synthetic-b' or (id.startswith('task-') and int(id[5:]) % 2 == 1)
            task = replace(task, **activation_value(None if missing_activation else '2032-02-29T00:00:00+08:00'))
        return task

    def get_collection(self, kind, id, include_notes=False):
        from things3_everywhere.details import collection_request, collection_record
        request = collection_request(kind, id, include_notes)
        rows = WorkspaceFixture().workspace_scan({'operation': 'collections', 'kind': kind})
        matches = [r for r in rows if r['id'] == id]
        if len(matches) != 1:
            raise BridgeError('NOT_FOUND', 'Synthetic missing collection.')
        row = matches[0]
        record = {'kind': kind, 'id': id, 'name': row['name'], 'tags': []}
        if kind == 'project':
            record.update(status=row['status'], area_id=row['area_id'], deadline=None)
            if include_notes:
                record['notes'] = 'Synthetic project notes'
        return collection_record({'collection': record}, request)

    def get_task_with_parent(self, id, *, include_notes=True, include_activation_date=False):
        if id.startswith('task-'):
            return self.get_task(id, include_notes=include_notes, include_activation_date=include_activation_date), {'project_id': None, 'area_id': 'area-a'}
        return self.get_task(id, include_notes=include_notes, include_activation_date=include_activation_date), {'project_id': None, 'area_id': None}

    def lifecycle_transport(self):
        from lifecycle_fixture import LifecycleTransport
        fixture = LifecycleTransport(4)
        fixture.rows[-1][2] = 'canceled'
        return fixture

    def workspace_scan(self, request):
        if 'history' in request:
            from things3_everywhere.adapter import ThingsAppleScriptAdapter
            return ThingsAppleScriptAdapter(transport=self.lifecycle_transport()).workspace_scan(request)
        fixture = WorkspaceFixture()
        for index in (5, 150):
            fixture.rows[index][1] = 'Workspace notes control'
        rows = fixture.workspace_scan(request)
        if request.get('include_activation_date'):
            from things3_everywhere.scheduling import activation_value
            for index, row in enumerate(rows):
                row.update(activation_value('2032-02-29T00:00:00+08:00' if index % 2 == 0 else None))
        return rows

    def workspace_notes(self, scope, ids, *, byte_limit=None):
        if ids and all(id.startswith('history-') for id in ids):
            return {id: self.lifecycle_transport().notes[id] for id in ids}
        return WorkspaceFixture().workspace_notes(scope, ids, byte_limit=byte_limit)

    def get_handoff_task(self, id, *, allow_logbook=False):
        task = self.get_task(id)
        # synthetic completed items model the already-logged case.
        if task.status != 'open' and not allow_logbook:
            raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Synthetic item is logged.')
        return task

    def get_movement_snapshot(self, id, destination):
        from things3_everywhere.adapter import ThingsAppleScriptAdapter
        owner = self
        class MovementTransport:
            def call(self, operation, request):
                assert operation == 'inspect_move'
                task = owner.get_handoff_task(request['id'])
                _, parent = owner.get_task_with_parent(request['id'])
                project = owner.get_collection(**request['destination'])
                project = {key: project[key] for key in ('kind', 'id', 'name', 'status', 'area_id', 'tags', 'deadline')}
                return {'ok': True, 'kind': 'to do',
                        'row': [task.id, task.title, task.notes, task.status, task.tags, task.deadline],
                        'parent_context': parent, 'collection': project,
                        'destination_matches': int(parent['project_id'] == project['id'])}
        return ThingsAppleScriptAdapter(transport=MovementTransport()).get_movement_snapshot(id, destination)

    def reveal_task(self, id):
        return self.get_task(id).id


class FailOnWriteAdapter(ManualFakeAdapter):
    """Count entry to a mutation method, even if it would reject internally."""
    mutation_attempts = 0

    def forbidden_mutation(self, *args, **kwargs):
        self.mutation_attempts += 1
        raise AssertionError("Read-only test reached an adapter mutation method")

    create_task = forbidden_mutation
    create_project = forbidden_mutation
    create_area = forbidden_mutation
    create_tag = forbidden_mutation
    update_task = forbidden_mutation
    complete_task = forbidden_mutation


if __name__ == "__main__":
    enabled = os.environ.get("TEST_ENABLE_FAKE_WRITES") == "true"
    adapter_type = ManualFakeAdapter if enabled else FailOnWriteAdapter
    adapter = adapter_type([sample(), sample("synthetic-b")], enabled=enabled)
    # The checkers cover the single-purpose tools; test_core_tools covers the general ones.
    os.environ.setdefault('THINGS_TOOLSET', 'detailed')
    server.configure_logging()
    sys.stderr.write("Synthetic MCP fixture: fake Things adapter; no Things access.\n")
    logging.warning("PRIVATE_LOG_SENTINEL with notes and arguments %r", {"notes": "secret synthetic notes"})
    try:
        # Exercise the production main/logging/stdio/SDK path. Only composition is fake.
        with patch.object(server, "live_service", return_value=ThingsService(adapter, WritePolicy(enabled))), \
                patch("things3_everywhere.diagnostics.find_app", side_effect=BridgeError("APP_NOT_FOUND", "Synthetic app absent.")):
            server.main()
    finally:
        if not enabled and (adapter.mutation_attempts or adapter.writes):
            sys.exit(5)

