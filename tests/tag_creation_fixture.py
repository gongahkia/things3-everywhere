"""Synthetic native tag transport; never invokes Things or an AppleScript process."""
from copy import deepcopy
import json
import subprocess
import unicodedata
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.safety import WritePolicy
from things3_everywhere.transport import AppleScriptTransport


class TagFixture:
    def __init__(self, enabled=True):
        self.policy = WritePolicy(enabled)
        self.calls = []
        self.dispatches = 0
        self.tags = {}
        self.id = 'created-tag'
        self.returned_id = self.id
        self.override = None
        self.create_override = None
        self.preflight_override = None
        self.native_error = None
        self.final_collision = False
        self.transport = AppleScriptTransport(self.policy, run=self.native,
            preflight=lambda: {'tag_creation_present': True})
        self.adapter = ThingsAppleScriptAdapter(self.policy, transport=self.transport)
        # the subprocess is synthetic, so its availability must be synthetic too.
        self.adapter.check_tag_backend = Mock()

    def native(self, command, **options):
        assert command[0] == '/usr/bin/osascript' and command[1].endswith('/tag_creation.applescript')
        assert options['timeout'] == 20 and options['check'] is False
        request = json.loads(options['input'])
        self.calls.append(deepcopy(request))
        op = request['operation']
        if op == 'prepare_tag':
            title = request['fields']['title']
            key = lambda value: unicodedata.normalize('NFKC', value).casefold()
            exact = sum(t['name'] == title for t in self.tags.values())
            ambiguous = sum(t['name'] != title and key(t['name']) == key(title) for t in self.tags.values())
            body = {'ok': True, 'preflight': {'scanned_count': len(self.tags), 'exact_name_matches': exact,
                'ambiguous_name_matches': ambiguous, 'scope': 'application_tags', 'complete': True}}
            if self.preflight_override is not None:
                body = deepcopy(self.preflight_override)
        elif op == 'create_tag':
            assert options['env']['THINGS_ALLOW_WRITES'] == 'true' and request['execution'] == 'execute'
            if self.final_collision:
                return self.response(command, {'ok': False, 'write_started': False, 'error_number': 7205})
            self.dispatches += 1
            self.tags[self.id] = {'kind': 'tag', 'id': self.id, 'name': request['fields']['title'], 'parent_tag_id': None}
            if self.native_error is not None:
                raise self.native_error
            body = {'ok': True, 'id': self.returned_id, 'write_started': True, 'creation_acknowledged': True}
            if self.create_override is not None:
                body = deepcopy(self.create_override)
        elif op in ('inspect_tag', 'inspect_tag_usage'):
            body = {'ok': False, 'error_number': 7115}
            if request['id'] in self.tags:
                body = {'ok': True, 'tag': deepcopy(self.tags[request['id']]), 'class_code': 'tstg',
                        'typed_matches': 1, 'membership': 'application_tags'}
                if op == 'inspect_tag_usage':
                    title = self.tags[request['id']]['name']
                    key = lambda value: unicodedata.normalize('NFKC', value).casefold()
                    body['rows'] = [['tag', t['id'], t['name'], t['parent_tag_id'], None, None] for t in self.tags.values()]
                    body['preflight'] = {'scanned_count': len(self.tags), 'scope': 'application_tags', 'complete': True,
                        'exact_name_matches': sum(t['name'] == title for t in self.tags.values()),
                        'ambiguous_name_matches': sum(t['name'] != title and key(t['name']) == key(title) for t in self.tags.values())}
            if self.override is not None:
                body = deepcopy(self.override)
        else:
            raise AssertionError('Unexpected tag operation')
        return self.response(command, body)

    @staticmethod
    def response(command, body):
        return subprocess.CompletedProcess(command, 0, json.dumps(body).encode(), b'')
