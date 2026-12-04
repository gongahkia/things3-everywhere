"""Portable observations. Parsing validates claims without establishing their authority."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
import re
from types import MappingProxyType
from typing import Literal, get_args

from . import validation as v


EntityKind = Literal["task", "project", "area", "heading", "tag"]
KINDS = get_args(EntityKind)
STATUSES = ("open", "completed", "canceled")
RECURRENCE_ROLES = ("non_repeating", "repeating_template", "recurring_occurrence")
RECURRENCE_MODES = ("fixed_calendar", "after_completion")
PRODUCER_KINDS = ("applescript", "sqlite", "shortcuts", "synthetic")
SHORTCUTS_LIMIT = 500


def _identifier(value, field):
    # Source IDs are opaque. Executable native requests still use their own ID grammar.
    return v.text(value, field, 128, nonempty=True)


def _choice(value, choices, field):
    if type(value) is not str or value not in choices:
        v.invalid(f"Invalid observation {field}.")
    return value


def _object(value, required, optional=()):
    if (type(value) is not dict or not set(required) <= value.keys()
            or value.keys() - set(required) - set(optional)):
        v.invalid("Observation object has missing or unexpected keys.")
    return value


def _integer(value, field, minimum):
    if type(value) is not int or value < minimum:
        v.invalid(f"Observation {field} must be an integer of at least {minimum}.")
    return value


def _time(value, field):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value
    ) or value.endswith("-00:00"):
        v.invalid(f"Observation {field} requires a date-time with a known UTC offset.")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        v.invalid(f"Invalid observation {field} date-time.")


@dataclass(frozen=True)
class ObservationSource:
    library_id: str
    source_id: str
    epoch: str

    def __post_init__(self):
        _identifier(self.library_id, "library_id")
        _identifier(self.source_id, "source_id")
        _identifier(self.epoch, "epoch")


@dataclass(frozen=True)
class NativeRef:
    """A typed reference relative to an observation source and epoch."""

    kind: EntityKind
    native_id: str

    def __post_init__(self):
        _choice(self.kind, KINDS, "entity kind")
        _identifier(self.native_id, "native_id")


@dataclass(frozen=True)
class SourceEntityID:
    source: ObservationSource
    ref: NativeRef


@dataclass(frozen=True)
class LogicalEntityID:
    library_id: str
    kind: EntityKind
    entity_id: str

    def __post_init__(self):
        _identifier(self.library_id, "library_id")
        _choice(self.kind, KINDS, "entity kind")
        _identifier(self.entity_id, "entity_id")


@dataclass(frozen=True)
class VerifiedAlias:
    """Internally asserted mapping. Construct only after external identity verification."""

    local: SourceEntityID
    logical: LogicalEntityID
    evidence_id: str

    def __post_init__(self):
        _identifier(self.evidence_id, "identity evidence_id")
        if self.local.source.library_id != self.logical.library_id or self.local.ref.kind != self.logical.kind:
            v.invalid("An identity mapping must preserve library and entity kind.")


FieldValue = str | datetime | NativeRef | tuple[str, ...] | None


@dataclass(frozen=True)
class FieldObservation:
    state: Literal["observed", "unavailable", "not_requested"]
    value: FieldValue = None
    reason: str | None = None

    def __post_init__(self):
        _choice(self.state, ("observed", "unavailable", "not_requested"), "field state")
        if self.state != "observed" and self.value is not None:
            v.invalid("Only observed fields can carry values.")
        if self.reason is not None:
            if self.state != "unavailable":
                v.invalid("Only unavailable fields can carry an availability reason.")
            _identifier(self.reason, "availability reason")

    def to_payload(self):
        result = {"state": self.state}
        if self.state == "observed":
            value = self.value
            if isinstance(value, NativeRef):
                value = {"kind": value.kind, "native_id": value.native_id}
            elif isinstance(value, datetime):
                value = value.isoformat()
            elif isinstance(value, tuple):
                value = list(value)
            result["value"] = value
        if self.reason is not None:
            result["reason"] = self.reason
        return result


NOT_REQUESTED = FieldObservation("not_requested")


@dataclass(frozen=True)
class ObservedEntity:
    ref: NativeRef
    fields: Mapping[str, FieldObservation]

    def field(self, name: str) -> FieldObservation:
        return self.fields.get(name, NOT_REQUESTED)


@dataclass(frozen=True)
class ObservationScope:
    kind: EntityKind | None
    status: str | None
    requested_limit: int | None
    returned_count: int
    coverage: Literal["complete", "incomplete", "failed"]
    reason: str | None
    native_id: str | None = None

    def to_payload(self):
        result = {"kind": self.kind, "filters": {"status": self.status} if self.status else {},
                  "returned_count": self.returned_count, "coverage": self.coverage}
        if self.native_id is not None:
            result["filters"]["native_id"] = self.native_id
        if self.requested_limit is not None:
            result["requested_limit"] = self.requested_limit
        if self.reason is not None:
            result["reason"] = self.reason
        return result


@dataclass(frozen=True)
class ObservationBatch:
    source: ObservationSource
    generation: int
    scope: ObservationScope
    entities: tuple[ObservedEntity, ...]
    observed_at: datetime | None = None
    producer_kind: str | None = None
    schema: str | None = None

    def identity(self, ref: NativeRef) -> SourceEntityID:
        return SourceEntityID(self.source, ref)

    def to_payload(self):
        result = {"version": 1, "library_id": self.source.library_id, "source_id": self.source.source_id,
                  "epoch": self.source.epoch, "generation": self.generation, "scope": self.scope.to_payload(),
                  "entities": [{"kind": entity.ref.kind, "native_id": entity.ref.native_id,
                                "fields": {key: field.to_payload() for key, field in entity.fields.items()}}
                               for entity in self.entities]}
        if self.observed_at is not None:
            result["observed_at"] = self.observed_at.isoformat()
        if self.producer_kind is not None:
            result["producer_kind"] = self.producer_kind
        if self.schema is not None:
            result["schema"] = self.schema
        return result


def _scope(raw, producer_kind):
    raw = _object(raw, ("kind", "filters", "returned_count", "coverage"), ("reason", "requested_limit"))
    filters = _object(raw["filters"], (), ("status", "native_id"))
    kind = _choice(raw["kind"], KINDS, "scope kind") if raw["kind"] is not None else None
    status = _choice(filters["status"], STATUSES, "status filter") if "status" in filters else None
    native_id = _identifier(filters["native_id"], "scope native_id") if "native_id" in filters else None
    if status is not None and kind in ("area", "tag"):
        v.invalid("This entity kind has no status filter.")
    coverage = _choice(raw["coverage"], ("complete", "incomplete", "failed"), "coverage")
    count = _integer(raw["returned_count"], "returned_count", 0)
    if native_id is not None and (kind is None or count > 1):
        v.invalid("An exact native ID scope requires a kind and at most one entity.")
    limit = _integer(raw["requested_limit"], "requested_limit", 1) if "requested_limit" in raw else None
    reason = _identifier(raw["reason"], "coverage reason") if "reason" in raw else None
    if producer_kind == "shortcuts" and (limit is None or limit > SHORTCUTS_LIMIT):
        v.invalid("Shortcuts observations require a declared limit of at most 500.")
    if limit is not None and (count > limit or (count == limit and coverage == "complete")):
        v.invalid("A capped observation cannot claim complete coverage.")
    if (coverage == "complete") != (reason is None) or (coverage == "failed" and count):
        v.invalid("Coverage disagrees with the reason or returned count.")
    return ObservationScope(kind, status, limit, count, coverage, reason, native_id)


# These are observation semantics, without mutation field limits or creation defaults.
_TEXT_FIELDS = {"title", "notes"}
_LIST_FIELDS = {"tags", "checklist"}
_REF_FIELDS = {"parent", "project", "template"}
_PARENT_KINDS = {"task": ("area", "project", "heading"), "project": ("area",), "heading": ("project",)}
_CHOICE_FIELDS = {"status": STATUSES, "recurrence_role": RECURRENCE_ROLES, "recurrence_mode": RECURRENCE_MODES}
_FIELDS = _TEXT_FIELDS | _LIST_FIELDS | _REF_FIELDS | _CHOICE_FIELDS.keys() | {"deadline", "native_modified_at"}
_FIELD_KINDS = {
    "parent": tuple(_PARENT_KINDS), "project": ("task",), "template": ("task", "project"),
    "recurrence_role": ("task", "project"), "recurrence_mode": ("task", "project"),
    "status": ("task", "project", "heading"), "checklist": ("task",),
    "deadline": ("task", "project"), "native_modified_at": ("task", "project", "heading"),
}


def _field_value(name, raw, ref):
    if raw is None:
        if name not in _REF_FIELDS and name not in ("deadline", "native_modified_at", "recurrence_mode"):
            v.invalid("This observation field cannot be null.")
        return None
    if name in _TEXT_FIELDS:
        return v.text(raw, name, 100_000)
    if name in _LIST_FIELDS:
        if type(raw) is not list:
            v.invalid("Observed tags and checklist lines must be arrays of text.")
        return tuple(v.text(item, name, 100_000) for item in raw)
    if name in _REF_FIELDS:
        relation = NativeRef(**_object(raw, ("kind", "native_id")))
        allowed = {"parent": _PARENT_KINDS.get(ref.kind), "project": ("project",), "template": (ref.kind,)}
        if relation.kind not in allowed[name] or relation == ref:
            v.invalid("Observation relationship has an incompatible kind or refers to itself.")
        return relation
    if name == "deadline":
        return v.iso_date(raw)
    if name == "native_modified_at":
        return _time(raw, name)
    return _choice(raw, _CHOICE_FIELDS[name], name)


def _field(name, raw, ref):
    if name not in _FIELDS or ref.kind not in _FIELD_KINDS.get(name, KINDS):
        v.invalid("Unsupported observation field for this entity kind.")
    raw = _object(raw, ("state",), ("value", "reason"))
    state = _choice(raw["state"], ("observed", "unavailable", "not_requested"), "field state")
    if (state == "observed") != ("value" in raw) or ("reason" in raw and state != "unavailable"):
        v.invalid("Field value or reason disagrees with its observation state.")
    reason = _identifier(raw["reason"], "availability reason") if "reason" in raw else None
    value = _field_value(name, raw["value"], ref) if state == "observed" else None
    return FieldObservation(state, value, reason)


def _entities(raw, scope):
    if type(raw) is not list or len(raw) != scope.returned_count:
        v.invalid("Observation entities must be an array matching returned_count.")
    seen = set()
    for item in raw:
        item = _object(item, ("kind", "native_id", "fields"))
        ref = NativeRef(item["kind"], item["native_id"])
        if ref in seen:
            v.invalid("Duplicate typed entity identity in observation batch.")
        seen.add(ref)
        if scope.kind is not None and ref.kind != scope.kind:
            v.invalid("Entity kind is outside the declared scope.")
        if scope.native_id is not None and ref.native_id != scope.native_id:
            v.invalid("Entity ID is outside the declared scope.")
        if type(item["fields"]) is not dict:
            v.invalid("Entity fields must be an object.")
        fields = {name: _field(name, value, ref) for name, value in item["fields"].items()}
        entity = ObservedEntity(ref, MappingProxyType(fields))
        if scope.status is not None and entity.field("status") != FieldObservation("observed", scope.status):
            v.invalid("Entity status does not establish membership in the declared scope.")
        yield entity


def parse_observation(payload, *, library_id=None) -> ObservationBatch:
    """Parse a v1 JSON object. An externally provided library must match any body claim."""
    raw = _object(payload, ("version", "source_id", "epoch", "generation", "scope", "entities"),
                  ("library_id", "observed_at", "producer_kind", "schema"))
    if type(raw["version"]) is not int or raw["version"] != 1:
        v.invalid("Unsupported observation contract version.")
    claimed_library = raw.get("library_id", library_id)
    if library_id is not None and claimed_library != library_id:
        v.invalid("Observation library disagrees with its supplied context.")
    source = ObservationSource(claimed_library, raw["source_id"], raw["epoch"])
    generation = _integer(raw["generation"], "generation", 1)
    kind = _choice(raw["producer_kind"], PRODUCER_KINDS, "producer_kind") if "producer_kind" in raw else None
    observed_at = _time(raw["observed_at"], "observed_at") if "observed_at" in raw else None
    schema = _identifier(raw["schema"], "schema") if "schema" in raw else None
    scope = _scope(raw["scope"], kind)
    return ObservationBatch(source, generation, scope, tuple(_entities(raw["entities"], scope)),
                            observed_at, kind, schema)
