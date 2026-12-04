"""Synthetic native evidence and equivalent complete scoped reads; no app events."""
from copy import deepcopy

from things3_everywhere.project_summary import checked_summary
from things3_everywhere.workspace import checked_rows


class SummaryFixture:
    def __init__(self):
        self.projects = [
            ['project', 'project-a', 'Duplicate', None, 'open', None],
            ['project', 'project-b', 'Duplicate', None, 'completed', None],
            ['project', 'project-empty', 'Empty', None, 'open', None]]
        self.children = {'project-a': [
            ['open', 'open', 'project-a', True, False, 'ordinary'],
            ['completed', 'completed', 'project-a', True, False, 'ordinary'],
            ['canceled', 'canceled', 'project-a', True, False, 'ordinary'],
            ['logged-only', 'open', 'project-a', False, False, 'inactive'],
            ['wrapper', 'open', None, True, True, 'project']],
            'project-b': [['b-open', 'open', 'project-b', True, False, 'ordinary']],
            'project-empty': []}
        self.scan_calls = []

    def response(self):
        return {'ok': True, 'rows': deepcopy(self.projects),
                'project_tasks': [[p[1], deepcopy(self.children[p[1]])] for p in self.projects]}

    def workspace_scan(self, request):
        self.scan_calls.append(deepcopy(request))
        if request['operation'] == 'collections':
            if request.get('include_open_counts'):
                return checked_summary(self.response())
            return checked_rows({'rows': deepcopy(self.projects)}, 'project')
        id = request['scope']['id']
        rows = [[t[0], 'Synthetic task', t[1], [], None, t[2], None, 0]
                for t in self.children[id] if t[3] and not t[4]]
        return checked_rows({'rows': rows}, 'task')

    def workspace_notes(self, *args, **kwargs):
        raise AssertionError('Notes must not be accessed')
