"""Validate the complete bounded native count projection before exposing any count."""
from hashlib import sha256
import json

from .errors import BridgeError
from . import validation as v
from .workspace import MAX_BYTES, SCAN_CAP, checked_rows

PROJECT_CAP = SCAN_CAP
CHILD_CAP = SCAN_CAP


def checked_summary(response):
    projects = checked_rows(response, 'project')
    groups = response.get('project_tasks')
    if type(groups) is not list or len(groups) != len(projects):
        raise BridgeError('INVALID_RESPONSE', 'Project count coverage is incomplete; no counts returned.')
    by_id = {p['id']: p for p in projects}
    seen_projects, seen_tasks = set(), set()
    candidate_total = 0
    for group in groups:
        if type(group) is not list or len(group) != 2:
            raise BridgeError('INVALID_RESPONSE', 'Invalid project count evidence; no counts returned.')
        project_id, tasks = group
        if type(project_id) is not str or project_id not in by_id or project_id in seen_projects:
            raise BridgeError('IDENTITY_CONFLICT', 'Conflicting project count identity; no counts returned.')
        seen_projects.add(project_id)
        if type(tasks) is not list:
            raise BridgeError('INVALID_RESPONSE', 'Invalid child count evidence; no counts returned.')
        candidate_total += len(tasks)
        if candidate_total > CHILD_CAP:
            raise BridgeError('SNAPSHOT_LIMIT', 'Project summaries exceed 500 aggregate child candidates; no partial counts returned. Use individual project queries.')
        count = 0
        for row in tasks:
            if type(row) is not list or len(row) != 6:
                raise BridgeError('INVALID_RESPONSE', 'Invalid child count evidence; no counts returned.')
            id, status, parent, active, wrapper, kind = row
            v.task_id(id)
            if id in seen_tasks:
                raise BridgeError('IDENTITY_CONFLICT', 'Duplicate child identity across project counts; no counts returned.')
            seen_tasks.add(id)
            if (status not in ('open', 'completed', 'canceled') or type(active) is not bool
                    or type(wrapper) is not bool or kind not in ('ordinary', 'project', 'inactive')):
                raise BridgeError('INVALID_RESPONSE', 'Invalid child count observation; no counts returned.')
            if parent is not None:
                v.task_id(parent)
            if not active:
                if kind != 'inactive' or wrapper:
                    raise BridgeError('INVALID_RESPONSE', 'Invalid inactive child observation.')
                continue
            if wrapper:
                if kind != 'project':
                    raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Conflicting project wrapper kind.')
                continue
            if kind != 'ordinary':
                raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Child is not an ordinary task.')
            if parent != project_id:
                raise BridgeError('IDENTITY_CONFLICT', 'Active child parent conflicts with the selected project.')
            count += status == 'open'
        project = by_id[project_id]
        project['open_task_count'] = count
        project['_count_candidates'] = len(tasks)
        project['_count_digest'] = sha256(json.dumps(sorted(tasks), ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    if seen_projects != set(by_id):
        raise BridgeError('INVALID_RESPONSE', 'Project count coverage is incomplete; no counts returned.')
    if len(json.dumps(projects, ensure_ascii=True, allow_nan=False).encode()) > MAX_BYTES:
        raise BridgeError('SNAPSHOT_LIMIT', 'Project count summary exceeds its response budget; no counts returned.')
    return projects
