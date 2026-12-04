"""Exact native tag evidence for bounded observed-name matching, never provenance."""
from hashlib import sha256
import json

from .errors import BridgeError
from .tag_creation import preflight_record, tag_record
from .workspace import checked_rows

FILTER_NAMES = ('status', 'deadline_from', 'deadline_through', 'completed_from', 'completed_before',
                'canceled_from', 'canceled_before', 'project_id', 'direct_area_id')
RESULT_BYTES = 4_000_000


def checked_observation(response, id):
    tag = tag_record(response, id)
    rows = checked_rows(response, 'tag')
    preflight = preflight_record(response)
    selected = [row for row in rows if row['id'] == id]
    public = {key: tag[key] for key in ('kind', 'id', 'name', 'parent_tag_id')}
    if (selected != [public] or preflight['scanned_count'] != len(rows)
            or preflight['exact_name_matches'] != sum(row['name'] == tag['name'] for row in rows)):
        raise BridgeError('INVALID_RESPONSE', 'Tag identity and complete collection observations conflict.')
    if preflight['exact_name_matches'] != 1 or preflight['ambiguous_name_matches']:
        raise BridgeError('TAG_NAME_AMBIGUOUS', 'Observed names cannot uniquely identify the selected tag; no usage count returned.')
    return {'tag': tag, 'hierarchy_digest': sha256(json.dumps(rows, sort_keys=True, ensure_ascii=True).encode()).hexdigest()}
