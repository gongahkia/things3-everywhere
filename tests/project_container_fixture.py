"""Production project paths with synthetic native reads, socket and URL I/O."""
from copy import deepcopy
import json
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.project_creation import ProjectContainerURLTransport
from things3_everywhere.safety import WritePolicy
from things3_everywhere.url_creation import LoopbackCallbacks
from test_project_creation import URLRuntime


class ProjectFixture:
    def __init__(self, enabled=True):
        self.policy = WritePolicy(enabled)
        self.url = URLRuntime()
        self.calls = []
        self.duplicates = 0
        self.unclassified = 0
        self.tags = {'Existing', '雪'}
        self.override = None
        self.after_dispatch = None
        self.project = {'kind': 'project', 'id': 'created-one', 'name': 'Synthetic project',
                        'notes': '', 'tags': [], 'deadline': None, 'status': 'open', 'area_id': None}
        self.response = {'ok': True, 'collection': self.project, 'typed_matches': 1,
                         'class_code': 'tspt', 'child_count': 0}
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=self)
        self.adapter.check_project_backend = Mock()
        self.backend = ProjectContainerURLTransport(self.policy, validate_destination=self.adapter.prepare_project,
            run=self.send, receiver_factory=lambda **kwargs: LoopbackCallbacks(server_factory=self.url.server, **kwargs),
            clock=self.url.clock)
        self.adapter.project_transport = self.backend

    def call(self, operation, request):
        self.calls.append((operation, deepcopy(request)))
        if operation == 'prepare_project':
            if any(name not in self.tags for name in request['fields'].get('tags', [])):
                raise BridgeError('UNKNOWN_TAG', 'Synthetic missing/ambiguous tag.')
            area = None
            if 'area_id' in request:
                if request['area_id'] != 'area-one':
                    raise BridgeError('NOT_FOUND', 'Synthetic missing area.')
                area = {'kind': 'area', 'id': 'area-one', 'name': 'Synthetic area',
                        'class_code': 'tsaa', 'typed_matches': 1, 'membership': 'application_areas'}
            return {'ok': True, 'preflight': {'exact_name_matches': self.duplicates, 'unclassified_history_matches': self.unclassified, 'tags_verified': True,
                    'area': area, 'duplicate_scope': 'application_projects_and_logbook'}}
        if operation == 'inspect_project':
            if isinstance(self.override, Exception):
                raise self.override
            response = deepcopy(self.override if self.override is not None else self.response)
            if 'area_id' in request and self.override is None:
                response.setdefault('area_membership', {'id': request['area_id'], 'class_code': 'tsaa',
                    'typed_matches': 1, 'project_matches': 1, 'source': 'application_projects_direct_area_scan'})
            return response
        raise AssertionError('Unexpected native operation')

    def send(self, command, **kwargs):
        parameters = parse_qs(urlsplit(json.loads(kwargs['input'])['url']).query, keep_blank_values=True)
        assert urlsplit(json.loads(kwargs['input'])['url']).path == '/add-project'
        assert not set(parameters) - {'title', 'notes', 'tags', 'deadline', 'area-id', 'x-success', 'x-error', 'x-cancel'}
        self.project.update(name=parameters['title'][0], notes=parameters.get('notes', [''])[0],
                            tags=parameters['tags'][0].split(',') if parameters.get('tags', [''])[0] else [],
                            deadline=parameters.get('deadline', [None])[0], area_id=parameters.get('area-id', [None])[0])
        if self.after_dispatch:
            self.after_dispatch(self)
        return self.url.run(command, **kwargs)
