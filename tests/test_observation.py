"""Handcrafted observation contracts with no Things or platform dependencies."""

from copy import deepcopy
from dataclasses import replace
import json
import unittest

from things3_everywhere.errors import BridgeError
from things3_everywhere.observation import LogicalEntityID, NativeRef, VerifiedAlias, parse_observation
from things3_everywhere.recurrence_evidence import assess_recurrence


PHONE = {
    "version": 1,
    "source_id": "fixture-iphone",
    "epoch": "fixture-epoch-1",
    "generation": 1,
    "scope": {"kind": "task", "filters": {"status": "open"}, "requested_limit": 500,
              "returned_count": 1, "coverage": "incomplete", "reason": "unverified_filtered_query"},
    "entities": [{"kind": "task", "native_id": "synthetic-task-001",
                  "fields": {"title": {"state": "observed", "value": "Synthetic observation"},
                             "status": {"state": "observed", "value": "open"}}}],
}
LIBRARY = "fixture-library"
SCHEMA = "synthetic-structure-v1"
KEY = NativeRef("task", "synthetic-task-001")


def observed(value):
    return {"state": "observed", "value": value}


def ref(kind, native_id):
    return {"kind": kind, "native_id": native_id}


def row(kind, native_id, **fields):
    return {**ref(kind, native_id), "fields": {name: observed(value) for name, value in fields.items()}}


def structured(*entities):
    return {
        "version": 1, "library_id": LIBRARY, "source_id": "fixture-mac", "epoch": "mac-epoch-1",
        "generation": 2, "producer_kind": "synthetic", "schema": SCHEMA,
        "observed_at": "2031-02-03T12:00:00+08:00",
        "scope": {"kind": None, "filters": {}, "returned_count": len(entities),
                  "coverage": "incomplete", "reason": "exact_fixture_sample"},
        "entities": list(entities),
    }


