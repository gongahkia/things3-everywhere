"""Explicit UI navigation and bounded, non-atomic selection reads."""

from . import validation as v
from .batch import MAX_TASKS, byte_size, checked_response, MAX_BYTES
from .errors import BridgeError


def show_request(kind, id, execution='preview'):
    if kind not in ('task', 'project', 'area') or execution not in ('preview', 'show'):
        v.invalid('Navigation requires a task, project or area and preview or show execution.')
    return {'kind': kind, 'id': v.task_id(id), 'execution': execution}


def selection_limit():
    return BridgeError('SELECTION_LIMIT', 'Selection exceeds a task, property, notes or response bound. Select at most 25 tasks or omit notes; no partial results returned.')


def selected_response(response, include_notes):
    v.boolean(include_notes, 'include_notes')
    try:
        if type(response) is not dict or set(response) != {'ok', 'results'} or response['ok'] is not True:
            raise ValueError()
        entries = response['results']
        if type(entries) is not list:
            raise ValueError()
        if len(entries) > MAX_TASKS or byte_size(response) > MAX_BYTES:
            raise selection_limit()
        ids = []
        for entry in entries:
            if type(entry) is not dict or entry.get('outcome') != 'found' or entry.get('kind') != 'to do':
                raise ValueError()
            id = v.task_id(entry.get('id'))
            if id in ids:
                raise ValueError()
            ids.append(id)
        # reuse the exact-ID row/projection and per-item/aggregate budget checks.
        checked = checked_response(response, {'ids': ids, 'include_notes': include_notes, 'include_parent': False})
        result = {'tasks': [entry['task'] for entry in checked['results']], 'count': len(ids),
                'notes_state': 'included' if include_notes else 'not_requested',
                'selection_state': 'selected_tasks' if ids else 'no_selected_to_dos',
                'ui_dependent': True, 'consistency': 'bounded_non_atomic',
                'limitations': ['Selection is sampled once; task reads and UI observations are not atomic.',
                                'No selected to-dos does not establish whether a project or area is selected.']}
        if byte_size(result) > MAX_BYTES:
            raise selection_limit()
        return result
    except BridgeError as error:
        if error.code == 'SELECTION_LIMIT':
            raise
        if error.code == 'BATCH_LIMIT':
            raise selection_limit() from None
        raise BridgeError('INVALID_RESPONSE', 'Things returned an invalid selected-task identity or projection; no partial results returned.') from None
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise BridgeError('INVALID_RESPONSE', 'Things returned incomplete or contradictory selected-task records; no partial results returned.') from None
