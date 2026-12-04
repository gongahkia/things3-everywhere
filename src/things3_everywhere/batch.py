"""Exact-ID batch contracts; no cache, recovery lookup or mutation path."""
import json

from . import validation as v
from .details import DETAIL_BYTES, parent_record
from .errors import BridgeError
from .workspace import MAX_BYTES, NOTE_CHAR_CAP, NOTES_SEARCH_BYTES

MAX_TASKS = 25
REQUEST_BYTES = 8192
RESULT_BYTES = 4_000_000
ITEM_ERRORS = {
    'NOT_FOUND': 'No task exists with that stable ID.',
    'ITEM_KIND_UNSUPPORTED': 'Target is not a verified ordinary task; use things_get_collection for projects and areas.',
}


def request_value(ids, include_notes=False, include_parent=False, include_activation_date=False):
    if type(ids) is not list or not 1 <= len(ids) <= MAX_TASKS:
        v.invalid('ids must contain one to 25 distinct stable Things IDs.')
    checked = [v.task_id(id) for id in ids]
    if len(set(checked)) != len(checked):
        v.invalid('ids must not contain duplicates.')
    v.boolean(include_activation_date, 'include_activation_date')
    request = {'ids': checked, 'include_notes': v.boolean(include_notes, 'include_notes'),
               'include_parent': v.boolean(include_parent, 'include_parent')}
    if include_activation_date:
        request['include_activation_date'] = True
    return request


def limit_error():
    return BridgeError('BATCH_LIMIT', 'Batch exceeds a property, notes or response budget. Request fewer IDs or omit notes; no partial results returned.')


def byte_size(value):
    return len(json.dumps(value, ensure_ascii=True).encode('utf-8'))


def checked_response(response, request):
    from .adapter import parse_task
    try:
        if type(response) is not dict or set(response) != {'ok', 'results'} or response['ok'] is not True:
            raise ValueError()
        rows = response['results']
        if type(rows) is not list or len(rows) != len(request['ids']):
            raise ValueError()
        results = []
        notes_bytes = 0
        for id, entry in zip(request['ids'], rows):
            if type(entry) is not dict or entry.get('id') != id:
                raise ValueError()
            outcome = entry.get('outcome')
            if outcome in ('not_found', 'unsupported_kind'):
                code = 'NOT_FOUND' if outcome == 'not_found' else 'ITEM_KIND_UNSUPPORTED'
                if set(entry) != {'id', 'outcome', 'error_code'} or entry['error_code'] != code:
                    raise ValueError()
                results.append({'id': id, 'outcome': outcome,
                                'error': BridgeError(code, ITEM_ERRORS[code]).public()})
                continue
            expected = {'id', 'outcome', 'kind', 'row'} | ({'parent_context'} if request['include_parent'] else set())
            if outcome != 'found' or set(entry) != expected or entry['kind'] != 'to do':
                raise ValueError()
            task = parse_task(entry['row'], include_notes=request['include_notes'],
                              include_activation_date=request.get('include_activation_date', False))
            if task.id != id:
                raise ValueError()
            v.text(task.title, 'title', 500)
            if len(task.tags) > 100:
                raise limit_error()
            for tag in task.tags:
                v.text(tag, 'tag', 500)
            if request['include_notes']:
                if len(task.notes) > NOTE_CHAR_CAP:
                    raise limit_error()
                v.text(task.notes, 'notes', NOTE_CHAR_CAP)
                notes_bytes += len(task.notes.encode('utf-8'))
            if notes_bytes > NOTES_SEARCH_BYTES or byte_size(entry) > DETAIL_BYTES:
                raise limit_error()
            public_task = task.public(include_notes=request['include_notes'],
                                      include_activation_date=request.get('include_activation_date', False))
            result = {'id': id, 'outcome': 'found', 'task': public_task}
            if request['include_parent']:
                result['parent_context'] = parent_record(entry['parent_context'])
            results.append(result)
        body = {'results': results, 'requested_count': len(results),
                'found_count': sum(r['outcome'] == 'found' for r in results),
                'consistency': 'bounded_non_atomic'}
        if byte_size(body) > MAX_BYTES:
            raise limit_error()
        return body
    except BridgeError as error:
        if error.code == 'BATCH_LIMIT':
            raise
        raise BridgeError('INVALID_RESPONSE', 'Things returned invalid batch records; no partial results returned.') from None
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise BridgeError('INVALID_RESPONSE', 'Things returned incomplete or conflicting batch records; no partial results returned.') from None
