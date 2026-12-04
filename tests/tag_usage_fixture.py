"""Scoped synthetic observations; tag identity uses the production adapter parser."""
from copy import deepcopy

from tag_creation_fixture import TagFixture
from workspace_fixture import WorkspaceFixture


class TagUsageFixture(WorkspaceFixture):
    def __init__(self, count=5):
        super().__init__(count)
        self.native = TagFixture(enabled=False)
        self.native.tags = {
            'tag-a': {'kind': 'tag', 'id': 'tag-a', 'name': 'Direct', 'parent_tag_id': 'tag-parent'},
            'tag-parent': {'kind': 'tag', 'id': 'tag-parent', 'name': 'Parent', 'parent_tag_id': None}}
        self.tag_calls = []
        self.tag_hook = None
        self.scan_hook = None

    def inspect_tag_usage(self, id):
        self.tag_calls.append(id)
        if self.tag_hook:
            self.tag_hook(self, len(self.tag_calls))
        return self.native.adapter.inspect_tag_usage(id)

    def workspace_scan(self, request):
        rows = super().workspace_scan(request)
        if request['scope'] == {'kind': 'builtin', 'id': 'Logbook'}:
            rows = [r for r in rows if r['id'] in self.logged_ids]
        if self.scan_hook:
            self.scan_hook(self, len(self.scan_calls))
        return deepcopy(rows)
