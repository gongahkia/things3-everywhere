"""Mock public-interface responses, including native selection before materialization."""
from copy import deepcopy

from things3_everywhere.errors import BridgeError
from things3_everywhere.workspace import SCAN_CAP, native_history_value

LOGBOOK = {'kind': 'builtin', 'id': 'Logbook'}
WINDOW = {'status': 'completed', 'completed_from': '2032-03-14', 'completed_before': '2032-03-15'}


class LifecycleTransport:
    def __init__(self, count=3):
        self.rows = [[f'history-{i:04}', 'Synthetic work', 'completed', [], '1999-01-01', None, None, None]
                     for i in range(count)]
        self.dates = {r[0]: {'completion_date': '2032-03-14T12:34:56+08:00',
                            'cancellation_date': '2032-03-14T12:34:56+08:00'} for r in self.rows}
        self.creation_dates = {r[0]: '2001-01-01T00:00:00+08:00' for r in self.rows}
        self.unlogged = set()
        self.trashed = set()
        self.projects = set()
        self.classes = {}
        self.notes = {r[0]: 'PRIVATE needle' for r in self.rows}
        self.calls = []
        self.materialized = []

    def call(self, operation, payload):
        self.calls.append((operation, deepcopy(payload)))
        if operation not in ('workspace_tasks', 'workspace_notes'):
            raise AssertionError('Mutation or unrelated dispatch')
        scope = payload['scope']
        rows = [r for r in self.rows if r[0] not in self.trashed and
                ((r[0] not in self.unlogged) if scope == LOGBOOK else (r[0] in self.unlogged))]
        if operation == 'workspace_notes':
            return {'rows': [[r[0], self.notes[r[0]]] for r in rows if r[0] in payload['ids']]}
        if 'logbook_project_id' in payload:
            rows = [r for r in rows if r[5] == payload['logbook_project_id']]
        history = payload.get('history')
        if history:
            history = native_history_value(scope, history)
            w = history['window']
            if w:
                rows = [r for r in rows if r[2] == w['status'] and self.dates[r[0]].get(w['field']) is not None
                        and w['from'] <= self.dates[r[0]][w['field']][:10] < w['before']]
        if len(rows) > SCAN_CAP:
            raise BridgeError('SNAPSHOT_LIMIT', 'Synthetic native candidate limit.')
        self.materialized.append(len(rows))
        result = []
        for r in rows:
            if r[0] in self.projects:
                continue
            if self.classes.get(r[0], 'tstk') not in ('tstk', 'tslt'):
                raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Synthetic unsupported class.')
            row = deepcopy(r)
            if history:
                row.append({field: self.dates[r[0]].get(field) for field in history['fields']})
            result.append(row)
        return {'rows': result}
