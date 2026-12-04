"""Read-only per-task planning. No current public native recurrence classifier."""

from collections import Counter
from dataclasses import asdict, dataclass
import json

from . import validation as v
from .errors import BridgeError
from .workspace import SCAN_CAP, MAX_BYTES


CATEGORIES = ('non_repeating', 'repeating_template', 'recurring_occurrence',
              'repeating_project_member', 'unknown')


@dataclass(frozen=True)
class Evidence:
    """Internal observer result, never a caller-supplied eligibility assertion."""
    id: str
    classification: str
    source: str
    availability: str
    parent_id: str | None


def native_evidence(id, parent_id):
    # absence of a supported property proves unavailability, not non-recurrence.
    return Evidence(id, 'unknown', 'public_applescript_recurrence_unavailable',
                    'unavailable', parent_id)


def checked_evidence(evidence, id, parent_id):
    if (not isinstance(evidence, Evidence) or evidence.id != id
            or evidence.parent_id != parent_id or evidence.classification not in CATEGORIES
            or evidence.availability not in ('verified', 'unavailable')
            or not evidence.source or (evidence.availability != 'verified'
                                       and evidence.classification != 'unknown')):
        raise BridgeError('INVALID_RESPONSE', 'Recurrence evidence does not match the exact observed identity.')
    return evidence


def classify(row, task_evidence, parent_evidence):
    id, parent = v.task_id(row['id']), v.task_id(row['project_id'])
    task = checked_evidence(task_evidence, id, parent)
    if not isinstance(parent_evidence, Evidence):
        raise BridgeError('INVALID_RESPONSE', 'Project recurrence evidence is unavailable or malformed.')
    checked_evidence(parent_evidence, parent, parent_evidence.parent_id)
    if parent_evidence.classification in ('repeating_template', 'recurring_occurrence', 'repeating_project_member'):
        category = 'repeating_project_member'
    elif task.classification != 'non_repeating':
        category = task.classification
    elif parent_evidence.classification != 'non_repeating':
        category = 'unknown'
    else:
        category = 'non_repeating'
    return {'classification': category,
            'availability': 'unavailable' if category == 'unknown' else 'verified',
            'task_evidence': asdict(task), 'parent_evidence': asdict(parent_evidence),
            'eligible': category == 'non_repeating'}


def plan_item(row, task_evidence, parent_evidence, destination, *, structure='unknown', source_status='open'):
    """Planning only; even synthetic positive evidence confers no write permission."""
    if row.get('kind') != 'task':
        raise BridgeError('ITEM_KIND_UNSUPPORTED', 'Migration requires verified ordinary task identity.')
    recurrence = classify(row, task_evidence, parent_evidence)
    blockers = []
    if not recurrence['eligible']:
        blockers.append('RECURRENCE_UNSAFE')
    if row.get('status') != 'open':
        blockers.append('TASK_STATUS_UNSUPPORTED')
    if source_status != 'open':
        blockers.append('SOURCE_PROJECT_STATUS_UNSUPPORTED')
    if structure != 'verified_flat':
        blockers.append('STRUCTURE_UNVERIFIED' if structure == 'unknown' else 'STRUCTURE_UNSUPPORTED')
    if destination['id'] is None:
        blockers.append('DESTINATION_UNRESOLVED')
    category = ('repeating' if recurrence['classification'].startswith(('repeating_', 'recurring_'))
                else 'unknown' if not recurrence['eligible']
                else 'other_unsupported' if blockers else 'eligible')
    return {'original_task_id': row['id'], 'supported_identity': 'active_ordinary_task',
            'original_parent': {'kind': 'project', 'id': row['project_id']},
            'recurrence': recurrence, 'structure': structure,
            'structural_limitations': ([] if structure == 'verified_flat' else
                ['headings_unobservable', 'checklists_unobservable', 'ordering_unverified',
                 'UI_Start_When_and_reminders_unverified']),
            'proposed_destination': dict(destination), 'selection_status': 'skipped' if blockers else 'eligible',
            'count_category': category, 'blocking_reasons': blockers,
            'automatic_movement_permitted': False, 'movement_blocker': 'PREVIEW_ONLY'}


