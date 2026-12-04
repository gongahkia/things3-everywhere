"""Preview-only scheduling contract and pure evidence comparison; no Start reader or dispatch."""
from dataclasses import dataclass, field
from datetime import date
import json

from . import validation as v
from .adapter import ThingsAppleScriptAdapter
from .errors import BridgeError
from .model import Task
from .scheduling import activation_value
from .url_creation import CallbackResult


def scheduling_preview(fields, destination, resolved, preview, blockers):
    preview['execution_blockers'].extend(blockers)
    if destination is not None and destination['kind'] == 'builtin':
        preview['execution_blockers'].append('INBOX_WHEN_CONFLICT')
    preview.update(
        destination=resolved if destination is not None else {'kind': 'unfiled', 'id': None},
        creation_backend='things_url',
        backend_limits={'notes_characters': 10000},
        normalized_request={'fields': fields, 'destination': destination},
        default_properties={'notes': '', 'tags': [], 'deadline': None, 'status': 'open'},
        scheduling={'requested_when': fields['when'], 'verification': 'unavailable',
                    'required_evidence': 'exact_id_supported_start_and_start_date',
                    'activation_is_authoritative': False},
        semantics='Preview only. when requests Things Start/When; deadline and organizational destination are separate. '
                  'Omitted destination supplies no list-id and does not promise Inbox membership. '
                  'No scheduled execution, fallback or post-creation rescheduling is available.')
    preview['default_properties'] = {k: val for k, val in preview['default_properties'].items() if k not in fields}
    return preview


@dataclass(frozen=True)
class ExpectedScheduledCreation:
    fields_json: str = field(repr=False)
    destination_json: str = field(repr=False)
    start_date: str
    local_day: str

    @classmethod
    def from_request(cls, fields, destination=None, *, local_day):
        if type(local_day) is not date:
            v.invalid('An explicit local calendar day is required for scheduling expectations.')
        normalized = v.destination(destination)
        fields = v.creation_fields(fields, normalized)
        if 'when' not in fields:
            v.invalid('Scheduled expectations require an explicitly supplied when.')
        start = local_day.isoformat() if fields['when'] == 'today' else fields['when']
        return cls(json.dumps(fields), json.dumps(destination), start, local_day.isoformat())

    @property
    def contents(self):
        return {'notes': '', 'tags': [], 'status': 'open',
                **{k: val for k, val in json.loads(self.fields_json).items() if k not in ('when', 'deadline')}}


@dataclass(frozen=True)
class StartObservation:
    """Input seam for a future exact-ID supported reader; currently synthetic only."""
    id: str = field(repr=False)
    start: str
    start_date: str | None
    evening: bool
    reminder_date: str | None = field(repr=False)

    def __post_init__(self):
        v.task_id(self.id)
        if self.start not in ('On Date', 'Anytime', 'Someday'):
            v.invalid('Unsupported Start observation.')
        if self.start == 'On Date':
            v.iso_date(self.start_date, 'Start Date')
        elif self.start_date is not None:
            v.invalid('Start Date conflicts with the Start observation.')
        v.boolean(self.evening, 'Evening')
        if self.reminder_date is not None:
            activation_value(self.reminder_date)


def assess_scheduled_creation(expected, callback, *, task=None, kind=None, placement=None,
                              start=None, today=None, upcoming=None, activation=None,
                              observed_local_day=None):
    """Compare independent dimensions. Raw activation/membership cannot verify Start.

    No live caller supplies StartObservation: this pure seam does not enable execution.
    IDs and contents stay out of this diagnostic result; the callback retains recovery ID.
    """
    states = dict.fromkeys(('creation_identity', 'contents', 'organizational_destination', 'requested_start', 'deadline'), 'unknown')
    result = {'outcome': 'unknown', 'dimensions': states, 'retry_safe': False,
              'activation_observation': activation if activation is not None else {'activation_date_state': 'not_requested'},
              'conflicting_observations': []}
    if activation is not None:
        if type(activation) is not dict or activation_value(activation.get('activation_date')) != activation:
            v.invalid('Invalid activation observation.')
    for value in (today, upcoming):
        if value is not None:
            v.boolean(value, 'Membership')
    if isinstance(callback, CallbackResult) and callback.outcome == 'acknowledged_unverified':
        result['outcome'] = 'accepted_unverified'
    if not isinstance(callback, CallbackResult) or callback.event != 'success' or callback.task_id is None:
        return result
    result['outcome'] = 'accepted_unverified'
    if not isinstance(task, Task):
        return result
    if task.id != callback.task_id or kind != 'to do':
        states['creation_identity'] = 'mismatch'
        return result
    states['creation_identity'] = 'verified'
    states['contents'] = 'unknown' if task.notes is None else 'verified' if all(
        set(task.tags) == set(val) if key == 'tags' else getattr(task, key) == val
        for key, val in expected.contents.items()) else 'mismatch'
    fields = json.loads(expected.fields_json)
    states['deadline'] = 'verified' if task.deadline == fields.get('deadline') else 'mismatch'
    destination = json.loads(expected.destination_json)
    if placement is not None:
        try:
            if destination is None:
                if not {'project_id', 'area_id'} <= placement.keys():
                    raise BridgeError('INVALID_RESPONSE', 'Unfiled parent observation is unavailable.')
                if placement['project_id'] is not None or placement['area_id'] is not None:
                    raise BridgeError('PLACEMENT_UNVERIFIED', 'Unexpected organizational parent.')
            else:
                ThingsAppleScriptAdapter.verify_creation_placement(destination, placement)
            states['organizational_destination'] = 'verified'
        except (BridgeError, TypeError, AttributeError) as error:
            states['organizational_destination'] = 'mismatch' if isinstance(error, BridgeError) and error.code == 'PLACEMENT_UNVERIFIED' else 'unknown'
    if isinstance(start, StartObservation):
        if start.id != callback.task_id:
            states['requested_start'] = 'mismatch'
        elif fields['when'] == 'today' and observed_local_day != expected.local_day:
            states['requested_start'] = 'unknown'
        else:
            states['requested_start'] = 'verified' if (start.start == 'On Date'
                and start.start_date == expected.start_date and not start.evening
                and start.reminder_date is None) else 'mismatch'
        # disagreement is not resolved by choosing a convenient public observation.
        if states['requested_start'] == 'verified':
            if today is False and observed_local_day is not None and expected.start_date <= observed_local_day:
                result['conflicting_observations'].append('today')
            if upcoming is False and observed_local_day is not None and expected.start_date > observed_local_day:
                result['conflicting_observations'].append('upcoming')
            if activation is not None and activation['activation_date'] is not None and activation['activation_date'][:10] != expected.start_date:
                result['conflicting_observations'].append('activation_date')
            if result['conflicting_observations']:
                states['requested_start'] = 'unknown'
    if all(value == 'verified' for value in states.values()):
        result['outcome'] = 'verified'
    return result
