"""Synthetic evidence only, including the documented offline CLI entry points."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.compare_native_observations import compare, normalize_mac_batch
from things3_everywhere.observation import ObservationSource, parse_observation


PHONE = ObservationSource("fixture-library", "acceptance-iphone", "manual-1")
MAC = ObservationSource("fixture-library", "acceptance-mac", "manual-1")
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_native_observations.py"


def observed(value):
    return {"state": "observed", "value": value}


def entity(native_id, kind="task", **fields):
    return {"kind": kind, "native_id": native_id, "fields": fields}


def envelope(source, generation, *rows):
    return {"version": 1, **asdict(source), "generation": generation,
            "scope": {"kind": None, "filters": {}, "returned_count": len(rows), "coverage": "incomplete",
                      "reason": "synthetic_scope"}, "entities": list(rows)}


def capture(source, generation, *rows):
    return parse_observation(envelope(source, generation, *rows))


def native_row(id, project_id=None, area_id=None):
    return {"id": id, "outcome": "found",
            "task": {"id": id, "title": "Synthetic title", "status": "open", "recurrence": "unknown",
                     "tags": [], "deadline": None, "activation_date": "2032-06-30",
                     "activation_date_state": "available"},
            "parent_context": {"project_id": project_id, "area_id": area_id}}


def mac_batch(*rows, found_count=None):
    return {"consistency": "bounded_non_atomic", "requested_count": len(rows),
            "found_count": found_count if found_count is not None else len(rows), "results": list(rows)}


class NativeEvidenceComparisonTests(unittest.TestCase):
    def test_documented_phone_diagnostic_retains_zero_and_singleton_arrays(self):
        task = entity("fixture-a2", title=observed('Synthetic "雪"'), status=observed("completed"))
        for rows in ([], [task]):
            with self.subTest(count=len(rows)):
                payload = {"version": 1, "library_id": "m6a-fixture", "source_id": "acceptance-iphone",
                           "epoch": "manual-1", "producer_kind": "shortcuts", "generation": 1,
                           "scope": {"kind": "task", "filters": {"native_id": "fixture-a2"},
                                     "requested_limit": 2, "returned_count": len(rows), "coverage": "incomplete",
                                     "reason": "unverified_exact_id_query" if rows else "item_unavailable_in_scope"},
                           "entities": rows}
                self.assertEqual(parse_observation(payload).to_payload(), payload)

    def test_mac_batch_projects_supported_fields_and_keeps_unsupported_evidence_explicit(self):
        raw = mac_batch(native_row("task-project", "project-a"), native_row("task-area", area_id="area-a"),
                        native_row("task-none"), {"id": "missing-id", "outcome": "not_found"}, found_count=3)
        result = normalize_mac_batch(raw, MAC, 1)
        batch = parse_observation(result)
        self.assertEqual(batch.scope.coverage, "incomplete")
        self.assertEqual(batch.scope.requested_limit, 4)
        self.assertEqual([row.ref.native_id for row in batch.entities], ["task-project", "task-area", "task-none"])
        project, area, unparented = [row["fields"] for row in result["entities"]]
        self.assertEqual(project["project"], observed({"kind": "project", "native_id": "project-a"}))
        self.assertEqual(project["parent"]["state"], "unavailable")
        self.assertEqual(area["parent"], observed({"kind": "area", "native_id": "area-a"}))
        self.assertEqual(unparented["parent"], observed(None))
        self.assertEqual(project["deadline"], observed(None))
        self.assertEqual(project["checklist"]["state"], "unavailable")
        self.assertEqual(project["recurrence_role"]["state"], "unavailable")
        self.assertNotIn("activation_date", project)
        self.assertNotIn("observed_at", result)

    def test_normalizer_rejects_invalid_batch_instead_of_fabricating_a_scope(self):
        for raw in (mac_batch(), mac_batch(native_row("id"), native_row("id")),
                    mac_batch(native_row("id", "project-a", "area-a")),
                    mac_batch(native_row("id"), found_count=0),
                    {"error": {"code": "TIMEOUT"}}):
            with self.subTest(raw=raw), self.assertRaises((ValueError, KeyError)):
                normalize_mac_batch(raw, MAC, 1)

    def test_comparison_matches_typed_ids_and_does_not_match_titles(self):
        title = observed("Duplicate title")
        phone = capture(PHONE, 1, entity("same-task", title=title), entity("phone-only", title=title))
        mac = capture(MAC, 1, entity("same-task", title=title), entity("mac-only", title=title),
                      entity("phone-only", kind="project", title=title))
        result = compare(phone, mac)
        pair, = result["pairs"]
        self.assertEqual((pair["basis"], pair["finding"], pair["same_raw_id"]),
                         ("same_typed_id", "candidate_only", True))
        self.assertEqual(pair["fields"]["title"]["finding"], "agreement")
        self.assertEqual(result["observed_only_on_iphone"], [{"kind": "task", "native_id": "phone-only"}])
        self.assertEqual(len(result["observed_only_on_mac"]), 2)
        manual = compare(phone, mac, pairs=[("task", "phone-only", "mac-only")])["pairs"][0]
        self.assertEqual((manual["basis"], manual["same_raw_id"], manual["finding"]),
                         ("operator_pair", False, "candidate_only"))

    def test_disagreements_missing_none_and_unavailable_have_distinct_outcomes(self):
        ref = {"kind": "project", "native_id": "p"}
        phone = capture(PHONE, 1, entity("same", title=observed("Before"), deadline=observed(None),
                                       parent=observed(ref), checklist={"state": "not_requested"}))
        mac = capture(MAC, 1, entity("same", title=observed("After"), deadline=observed(None),
                                   parent=observed(ref), status=observed("open"),
                                   checklist={"state": "unavailable"}))
        fields = compare(phone, mac)["pairs"][0]["fields"]
        self.assertEqual(fields["title"]["finding"], "disagreement")
        self.assertEqual(fields["deadline"],
                         {"iphone": "observed_absence", "mac": "observed_absence", "finding": "agreement"})
        self.assertEqual(fields["parent"]["finding"], "unverified_reference_agreement")
        self.assertEqual(fields["status"], {"iphone": "omitted", "mac": "observed", "finding": "inconclusive"})
        self.assertEqual(fields["checklist"],
                         {"iphone": "not_requested", "mac": "unavailable", "finding": "inconclusive"})

    def test_lifecycle_requires_same_source_epoch_and_retains_unknown_absence(self):
        phone_before = capture(PHONE, 1, entity("stable-id", status=observed("open")),
                               entity("missing-later", status=observed("open")))
        phone = capture(PHONE, 2, entity("stable-id", status=observed("canceled")))
        mac = capture(MAC, 3, entity("stable-id", status=observed("canceled")))
        result = compare(phone, mac, phone_before=phone_before, mac_before=capture(MAC, 4))
        events = {row["identity"]["native_id"]: row for row in result["lifecycle"]["iphone"]["items"]}
        self.assertEqual(events["stable-id"]["finding"], "same_id_observed")
        self.assertEqual(events["stable-id"]["before"]["status"], "open")
        self.assertEqual(events["stable-id"]["after"]["status"], "canceled")
        self.assertEqual(events["missing-later"]["finding"], "not_observed_after")
        self.assertEqual(result["lifecycle"]["mac"]["finding"], "inconclusive")
        reset = capture(ObservationSource(PHONE.library_id, PHONE.source_id, "epoch-2"), 1)
        self.assertEqual(compare(reset, mac, phone_before=phone_before)["lifecycle"]["iphone"]["finding"],
                         "inconclusive")

    def test_invalid_bindings_and_repeated_pair_members_fail_closed(self):
        phone, mac = capture(PHONE, 1), capture(MAC, 1)
        with self.assertRaises(ValueError):
            compare(phone, capture(ObservationSource("different", "mac", "epoch"), 1))
        with self.assertRaises(ValueError):
            compare(phone, mac, pairs=[("task", "a", "b"), ("task", "a", "c")])
        pair = compare(phone, mac, pairs=[("task", "a", "b")])["pairs"][0]
        self.assertEqual(pair["finding"], "inconclusive")

    def test_cli_projects_and_compares_fixture_files_without_echoing_titles(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            mac_raw, mac, iphone = (folder / name for name in ("mac-raw.json", "mac.json", "iphone.json"))
            mac_raw.write_text(json.dumps(mac_batch(native_row("paired-id"))))
            iphone.write_text(json.dumps(envelope(PHONE, 1, entity("paired-id", title=observed("Synthetic title")))))
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
            normalize = subprocess.run([sys.executable, "-S", str(SCRIPT), "normalize-mac-batch", str(mac_raw),
                                        "--library-id", MAC.library_id, "--generation", "1"],
                                       capture_output=True, text=True, env=env, check=True)
            mac.write_text(normalize.stdout)
            command = [sys.executable, "-S", str(SCRIPT), "compare", "--iphone", str(iphone), "--mac", str(mac)]
            result = subprocess.run(command, capture_output=True, text=True, env=env, check=True)
            self.assertNotIn("Synthetic title", result.stdout)
            self.assertEqual(json.loads(result.stdout)["pairs"][0]["finding"], "candidate_only")
            iphone.write_text('{"version":1,"version":1}')
            result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
