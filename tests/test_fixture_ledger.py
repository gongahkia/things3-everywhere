"""Fixture cleanup planning and recovery with synthetic evidence and durable fake effects."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from things3_everywhere.fixture_ledger import FixtureLedger, REMOVE, REVIEWED_REMOVE, STOP
from things3_everywhere.observation import ObservationSource

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ObservationSource("test-library", "test-mac", "epoch-1")


def ref(id, kind="task"):
    return {"kind": kind, "native_id": id}


def item(identity, *, parent=None, template=None, role="ordinary", scope="active", children=(), generated=None,
         generation=None, verified=True, status=None):
    scopes = {key: "present" if scope == key else "absent" for key in ("active", "logbook", "repeating")}
    return {"ref": identity, "scopes": scopes, "identity_verified": verified, "parent": parent,
            "template": template, "role": role, "generation": generation,
            "children": list(children) if children is not None else None, "generated": generated, "status": status}


class FixtureLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = FixtureLedger.create(self.root, SOURCE, "synthetic")
        self.serial = 0

    def capture(self, *items):
        self.serial += 1
        info = self.ledger.info()
        return {"run_id": info["run_id"], "source": info["source"],
                "capture_id": f"capture-{self.serial}", "items": list(items)}

    def own(self, label, identity, **relations):
        self.ledger.prepare(label, identity["kind"], **relations)
        self.assertEqual(self.ledger.receipt(label, "confirmed", {"receipt_id": label}, ref=identity), "owned")

    def preview(self, *items):
        return {row["label"]: row for row in self.ledger.preview(self.capture(*items))}

    def test_unique_private_runs_and_wrong_file_or_source_rejected(self):
        other = FixtureLedger.create(self.root, SOURCE, "synthetic")
        self.assertNotEqual(other.info()["run_id"], self.ledger.info()["run_id"])
        self.assertEqual(self.ledger.path.parent.stat().st_mode & 0o777, 0o700)
        capture = self.capture()
        capture["source"]["epoch"] = "later"
        with self.assertRaises(ValueError):
            self.ledger.preview(capture)
        with self.assertRaises(ValueError):
            other.preview(self.capture())
        with self.assertRaises(ValueError):
            FixtureLedger.create(self.root, SOURCE, "personal").prepare("template", "task", role="template")
        other_db = self.root / "replica.sqlite3"
        with sqlite3.connect(other_db) as db:
            db.execute("CREATE TABLE sentinel (id TEXT)")
            db.execute("INSERT INTO sentinel VALUES ('untouched')")
            with self.assertRaises(ValueError):
                FixtureLedger(other_db).prepare("t", "task")
            self.assertEqual(db.execute("SELECT id FROM sentinel").fetchone(), ("untouched",))

    def test_creation_uncertainty_survives_restart_and_preserves_original_receipt(self):
        task = ref("test-task")
        self.ledger.prepare("A", "task")
        self.ledger = FixtureLedger(self.ledger.path)
        self.assertEqual(self.preview(item(task))["A"]["state"], "unresolved")
        self.ledger.receipt("A", "ambiguous", {"outcome": "callback_missing"})
        self.assertEqual(self.preview(item(task))["A"]["state"], "unresolved")
        self.ledger.receipt("A", "confirmed", {"independent_creation_evidence": "exact-ui-link"}, ref=task)
        records = self.ledger.records()["fixtures"][0]["receipts"]
        self.assertEqual([record["outcome"] for record in records], ["ambiguous", "confirmed"])
        self.assertEqual(self.preview(item(task))["A"]["action"], REMOVE)

    def test_reviewed_personal_project_conversion_preserves_ownership_and_requires_pause(self):
        self.ledger = FixtureLedger.create(self.root, SOURCE, "personal")
        project = ref("project", "project")
        template = ref("template", "project")
        self.own("P", project)
        self.own("T", template, role="template", personal_recurrence_review="One future annual copy, then exact Pause.")
        with self.assertRaises(ValueError):
            self.ledger.record_verified_occurrence_link("P", ref("foreign", "project"), template, {"link": "observed"})
        self.ledger.record_verified_occurrence_link("P", project, template, {"link": "observed"})
        self.assertEqual(self.ledger.owned("P"), (project, None))
        copy = item(project, template=template, role="occurrence")
        active = item(template, role="template", scope="repeating", generated=[project], generation="active")
        plan = self.preview(copy, active)
        self.assertEqual(plan["T"]["action"], STOP)
        self.assertEqual(plan["P"]["state"], "blocked")
        self.assertEqual(self.preview(copy, {**active, "generation": "paused"})["P"]["action"], REMOVE)

    def test_duplicate_and_conflicting_exact_identity_cannot_authorize_either_label(self):
        task = ref("task")
        self.own("A", task)
        self.assertEqual(self.ledger.owned("A"), (task, None))
        self.assertEqual(self.ledger.receipt("A", "confirmed", {"receipt_id": "A"}, ref=task), "owned")
        self.ledger.prepare("B", "task")
        self.assertEqual(self.ledger.receipt("B", "confirmed", {"receipt_id": "B"}, ref=task), "disputed")
        self.assertEqual({row["state"] for row in self.preview(item(task)).values()}, {"unresolved"})
        for label in ("A", "B"):
            with self.assertRaises(ValueError):
                self.ledger.owned(label)
        self.assertEqual(len(self.ledger.records()["fixtures"][0]["receipts"]), 1)

    def test_foreign_or_unknown_contents_and_changed_identity_block_container(self):
        project, task, foreign = ref("project", "project"), ref("task"), ref("same-test-prefix")
        self.own("project", project)
        self.own("task", task, parent=project)
        plan = self.preview(item(project, children=[task, foreign]), item(task, parent=project))
        self.assertEqual(plan["project"]["reason"], "foreign_or_unresolved_contents")
        self.assertEqual(plan["task"]["action"], REMOVE)
        self.assertEqual(self.preview(item(project, children=None))["project"]["reason"], "contents_incomplete")
        for malformed in ({}, ""):
            with self.assertRaises(ValueError):
                self.preview({**item(project), "children": malformed})
        plan = self.preview(item(project, children=[task]), item(task, parent=project, verified=False))
        self.assertEqual(plan["task"]["state"], "blocked")
        plan = self.preview(item(project, children=[task]), item(task))
        self.assertEqual(plan["task"]["state"], "blocked")

    def test_pending_checklist_id_prevents_task_and_container_removal(self):
        project, task = ref("p", "project"), ref("t")
        self.own("p", project)
        self.own("t", task, parent=project)
        self.ledger.prepare("row", "checklist_item", parent=task)
        self.ledger.receipt("row", "ambiguous", {"reason": "no_stable_row_id"})
        result = self.preview(item(project, children=[task]), item(task, parent=project))
        self.assertEqual(result["row"]["state"], "unresolved")
        self.assertEqual(result["t"]["reason"], "owned_or_unresolved_children_remaining")
        self.assertEqual(result["p"]["state"], "blocked")

    def test_partial_teardown_requires_logged_child_absence_before_heading_and_project(self):
        project, heading, task = ref("p", "project"), ref("h", "heading"), ref("t")
        self.own("p", project)
        self.own("h", heading, parent=project)
        self.own("t", task, parent=heading)
        p, h = item(project, children=[heading]), item(heading, parent=project, children=[task])
        before = self.capture(p, h, item(task, parent=heading, scope="logbook"))
        attempt = self.ledger.begin("t", REMOVE, before)
        self.assertEqual(self.ledger.verify(attempt["attempt"], before), "uncertain")
        missing_logbook = item(task, scope=None)
        missing_logbook["scopes"]["logbook"] = "unavailable"
        self.assertEqual(self.ledger.verify(attempt["attempt"], self.capture(missing_logbook)), "uncertain")
        self.assertEqual(self.preview(p, item(heading, parent=project), item(task, scope=None))["h"]["state"], "blocked")
        self.assertEqual(self.ledger.verify(attempt["attempt"], self.capture(item(task, scope=None))), "verified")
        history = next(row for row in self.ledger.records()["fixtures"] if row["label"] == "t")
        self.assertEqual(len(history["cleanup"][0]["checks"]), 2)
        plan = self.preview(p, item(heading, parent=project), item(task, scope=None))
        self.assertEqual(plan["t"]["reason"], "verified_absent")
        self.assertEqual(plan["h"]["action"], REMOVE)
        self.assertEqual(plan["p"]["state"], "blocked")
        self.assertEqual(self.preview(item(task, parent=heading))["t"]["reason"], "present_after_verified_cleanup")

    def test_recurring_project_pause_requires_owned_inventory_and_precedes_generated_cleanup(self):
        template, generated, child = ref("p-template", "project"), ref("p-copy", "project"), ref("child")
        self.own("template", template, role="template")
        self.own("copy", generated, role="occurrence", template=template)
        self.own("child", child, parent=generated)
        copy = item(generated, role="occurrence", template=template, children=[child])
        active = item(template, scope="repeating", role="template", generation="active", generated=[generated])
        paused = {**active, "generation": "paused"}
        leaf = item(child, parent=generated)
        self.assertEqual(self.preview(active, copy, leaf)["child"]["state"], "blocked")
        foreign_copy = {**copy, "children": [child, ref("personal")]}
        self.assertEqual(self.preview(active, foreign_copy, leaf)["template"]["reason"], "fixture_tree_not_verified")
        self.assertEqual(self.preview({**active, "generated": None})["template"]["reason"], "generation_inventory_incomplete")
        attempt = self.ledger.begin("template", STOP, self.capture(active, copy, leaf))
        self.assertEqual(self.preview(paused, copy, leaf)["child"]["state"], "blocked")
        self.assertEqual(self.ledger.verify(attempt["attempt"], self.capture(paused)), "verified")
        plan = self.preview(paused, copy, leaf)
        self.assertEqual(plan["child"]["action"], REMOVE)
        self.assertEqual(plan["copy"]["state"], "blocked")
        self.assertEqual(plan["template"]["reason"], "generated_objects_remaining")
        empty_copy = {**copy, "children": []}
        gone_child = item(child, scope=None)
        self.ledger.record_absent("child", self.capture(gone_child))
        self.assertEqual(self.preview(paused, empty_copy, gone_child)["copy"]["action"], REMOVE)
        gone_copy = item(generated, scope=None)
        self.ledger.record_absent("copy", self.capture(gone_copy))
        final_template = {**paused, "generated": []}
        self.assertEqual(self.preview(final_template, gone_copy)["template"]["action"], REMOVE)

    def test_record_absence_without_attempt_requires_both_scopes(self):
        task = ref("task")
        self.own("t", task)
        record = item(task, scope=None)
        record["scopes"].pop("logbook")
        with self.assertRaises(ValueError):
            self.ledger.record_absent("t", self.capture(record))
        self.ledger.record_absent("t", self.capture(item(task, scope=None)))
        self.assertEqual(FixtureLedger(self.ledger.path).records()["fixtures"][0]["cleanup"][0]["action"],
                         "observed_absent")

    def test_concurrent_duplicate_handoffs_share_one_attempt(self):
        task = ref("task")
        self.own("t", task)
        capture = self.capture(item(task))
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: FixtureLedger(self.ledger.path).begin("t", REMOVE, capture), range(2)))
        self.assertEqual(len({row["attempt"] for row in results}), 1)
        self.assertEqual(sum(row["new"] for row in results), 1)

    def test_reviewed_cleanup_is_exact_single_dispatch_and_keeps_old_attempt(self):
        project, task = ref("project", "project"), ref("task")
        self.own("P", project)
        self.own("T", task, parent=project)
        before = self.capture(item(project, children=[task]), item(task, parent=project))
        prior = self.ledger.begin("T", REMOVE, before)["attempt"]
        fresh = self.capture(item(project, children=[task]), item(task, parent=project))
        approval = {"ref": task, "approval": "operator approved exact task"}
        with self.assertRaises(ValueError):
            self.ledger.begin_reviewed_removal("T", prior, fresh, **approval)
        self.assertEqual(self.ledger.verify(prior, fresh), "uncertain")
        with self.assertRaises(ValueError):
            self.ledger.begin_reviewed_removal("T", prior, fresh, **{**approval, "ref": ref("other")})
        second = self.ledger.begin_reviewed_removal("T", prior, fresh, **approval)
        self.assertTrue(second["new"])
        self.assertNotEqual(second["attempt"], prior)
        self.assertFalse(self.ledger.begin_reviewed_removal("T", prior, fresh, **approval)["new"])
        after = self.capture(item(project), item(task, parent=project, scope=None))
        self.assertEqual(self.ledger.verify(prior, after), "uncertain")
        self.assertEqual(self.ledger.verify(second["attempt"], after), "verified")
        self.assertEqual(self.preview(*after["items"])["P"]["action"], REMOVE)
        entries = self.ledger.records()["fixtures"][1]["cleanup"]
        self.assertEqual([entry["action"] for entry in entries], [REMOVE, REVIEWED_REMOVE])
        self.assertIsNone(entries[0]["verified"])
        self.assertEqual(entries[1]["before"]["review"]["previous_attempt"], prior)

    def test_verified_move_changes_cleanup_parent_only_to_an_owned_project(self):
        source, dest = ref("source", "project"), ref("dest", "project")
        task = ref("task")
        self.own("source", source)
        self.own("dest", dest)
        self.own("task", task, parent=source)
        before = self.capture(item(source, children=[task]), item(dest), item(task, parent=source))
        foreign = ref("foreign", "project")
        wrong = self.capture(item(source), item(foreign, children=[task]), item(task, parent=foreign))
        with self.assertRaises(ValueError):
            self.ledger.record_verified_project_move("task", before, wrong)
        self.assertEqual(self.ledger.owned("task"), (task, source))
        after = self.capture(item(source), item(dest, children=[task]), item(task, parent=dest))
        self.ledger.record_verified_project_move("task", before, after)
        self.assertEqual(self.ledger.owned("task"), (task, dest))
        self.assertEqual(self.preview(*after["items"])["task"]["action"], REMOVE)

    def test_cleanup_in_finally_after_success_failed_assertion_and_exception(self):
        for name, failure, status in (("ok", None, "open"), ("assertion", AssertionError, "completed"),
                                      ("error", RuntimeError, "canceled")):
            task = ref(name)
            self.own(name, task)
            attempt = None
            try:
                try:
                    if failure:
                        raise failure("synthetic test failure")
                finally:
                    scope = "active" if status == "open" else "logbook"
                    attempt = self.ledger.begin(name, REMOVE, self.capture(item(task, scope=scope, status=status)))
                    self.assertEqual(self.ledger.verify(attempt["attempt"], self.capture(item(task, scope=None))),
                                     "verified")
            except (AssertionError, RuntimeError) as error:
                if type(error) is not failure or str(error) != "synthetic test failure":
                    raise
            self.assertTrue(attempt["new"])

    def test_preview_cli_is_read_only_and_conservatively_scoped(self):
        identity = ref("test")
        self.own("test", identity)
        file = self.ledger.path.parent / "capture.json"
        file.write_text(json.dumps(self.capture(item(identity))))
        before = self.ledger.records()
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/native_fixture_ledger.py"), "preview", str(self.ledger.path), str(file)],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout)[0]["action"], REMOVE)
        self.assertEqual(before, self.ledger.records())

    def test_process_exit_before_or_after_effect_does_not_reissue_cleanup(self):
        program = """
