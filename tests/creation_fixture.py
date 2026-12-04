"""In-memory native creation records; no application detection or dispatch."""
import copy

from things3_everywhere.errors import BridgeError


class CreationTransport:
    def __init__(self):
        self.calls = []
        self.containers = {"project-a": ("project", "Same name", "open"),
                           "project-b": ("project", "Same name", "open"),
                           "area-a": ("area", "Same name", None)}
        self.created = None
        self.override = {}
        self.failure = None
        self.receipt = "new-task"

    def call(self, operation, payload):
        self.calls.append((operation, copy.deepcopy(payload)))
        if operation == "prepare_creation":
            d = payload['destination']
            if d['kind'] == 'builtin':
                name, status = 'Inbox', None
            else:
                if d['id'] not in self.containers:
                    raise BridgeError('NOT_FOUND', 'Synthetic missing container.')
                kind, name, status = self.containers[d['id']]
                if kind != d['kind']:
                    raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Synthetic wrong kind.')
                if kind == 'project' and status != 'open':
                    raise BridgeError('DESTINATION_INELIGIBLE', 'Synthetic closed project.')
            if any(t != 'Existing' for t in payload['fields'].get('tags', [])):
                raise BridgeError('UNKNOWN_TAG', 'Synthetic unknown or ambiguous tag.')
            return {'destination': {**d, 'name': name, 'status': status, 'recurrence': 'unknown'}}
        if operation == 'create':
            if self.failure:
                raise self.failure
            f, d = payload['fields'], payload['destination']
            self.created = {'kind': 'to do', 'row': ['new-task', f['title'], f.get('notes', ''),
                            'open', f.get('tags', []), f.get('deadline')],
                            'placement': {'project_id': d['id'] if d['kind'] == 'project' else None,
                                          'area_id': d['id'] if d['kind'] == 'area' else None,
                                          'inbox': d['kind'] == 'builtin', 'inbox_matches': int(d['kind'] == 'builtin'),
                                          'project_matches': int(d['kind'] == 'project'), 'area_matches': int(d['kind'] == 'area'),
                                          'area_collection_matches': int(d['kind'] == 'area')}}
            return {'id': self.receipt}
        if operation == 'inspect_creation':
            if self.failure:
                raise self.failure
            return {**self.created, **self.override}
        raise AssertionError('Unexpected operation')

