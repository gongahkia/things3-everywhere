"""Synthetic workspace source. No app access or mutation implementation."""
from copy import deepcopy

from things3_everywhere.workspace import checked_rows, SCAN_CAP
from things3_everywhere.errors import BridgeError


class WorkspaceFixture:
    def __init__(self, count=205):
        self.rows = [[f'task-{i:04}', 'Duplicate 雪 "\\\nTitle', 'open', ['Direct'],
                      '2032-02-29', None, 'area-a', i] for i in range(count)]
        self.logged_ids = set()
        self.trashed_ids = set()
        self.scan_calls = []
        self.notes_calls = []

    def workspace_scan(self, request):
        self.scan_calls.append(deepcopy(request))
        if request['operation'] == 'tasks':
            scope = request['scope']
            rows = self.rows
            if scope['kind'] == 'builtin' and scope['id'] == 'Logbook':
                rows = [r for r in rows if r[2] != 'open']
            elif scope['kind'] == 'builtin':
                rows = [r for r in rows if r[2] == 'open']
            elif scope['kind'] == 'area':
                if scope['id'] != 'area-a':
                    raise BridgeError('NOT_FOUND', 'Synthetic missing area.')
                rows = [r for r in rows if r[6] == scope['id'] and r[5] is None]
            else:
                if scope['id'] not in ('project-a', 'project-b'):
                    raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Synthetic wrong project kind.')
                rows = [r for r in rows if r[5] == scope['id']]
            if scope['kind'] in ('project', 'area'):
                rows = [r for r in rows if r[0] not in self.logged_ids | self.trashed_ids]
            if len(rows) > SCAN_CAP:
                raise BridgeError('SNAPSHOT_LIMIT', 'Synthetic scan limit.')
            return checked_rows({'rows': deepcopy(rows)}, 'task')
        kind = request['kind']
        rows = {
            'builtin': [['builtin', 'list-' + n, n, None, None, n] for n in
                        ('Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday', 'Logbook')],
            'project': [['project', 'project-a', 'Duplicate', 'area-a', 'open', None],
                        ['project', 'project-b', 'Duplicate', None, 'completed', None]],
            'area': [['area', 'area-a', 'Duplicate', None, None, None]],
            'tag': [['tag', 'tag-a', 'Direct', 'tag-parent', None, None],
                    ['tag', 'tag-parent', 'Parent', None, None, None]],
        }[kind]
        if request.get('include_open_counts'):
            from things3_everywhere.project_summary import checked_summary
            groups = []
            for project in rows:
                children = [[r[0], r[2], r[5], r[0] not in self.logged_ids | self.trashed_ids,
                             False, 'inactive' if r[0] in self.logged_ids | self.trashed_ids else 'ordinary']
                            for r in self.rows if r[5] == project[1]]
                groups.append([project[1], children])
            return checked_summary({'rows': rows, 'project_tasks': groups})
        return checked_rows({'rows': rows}, kind)

    def workspace_notes(self, scope, ids, *, byte_limit=None):
        self.notes_calls.append(list(ids))
        return {id: 'Explicit notes 雪 "\\\n' for id in ids}
