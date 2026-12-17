"""Conservative interpretation of normalized recurrence evidence within one batch."""

from dataclasses import dataclass
from typing import Literal

from .observation import NativeRef, ObservationBatch, ObservedEntity


OwnRole = Literal["non_repeating", "repeating_template", "recurring_occurrence", "unknown"]
ProjectRole = Literal["non_repeating", "repeating_template", "recurring_occurrence", "no_project", "unknown"]


@dataclass(frozen=True)
class RecurrenceAssessment:
    own_role: OwnRole
    project_role: ProjectRole
    project: NativeRef | None = None
    heading: NativeRef | None = None
    parent_issue: str | None = None

    @property
    def repeating_project_member(self) -> bool:
        return self.project_role in ("repeating_template", "recurring_occurrence")


def _unlinked_role(entity):
    """An absent link supports a normalized role only when both were observed."""
    link = entity.field("template")
    role = entity.field("recurrence_role").value
    if link.state != "observed" or link.value is not None:
        return "unknown"
    if role == "non_repeating" and entity.field("recurrence_mode").value is not None:
        return "unknown"
    return role if role in ("non_repeating", "repeating_template") else "unknown"


def _own_role(entity, rows) -> OwnRole:
    if entity.field("recurrence_role").value != "recurring_occurrence":
        return _unlinked_role(entity)
    template = rows.get(entity.field("template").value)
    if template is None or _unlinked_role(template) != "repeating_template":
        return "unknown"
    own_mode = entity.field("recurrence_mode").value
    template_mode = template.field("recurrence_mode").value
    if own_mode is not None and template_mode is not None and own_mode != template_mode:
        return "unknown"
    return "recurring_occurrence"


def _task_context(entity, rows, own_role):
    parent = entity.field("parent")
    if parent.state != "observed":
        return RecurrenceAssessment(own_role, "unknown", parent_issue="parent_unobserved")
    target = parent.value
    heading = None
    if target and target.kind == "heading":
        heading = target
        heading_record = rows.get(heading)
        if heading_record is None:
            return RecurrenceAssessment(own_role, "unknown", heading=heading, parent_issue="heading_missing")
        heading_parent = heading_record.field("parent")
        target = heading_parent.value
        if heading_parent.state != "observed" or target is None or target.kind != "project":
            return RecurrenceAssessment(own_role, "unknown", heading=heading, parent_issue="heading_project_unresolved")
    project = target if target and target.kind == "project" else None
    reported = entity.field("project")
    if reported.state == "observed" and reported.value != project:
        return RecurrenceAssessment(own_role, "unknown", project, heading, "project_link_conflict")
    if target is not None and target not in rows:
        return RecurrenceAssessment(own_role, "unknown", project, heading, "parent_record_missing")
    if project is None:
        return RecurrenceAssessment(own_role, "no_project")
    return RecurrenceAssessment(own_role, _own_role(rows[project], rows), project, heading)


def assess_recurrence(batch: ObservationBatch, entity: NativeRef, *, supported_schema: str) -> RecurrenceAssessment:
    """Interpret normalized claims from the caller's selected evidence schema."""
    if batch.schema is None or batch.schema != supported_schema or entity.kind not in ("task", "project"):
        return RecurrenceAssessment("unknown", "unknown")
    rows = {row.ref: row for row in batch.entities}
    row: ObservedEntity | None = rows.get(entity)
    if row is None:
        return RecurrenceAssessment("unknown", "unknown")
    own_role = _own_role(row, rows)
    if entity.kind == "project":
        return RecurrenceAssessment(own_role, "no_project")
    return _task_context(row, rows, own_role)
