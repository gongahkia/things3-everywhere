"""Production creation/verifier with in-memory native and callback I/O only."""

from copy import deepcopy
import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.url_creation import ProjectURLTransport, LoopbackCallbacks
from creation_fixture import CreationTransport
from test_project_creation import URLRuntime


class Fixture:
    def __init__(self):
        self.policy = WritePolicy(False)
        self.data = CreationTransport()
        self.data.containers['project-a'] = ('project', 'Dev Roadmap', 'open')
        self.url = URLRuntime()
        self.url.ids = 'new-task'
        self.writes = []
        self.native_calls = []
        self.after_write = None
        self.native_error = None
        native = AppleScriptTransport(self.policy, run=self.native,
                                      preflight=lambda: {'tag_creation_present': True})
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=native)
        # this composition has no osascript dispatcher; both sinks are in memory.
        self.adapter.check_creation_backend = self.check_backend
        self.adapter.url_transport = ProjectURLTransport(self.policy, validate_destination=self.adapter.prepare_creation,
            run=self.send_url, receiver_factory=lambda **kw: LoopbackCallbacks(server_factory=self.url.server, **kw),
            clock=self.url.clock)
        with patch('things3_everywhere.diagnostics.revision', return_value=None):
            self.service = ThingsService(self.adapter, self.policy, approved_creation=True)

    @staticmethod
    def check_backend(backend):
        if backend not in ('applescript', 'things_url'):
            raise AssertionError('Unexpected synthetic backend')

    def native(self, command, **options):
        request = json.loads(options['input'])
        operation = request.pop('operation')
        self.native_calls.append((operation, deepcopy(request), options['env']['THINGS_ALLOW_WRITES']))
        if operation == 'create':
            assert options['env']['THINGS_ALLOW_WRITES'] == 'true'
            self.writes.append(deepcopy(request))
            if self.native_error:
                raise self.native_error
        else:
            assert options['env']['THINGS_ALLOW_WRITES'] == 'false'
        pending = deepcopy(request)
        # Pending is an existing synthetic tag, mapped only within this fixture.
        if operation == 'prepare_creation' and pending['fields'].get('tags') == ['Pending']:
            pending['fields']['tags'] = ['Existing']
        if operation == 'workspace_collections':
            rows = {'project': [['project', 'project-a', 'Dev Roadmap', None, 'open', None]],
                    'tag': [['tag', 'tag-pending', 'Pending', None, None, None]],
                    'area': [['area', 'area-a', 'Synthetic Area', None, None, None]],
                    'builtin': [['builtin', 'native-inbox', 'Inbox', None, None, 'Inbox']]}
            result = {'rows': rows[request['kind']]}
        else:
            if operation == 'create':
                self.data.receipt = 'new-task' if len(self.writes) == 1 else f'new-task-{len(self.writes)}'
            result = self.data.call(operation, pending)
            if operation == 'create':
                self.data.created['row'][0] = self.data.receipt
        if operation == 'create' and self.after_write:
            self.after_write(self)
        return subprocess.CompletedProcess(command, 0, json.dumps({'ok': True, **result}).encode(), b'')

    def send_url(self, command, **options):
        assert options['env']['THINGS_ALLOW_WRITES'] == 'true'
        params = parse_qs(urlsplit(json.loads(options['input'])['url']).query, keep_blank_values=True)
        fields = {'title': params['title'][0]}
        for key in ('notes', 'deadline'):
            if key in params:
                fields[key] = params[key][0]
        if 'tags' in params:
            fields['tags'] = params['tags'][0].split(',') if params['tags'][0] else []
        destination = {'kind': 'project' if params['list-id'][0].startswith('project') else 'area',
                       'id': params['list-id'][0]}
        self.writes.append({'fields': fields, 'destination': destination})
        self.data.receipt = 'new-task' if len(self.writes) == 1 else f'new-task-{len(self.writes)}'
        self.data.call('create', {'fields': fields, 'destination': destination})
        self.data.created['row'][0] = self.data.receipt
        self.url.ids = self.data.receipt
        if self.after_write:
            self.after_write(self)
        return self.url.run(command, **options)


class Session:
    """Automated test response, never presented as physical human evidence."""
    def __init__(self, action='accept', confirm=True, hook=None, supported=True, response=None):
        self.client_params = SimpleNamespace(capabilities=SimpleNamespace(
            elicitation=SimpleNamespace(form=object()) if supported else None))
        self.action, self.confirm, self.hook, self.response = action, confirm, hook, response
        self.forms = []

    async def elicit_form(self, message, schema):
        self.forms.append((message, schema))
        if self.hook:
            await self.hook()
        return self.response if self.response is not None else SimpleNamespace(
            action=self.action, content={'confirm': self.confirm} if self.action == 'accept' else None)