class ObservationTests(unittest.TestCase):
    def test_documented_phone_payload_accepts_context_and_preserves_omissions(self):
        batch = parse_observation(PHONE, library_id=LIBRARY)
        self.assertEqual(batch.source.library_id, LIBRARY)
        self.assertEqual(batch.scope.coverage, "incomplete")
        self.assertIsNone(batch.observed_at)
        self.assertIsNone(batch.schema)
        self.assertEqual(batch.entities[0].ref, KEY)
        self.assertEqual(batch.entities[0].field("status").value, "open")
        for field in ("deadline", "checklist", "recurrence_role", "template", "parent"):
            self.assertEqual(batch.entities[0].field(field).state, "not_requested")
            self.assertNotIn(field, batch.to_payload()["entities"][0]["fields"])
        self.assertEqual(batch, parse_observation(json.loads(json.dumps(batch.to_payload()))))

    def test_availability_preserves_null_empty_list_unavailable_and_unrequested(self):
        raw = row("task", KEY.native_id, deadline=None, checklist=[], notes="")
        raw["fields"].update(parent={"state": "unavailable", "reason": "unsupported"},
                             tags={"state": "not_requested"})
        batch = parse_observation(structured(raw))
        entity = batch.entities[0]
        self.assertEqual((entity.field("deadline").state, entity.field("deadline").value), ("observed", None))
        self.assertEqual((entity.field("checklist").state, entity.field("checklist").value), ("observed", ()))
        self.assertEqual(entity.field("notes").value, "")
        self.assertEqual(entity.field("parent").reason, "unsupported")
        self.assertEqual(entity.field("tags").state, "not_requested")
        self.assertEqual(entity.field("template").state, "not_requested")
        self.assertEqual(batch.to_payload()["entities"], [raw])
        with self.assertRaises(TypeError):
            entity.fields["deadline"] = entity.field("tags")

    def test_source_epochs_and_kinds_are_distinct_until_explicit_mapping(self):
        phone = parse_observation(PHONE, library_id=LIBRARY)
        mac = parse_observation(structured(row("task", KEY.native_id), row("tag", KEY.native_id)))
        self.assertNotEqual(phone.identity(KEY), mac.identity(KEY))
        self.assertNotEqual(mac.identity(KEY), mac.identity(NativeRef("tag", KEY.native_id)))
        self.assertNotEqual(mac.identity(KEY), replace(mac, source=replace(mac.source, epoch="after-reset")).identity(KEY))
        logical = LogicalEntityID(LIBRARY, "task", "replica-1")
        self.assertNotEqual(mac.identity(KEY), logical)
        self.assertEqual(VerifiedAlias(mac.identity(KEY), logical, "control-1").logical,
                         VerifiedAlias(phone.identity(KEY), logical, "control-1").logical)
        for wrong in (LogicalEntityID("other-library", "task", "replica-1"),
                      LogicalEntityID(LIBRARY, "tag", "replica-1")):
            with self.assertRaises(BridgeError):
                VerifiedAlias(mac.identity(KEY), wrong, "control-1")

    def test_duplicate_typed_entity_is_invalid_even_if_contents_match(self):
        for title in ("first", "different"):
            with self.subTest(title=title), self.assertRaisesRegex(BridgeError, "Duplicate"):
                parse_observation(structured(row("task", KEY.native_id, title="first"),
                                             row("task", KEY.native_id, title=title)))

    def test_equal_times_preserve_unequal_contents_without_ordering(self):
        raw = structured(row("task", KEY.native_id, title="first", native_modified_at="2031-02-02T01:02:03Z"))
        other = deepcopy(raw)
        other["source_id"] = "separate-mac"
        other["entities"][0]["fields"]["title"]["value"] = "different"
        first, second = parse_observation(raw), parse_observation(other)
        modified = first.entities[0].field("native_modified_at")
        self.assertEqual(modified, second.entities[0].field("native_modified_at"))
        self.assertEqual(first.observed_at, second.observed_at)
        self.assertNotEqual(modified.value, first.observed_at)
        self.assertNotEqual(first.entities[0].field("title"), second.entities[0].field("title"))
        self.assertNotIn("received_at", first.to_payload())

    def test_capped_shortcut_and_failed_empty_batches_are_incomplete(self):
        raw = deepcopy(PHONE)
        raw.update(library_id=LIBRARY, producer_kind="shortcuts")
        raw["scope"]["returned_count"] = 500
        raw["entities"] *= 500
        raw["entities"] = [{**entity, "native_id": f"task-{i}"} for i, entity in enumerate(raw["entities"])]
        self.assertEqual(parse_observation(raw).scope.coverage, "incomplete")
        raw["scope"]["coverage"] = "complete"
        del raw["scope"]["reason"]
        with self.assertRaisesRegex(BridgeError, "capped"):
            parse_observation(raw)
        raw["scope"].update(returned_count=0, coverage="failed", reason="read_failed")
        raw["entities"] = []
        self.assertEqual(parse_observation(raw).scope.coverage, "failed")
        raw["scope"]["requested_limit"] = 501
        with self.assertRaisesRegex(BridgeError, "500"):
            parse_observation(raw)
        complete = structured()
        complete["scope"].update(kind="task", filters={"status": "open"}, coverage="complete")
        del complete["scope"]["reason"]
        self.assertEqual(parse_observation(complete).scope.status, "open")

    def test_malformed_envelopes_rejected(self):
        variants = (
            {"version": 2}, {"version": True}, {"version": "1"}, {"generation": False},
            {"generation": 0}, {"source_id": ""}, {"epoch": []}, {"library_id": "wrong"},
            {"observed_at": "2031-02-03"}, {"observed_at": "2031-02-03T12:30:00-00:00"},
            {"observed_at": "2031-02-03T12:30:00+00:99"},
            {"received_at": "2031-02-03T12:30:00Z"}, {"producer_kind": "other"},
            {"scope": {**PHONE["scope"], "kind": []}}, {"scope": {**PHONE["scope"], "kind": "project"}},
            {"scope": {**PHONE["scope"], "filters": {"status": "canceled"}}},
            {"scope": {**PHONE["scope"], "returned_count": 0}},
            {"scope": {**PHONE["scope"], "coverage": "failed"}},
            {"entities": "not an array"}, {"entities": [row("unknown", "a")]},
        )
        for update in variants:
            with self.subTest(update=update), self.assertRaises(BridgeError) as caught:
                parse_observation({**PHONE, **update}, library_id=LIBRARY)
            self.assertEqual(caught.exception.code, "INVALID_INPUT")
        with self.assertRaises(BridgeError):
            parse_observation(PHONE)

    def test_malformed_fields_and_relationships_rejected(self):
        variants = (
            ("deadline", {"state": "observed"}), ("deadline", observed("2031-02-29")),
            ("deadline", {"state": "not_requested", "value": None}),
            ("deadline", {"state": "unavailable", "value": None}),
            ("title", observed(None)), ("status", observed("waiting")),
            ("checklist", observed("cannot assume a delimiter")),
            ("parent", observed(ref("tag", "a"))), ("template", observed(ref("project", "p"))),
            ("template", observed(ref("task", KEY.native_id))),
            ("logical_id", observed("untrusted")), ("recurrence_role", observed("manufactured")),
        )
        for field, value in variants:
            raw = row("task", KEY.native_id)
            raw["fields"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(BridgeError):
                parse_observation(structured(raw))


class RecurrenceEvidenceTests(unittest.TestCase):
    def assess(self, *rows, key=KEY, **updates):
        return assess_recurrence(parse_observation({**structured(*rows), **updates}), key,
                                 supported_schema=SCHEMA)

    def task(self, **fields):
        return row("task", KEY.native_id, **fields)

    def test_ordinary_requires_positive_own_role_and_known_project_context(self):
        ordinary = self.task(recurrence_role="non_repeating", template=None, parent=None)
        result = self.assess(ordinary)
        self.assertEqual((result.own_role, result.project_role), ("non_repeating", "no_project"))
        project = row("project", "p", recurrence_role="non_repeating", template=None)
        ordinary["fields"]["parent"] = observed(ref("project", "p"))
        self.assertEqual(self.assess(ordinary, project).project_role, "non_repeating")
        for fields in ({"recurrence_mode": None, "template": None},
                       {"recurrence_role": "non_repeating"},
                       {"recurrence_role": "non_repeating", "template": None, "recurrence_mode": "fixed_calendar"}):
            self.assertEqual(self.assess(self.task(**fields)).own_role, "unknown")

    def test_template_and_occurrence_require_coherent_link_and_kind(self):
        template = row("task", "series", recurrence_role="repeating_template", template=None,
                       recurrence_mode="fixed_calendar")
        occurrence = self.task(recurrence_role="recurring_occurrence", template=ref("task", "series"))
        target = NativeRef("task", "series")
        self.assertEqual(self.assess(occurrence, template).own_role, "recurring_occurrence")
        self.assertEqual(self.assess(occurrence, template, key=target).own_role, "repeating_template")
        self.assertEqual(self.assess(occurrence).own_role, "unknown")
        self.assertEqual(self.assess(occurrence, row("project", "series")).own_role, "unknown")
        occurrence["fields"]["recurrence_mode"] = observed("after_completion")
        self.assertEqual(self.assess(occurrence, template).own_role, "unknown")
        template["fields"]["recurrence_mode"] = observed("after_completion")
        self.assertEqual(self.assess(occurrence, template).own_role, "recurring_occurrence")
        template["fields"]["recurrence_role"] = observed("non_repeating")
        self.assertEqual(self.assess(occurrence, template).own_role, "unknown")

    def test_generated_project_and_its_children_preserve_independent_roles(self):
        template = row("project", "series", recurrence_role="repeating_template", template=None)
        copy = row("project", "generated", recurrence_role="recurring_occurrence", template=ref("project", "series"))
        own_template = row("task", "task-series", recurrence_role="repeating_template", template=None)
        child = self.task(recurrence_role="recurring_occurrence", template=ref("task", "task-series"),
                          parent=ref("project", "generated"))
        self.assertEqual(self.assess(template, key=NativeRef("project", "series")).own_role, "repeating_template")
        result = self.assess(child, copy, template, own_template)
        self.assertEqual((result.own_role, result.project_role), ("recurring_occurrence", "recurring_occurrence"))
        self.assertTrue(result.repeating_project_member)
        self.assertEqual(self.assess(child, copy, own_template).project_role, "unknown")

    def test_heading_path_and_independent_reported_project_must_agree(self):
        project = row("project", "p", recurrence_role="repeating_template", template=None)
        heading = row("heading", "h", parent=ref("project", "p"))
        child = self.task(parent=ref("heading", "h"), project=ref("project", "p"))
        result = self.assess(child, project, heading)
        self.assertEqual(result.heading, NativeRef("heading", "h"))
        self.assertEqual(result.project, NativeRef("project", "p"))
        self.assertTrue(result.repeating_project_member)
        self.assertEqual(result.own_role, "unknown")
        for contradiction in (None, ref("project", "other")):
            child["fields"]["project"] = observed(contradiction)
            result = self.assess(child, project, heading)
            self.assertEqual(result.project_role, "unknown")
            self.assertEqual(result.parent_issue, "project_link_conflict")
        self.assertEqual(self.assess(child, project).parent_issue, "heading_missing")
        heading["fields"]["parent"] = observed(None)
        self.assertEqual(self.assess(child, project, heading).parent_issue, "heading_project_unresolved")

    def test_missing_parent_and_unsupported_schema_leave_unknown(self):
        child = self.task(recurrence_role="non_repeating", template=None, parent=ref("project", "p"))
        self.assertEqual(self.assess(child).parent_issue, "parent_record_missing")
        del child["fields"]["parent"]
        self.assertEqual(self.assess(child).parent_issue, "parent_unobserved")
        child["fields"]["parent"] = observed(None)
        self.assertEqual(self.assess(child, schema="unknown-format").own_role, "unknown")
        phone = parse_observation(PHONE, library_id=LIBRARY)
        self.assertEqual(assess_recurrence(phone, KEY, supported_schema=SCHEMA).own_role, "unknown")
