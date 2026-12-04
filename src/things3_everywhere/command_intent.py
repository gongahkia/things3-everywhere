"""Portable synthetic command intent and evidence without a native executor."""

from dataclasses import dataclass

from . import validation as v
from .observation import NativeRef


def identifier(value, field):
    return v.text(value, field, 128, nonempty=True)


def timestamp(value):
    if type(value) is not int or not 0 <= value < 2**63:
        v.invalid("Command times must be nonnegative integer Unix seconds.")
    return value


def ref_payload(ref):
    return {"kind": ref.kind, "native_id": ref.native_id} if ref is not None else None


@dataclass(frozen=True)
class CommandContext:
    library_id: str
    principal_id: str

    def __post_init__(self):
        identifier(self.library_id, "library_id")
        identifier(self.principal_id, "principal_id")


@dataclass(frozen=True)
class CommandIntent:
    operation: str
    changes: dict
    target: NativeRef | None
    parent: NativeRef | None
    baseline: dict

    def to_payload(self):
        if self.parent is not None and (
            not isinstance(self.parent, NativeRef) or self.parent.kind not in ("project", "area", "heading")
        ):
            v.invalid("Command parent requires an exact typed container reference or observed absence.")
        if type(self.baseline) is not dict:
            v.invalid("Command baseline must be an object.")
        if self.operation == "create_task":
            if self.target is not None or self.baseline or (self.parent is not None and self.parent.kind != "project"):
                v.invalid("Synthetic creation requires Inbox or an exact project and no task baseline.")
            changes = v.fields(self.changes, create=True)
        elif self.operation in ("update_task", "complete_task"):
            if not isinstance(self.target, NativeRef) or self.target.kind != "task":
                v.invalid("An existing-task command requires an exact task target.")
            if self.operation == "complete_task":
                if self.changes != {"status": "completed"} or self.baseline != {"status": "open"}:
                    v.invalid("Completion requires an open-status baseline and completed-status intent.")
                changes = {"status": "completed"}
            else:
                changes = v.fields(self.changes)
                if self.baseline.keys() != changes.keys():
                    v.invalid("An update baseline must cover exactly the requested fields.")
                for name, value in self.baseline.items():
                    if name != "deadline" or value is not None:
                        v.fields({name: value})
        else:
            v.invalid("Unsupported synthetic command operation.")
        return {"operation": self.operation, "target": ref_payload(self.target), "parent": ref_payload(self.parent),
                "changes": changes, "baseline": self.baseline}


@dataclass(frozen=True)
class NativeRecord:
    ref: NativeRef
    parent: NativeRef | None
    fields: dict
    recurrence: str = "unknown"

    def matches(self, values):
        return all(name in self.fields and self.fields[name] == value for name, value in values.items())


@dataclass(frozen=True)
class Preflight:
    claim_token: str
    observed_at: int
    target: NativeRecord | None = None
    destination: NativeRef | None = None
    destination_eligible: bool = False


def preflight_blocker(intent, evidence):
    """Return a before-dispatch disposition and reason when current evidence blocks dispatch."""
    if intent["operation"] == "create_task":
        if ref_payload(evidence.destination) != intent["parent"] or evidence.destination_eligible is not True:
            return "conflicted", "destination_changed_or_unverified"
        return None

    target = evidence.target
    if target is None or ref_payload(target.ref) != intent["target"]:
        return "conflicted", "target_missing_or_changed"
    if ref_payload(target.parent) != intent["parent"]:
        return "conflicted", "parent_changed"
    if target.recurrence != "none":
        return "rejected", "recurrence_unsafe"
    if target.matches(intent["changes"]):
        return "already_satisfied", "observed_postcondition"
    if not target.matches(intent["baseline"]):
        return "conflicted", "baseline_changed_or_unavailable"
    return None


@dataclass(frozen=True)
class LocalVerification:
    evidence_id: str
    observed_at: int | None  # Network evidence may carry only the server's receipt time.
    record: NativeRecord


@dataclass(frozen=True)
class ReplicaWitness:
    command_id: str
    library_id: str
    verification_id: str
    observation_id: str
    revision: int
    observed_at: int
    record: NativeRecord
    complete: bool
    conflicted: bool
