"""Synthetic supported native interface; no real subprocesses or Things writes."""
from copy import deepcopy
import json
import subprocess

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.safety import WritePolicy
from things3_everywhere.transport import AppleScriptTransport


class AreaFixture:
    def __init__(self, enabled=True):
        self.policy = WritePolicy(enabled)
        self.calls = []
        self.dispatches = 0
        self.areas = {}
        self.id = 'created-area'
        self.returned_id = self.id
        self.override = None
        self.create_override = None
        self.preflight_override = None
        self.native_error = None
        self.change_before_dispatch = False
        self.transport = AppleScriptTransport(self.policy, run=self.native,
            preflight=lambda: {'area_creation_present': True})
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=self.transport)

    def native(self, command, **options):
        assert command[0] == '/usr/bin/osascript' and command[1].endswith('/area_creation.applescript')
        assert options['timeout'] == 20 and options['check'] is False
        request = json.loads(options['input'])
        self.calls.append(deepcopy(request))
        op = request['operation']
        if op == 'prepare_area':
            title = request['fields']['title']
            body = {'ok': True, 'preflight': {'scanned_count': len(self.areas),
                'exact_name_matches': sum(a['name'] == title for a in self.areas.values()), 'scope': 'application_areas'}}
            if self.preflight_override is not None:
                body = deepcopy(self.preflight_override)
        elif op == 'create_area':
            assert options['env']['THINGS_ALLOW_WRITES'] == 'true' and request['execution'] == 'execute'
            if self.change_before_dispatch:
                return self.response(command, {'ok': False, 'write_started': False, 'error_number': 7203})
            self.dispatches += 1
            self.areas[self.id] = {'kind': 'area', 'id': self.id, 'name': request['fields']['title'], 'tags': []}
            if isinstance(self.native_error, Exception):
                raise self.native_error
            body = {'ok': True, 'id': self.returned_id, 'write_started': True, 'creation_acknowledged': True}
            if self.create_override is not None:
                body = deepcopy(self.create_override)
        elif op == 'inspect_area':
            if request['id'] not in self.areas:
                body = {'ok': False, 'error_number': 7115}
            else:
                body = {'ok': True, 'collection': deepcopy(self.areas[request['id']]),
                    'typed_matches': 1, 'class_code': 'tsaa', 'direct_task_count': 0, 'project_count': 0}
            if self.override is not None:
                body = deepcopy(self.override)
        else:
            raise AssertionError('Unexpected native operation')
        return self.response(command, body)

    @staticmethod
    def response(command, body):
        return subprocess.CompletedProcess(command, 0, json.dumps(body).encode(), b'')