import json, os, sys
from things3_everywhere.fixture_ledger import FixtureLedger, REMOVE
ledger = FixtureLedger(sys.argv[1])
claim = ledger.begin(sys.argv[2], REMOVE, json.loads(sys.argv[3]))
if claim['new'] and sys.argv[5] == 'after':
    with open(sys.argv[4], 'a') as effect:
        effect.write(sys.argv[2] + '\\n')
        effect.flush()
        os.fsync(effect.fileno())
os._exit(73)
"""
        effect = self.root / "effects.txt"
        for phase in ("before", "after"):
            task = ref(phase)
            self.own(phase, task)
            preflight = self.capture(item(task))
            command = [sys.executable, "-c", program, str(self.ledger.path), phase, json.dumps(preflight),
                       str(effect), phase]
            self.assertEqual(subprocess.run(command, cwd=ROOT).returncode, 73)
            recovered = FixtureLedger(self.ledger.path).begin(phase, REMOVE, preflight)
            self.assertFalse(recovered["new"])
            self.assertEqual(subprocess.run(command, cwd=ROOT).returncode, 73)
            evidence = self.capture(item(task, scope=None if phase == "after" else "active"))
            self.assertEqual(self.ledger.verify(recovered["attempt"], evidence),
                             "verified" if phase == "after" else "uncertain")
        self.assertEqual(effect.read_text().splitlines(), ["after"])
