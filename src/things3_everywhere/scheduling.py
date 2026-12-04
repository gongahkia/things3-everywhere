"""Observed public activation property; no Start-date inference or mutation."""
from datetime import datetime
import re

from .errors import BridgeError


def activation_value(value):
    if value is not None:
        if (type(value) is not str or not re.fullmatch(
                r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-](?:[01][0-9]|2[0-3]):[0-5][0-9]', value)):
            raise BridgeError('INVALID_RESPONSE', 'Things returned an invalid activation-date observation.')
        try:
            # retain the observed local time and offset, without UTC/date-only conversion.
            datetime.fromisoformat(value)
        except ValueError:
            raise BridgeError('INVALID_RESPONSE', 'Things returned an invalid activation-date observation.') from None
    return {'activation_date': value, 'activation_date_state': 'available' if value is not None else 'missing'}