def summary(items):
    counts = Counter(item['count_category'] for item in items)
    return {'total_discovered': len(items),
            **{key: counts[key] for key in ('eligible', 'repeating', 'unknown', 'other_unsupported')}}


def preview(adapter, source_project_id, destination_area_id=None):
    source_id = v.task_id(source_project_id)
    destination_id = v.task_id(destination_area_id) if destination_area_id is not None else None
    source = adapter.get_collection('project', source_id, include_notes=False)
    destination = (adapter.get_collection('area', destination_id, include_notes=False)
                   if destination_id is not None else None)
    if (source.get('kind') != 'project' or source.get('id') != source_id
            or (destination is not None and (destination.get('kind') != 'area' or destination.get('id') != destination_id))):
        raise BridgeError('IDENTITY_CONFLICT', 'Collection identity differs from the exact typed request.')
    target = {'kind': 'area', 'id': destination_id,
              'availability': 'verified_existing' if destination else 'exact_id_not_supplied'}
    request = {'operation': 'tasks', 'scope': {'kind': 'project', 'id': source_id}}
    coverage = {'scan_cap': SCAN_CAP, 'notes_state': 'not_requested',
                'supported_scope': 'active_typed_project_children_all_observed_statuses',
                'supported_scope_complete': False, 'complete_migration_inventory': False,
                'excluded_or_unobservable': ['logged_only_children', 'Trash', 'headings', 'checklists',
                                             'unexposed_repeating_objects', 'UI_Start_When_and_reminders'],
                'consistency': 'bounded_non_atomic_matching_observations'}
    project_evidence = native_evidence(source_id, source.get('area_id'))
    result = {'outcome': 'preview', 'contract': 'migration_preview38a.0', 'mutated': False,
              'authorization_granted': False, 'automatic_movement_permitted': False,
              'source': {'kind': 'project', 'id': source_id, 'status': source['status'],
                         'recurrence': asdict(project_evidence)},
              'destination': target, 'coverage': coverage, 'counts': None, 'tasks': []}
    try:
        rows = adapter.workspace_scan(request)
        if len(rows) > SCAN_CAP:
            raise BridgeError('SNAPSHOT_LIMIT', 'Scope exceeds the native candidate cap.')
    except BridgeError as error:
        if error.code != 'SNAPSHOT_LIMIT':
            raise
        result.update(outcome='incomplete', blocking_reasons=['SNAPSHOT_LIMIT'])
        return result
    try:
        ids = [v.task_id(row['id']) for row in rows]
    except (KeyError, TypeError, BridgeError):
        raise BridgeError('INVALID_RESPONSE', 'Migration scope has missing or invalid task identities.') from None
    if len(set(ids)) != len(ids):
        raise BridgeError('IDENTITY_CONFLICT', 'Migration scope has ambiguous task identities.')
    if any(row.get('project_id') != source_id for row in rows):
        raise BridgeError('IDENTITY_CONFLICT', 'Task direct parent differs from the selected project.')
    items = [plan_item(row, native_evidence(row['id'], source_id), project_evidence, target,
                       source_status=source['status'])
             for row in sorted(rows, key=lambda row: row['id'])]
    if (adapter.workspace_scan(request) != rows
            or adapter.get_collection('project', source_id, include_notes=False) != source
            or (destination_id is not None
                and adapter.get_collection('area', destination_id, include_notes=False) != destination)):
        raise BridgeError('COLLECTION_CHANGED', 'Migration scope changed during observations; no partial preview returned.')
    coverage['supported_scope_complete'] = True
    result.update(tasks=items, counts=summary(items))
    if len(json.dumps(result, ensure_ascii=True).encode()) > MAX_BYTES:
        raise BridgeError('SNAPSHOT_LIMIT', 'Migration response exceeds the existing response budget.')
    return result
