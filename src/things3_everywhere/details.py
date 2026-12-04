"""Bounded public detail records; null means fetched and empty, never unavailable."""
import json

from . import validation as v
from .errors import BridgeError

DETAIL_BYTES = 200000


def movement_destination(value):
    if type(value) is not dict or set(value) != {'kind', 'id'} or value['kind'] != 'project':
        v.invalid('Manual movement requires one typed project destination.')
    return {'kind': 'project', 'id': v.task_id(value['id'])}


def collection_request(kind, id, include_notes=False):
    if kind not in ('project', 'area'):
        v.invalid('Details require a project or area kind.')
    return {'kind': kind, 'id': v.task_id(id),
            'include_notes': v.boolean(include_notes, 'include_notes')}


def parent_record(value):
    try:
        if type(value) is not dict or set(value) != {'project_id', 'area_id'}:
            raise ValueError()
        for id in value.values():
            if id is not None:
                v.task_id(id)
        if value['project_id'] is not None and value['area_id'] is not None:
            raise ValueError()
        return value
    except (ValueError, TypeError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Things returned invalid direct parent context.') from None


def collection_record(response, request):
    try:
        row = response['collection']
        kind = request['kind']
        notes = kind == 'project' and request['include_notes']
        expected = {'kind', 'id', 'name', 'tags'}
        if kind == 'project':
            expected |= {'status', 'area_id', 'deadline'}
        if notes:
            expected.add('notes')
        if type(row) is not dict or set(row) != expected:
            raise ValueError()
        if row['kind'] != kind or row['id'] != request['id']:
            raise ValueError()
        v.task_id(row['id'])
        v.text(row['name'], 'name', 500)
        tags = row['tags']
        if type(tags) is not list or len(tags) > 100:
            raise ValueError()
        for tag in tags:
            v.text(tag, 'tag', 500)
        if kind == 'project':
            if row['status'] not in ('open', 'completed', 'canceled'):
                raise ValueError()
            if row['area_id'] is not None:
                v.task_id(row['area_id'])
            if row['deadline'] is not None:
                v.iso_date(row['deadline'])
        if notes:
            v.text(row['notes'], 'notes', 20000)
        if len(json.dumps(row, ensure_ascii=True).encode('utf-8')) > DETAIL_BYTES:
            raise BridgeError('PROPERTY_LIMIT', 'Collection details exceed the response budget.')
    except (ValueError, TypeError, KeyError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Things returned invalid or oversized collection details.') from None
    availability = {'notes': 'available' if notes else 'not_requested' if kind == 'project' else 'unsupported'}
    if kind == 'area':
        availability.update(status='unsupported', deadline='unsupported', area_id='unsupported')
    return {**row, 'field_availability': availability,
            'membership': 'application_projects' if kind == 'project' else 'application_areas',
            'tags_semantics': 'observed_applescript_collection_direct_inherited_unestablished',
            'consistency': 'sequential_non_atomic'}
