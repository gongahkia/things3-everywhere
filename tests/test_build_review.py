"""Reviewing a new Things build. No Things access: fake dictionary, database and tool calls."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from things3_everywhere import build_review as br
from things3_everywhere import native_observer
from things3_everywhere.errors import BridgeError
from temp_support import temp_folder

SDEF = b"""<dictionary><suite>
<command name="make" code="corecrel"><parameter name="new"/></command>
<command name="move" code="coremove"><parameter name="to"/></command>
<class name="to do" code="tstk"><property name="name" code="pnam" type="text"/>
  <property name="id" code="ID  " type="text" access="r"/></class>
<class name="project" code="tspt" inherits="to do"><element type="to do"/></class>
<class name="unrelated" code="xxxx"/>
</suite></dictionary>"""


def make_db(path, extra_column=False, drop_column=False):
    with closing(sqlite3.connect(path)) as db:
        columns = "uuid TEXT PRIMARY KEY, title TEXT" + (", newThing INTEGER" if extra_column else "") \
            + ("" if drop_column else ", status INTEGER")
        db.execute(f"CREATE TABLE TMTask ({columns})")
        for table in ("TMChecklistItem", "TMTag", "TMTaskTag", "TMArea"):
            db.execute(f"CREATE TABLE {table} (uuid TEXT)")
        db.commit()


def sdef_runner(xml=SDEF):
    return lambda args, **_: subprocess.CompletedProcess(args, 0, xml, b"")


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_folder(self)

    def test_dictionary_keeps_only_used_classes_and_commands(self):
        fingerprint = br.dictionary_fingerprint(Path("/Fake.app"), run=sdef_runner())
        self.assertEqual(sorted(fingerprint["classes"]), ["project", "to do"])
        self.assertEqual(fingerprint["classes"]["to do"]["properties"]["id"], ["ID  ", "text", "r"])
        self.assertEqual(fingerprint["classes"]["project"]["inherits"], "to do")
        self.assertEqual(sorted(fingerprint["commands"]), ["make", "move"])

    def test_schema_reads_column_types_only(self):
        make_db(self.folder / "db.sqlite")
        schema = br.schema_fingerprint(self.folder / "db.sqlite")
        self.assertEqual(schema["TMTask"], {"uuid": "TEXT", "title": "TEXT", "status": "INTEGER"})

    def test_compare_separates_breaking_from_additions(self):
        old = {"a": {"x": 1, "y": 2}, "b": [1]}
        new = {"a": {"x": 1, "y": 3, "z": 4}}
        self.assertEqual(br.compare(old, new), {"removed": ["b"], "changed": ["a/y"], "added": ["a/z"]})


class StaticReviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_folder(self)
        self.reference = self.folder / "reference.sqlite"
        make_db(self.reference)
        self.file = self.folder / "reviewed.json"
        self.file.write_text(json.dumps({"builds": {"100": {
            "version": "3.24.1", "schema": br.schema_fingerprint(self.reference),
            "dictionary": br.dictionary_fingerprint(Path("/Fake.app"), run=sdef_runner())}}}))

    def review(self, build, **db):
        path = self.folder / f"{build}-{len(list(self.folder.iterdir()))}.sqlite"
        make_db(path, **db)
        with patch.object(br, "installed", lambda app=None: (Path("/Fake.app"), "3.25", build)):
            return br.static_review(path=self.file, db_path=path, run=sdef_runner())

    def test_identical_new_build(self):
        report = self.review("200")
        self.assertEqual((report["result"], report["already_reviewed"], report["compared_with"]), ("identical", False, "100"))

    def test_added_column_is_only_an_addition(self):
        report = self.review("200", extra_column=True)
        self.assertEqual(report["result"], "additions_only")
        self.assertEqual(report["differences"]["schema"]["added"], ["TMTask/newThing"])

    def test_removed_column_is_breaking(self):
        report = self.review("200", drop_column=True)
        self.assertEqual(report["result"], "breaking_changes")
        self.assertEqual(report["differences"]["schema"]["removed"], ["TMTask/status"])

    def test_reviewed_build_is_compared_with_itself(self):
        report = self.review("100")
        self.assertEqual((report["already_reviewed"], report["compared_with"]), (True, "100"))


class AcceptTests(unittest.TestCase):
    def setUp(self):
        self.file = temp_folder(self) / "reviewed.json"
        self.file.write_text(json.dumps({"builds": {"100": {}}}))
        self.report = {"build": "200", "version": "3.25", "result": "additions_only",
                       "fingerprint": {"schema": {"TMTask": {}}, "dictionary": {}}}
        self.steps = [{"step": "create project", "ok": True}, {"step": "clean up", "ok": True}]

    def test_accept_records_the_build(self):
        from datetime import date
        builds = br.accept(self.report, self.steps, path=self.file, today=date(2027, 1, 2))
        self.assertEqual(builds, ["100", "200"])
        entry = json.loads(self.file.read_text())["builds"]["200"]
        self.assertEqual((entry["reviewed_on"], entry["live_checks"]), ("2027-01-02", ["create project", "clean up"]))
        self.assertTrue(br.reviewed("200", self.file))

    def test_accept_refuses_without_every_check(self):
        for report, steps in (({**self.report, "result": "breaking_changes"}, self.steps),
                              (self.report, []),
                              (self.report, self.steps + [{"step": "x", "ok": False}])):
            with self.assertRaises(BridgeError):
                br.accept(report, steps, path=self.file)
        self.assertEqual(list(json.loads(self.file.read_text())["builds"]), ["100"])

    def test_unreadable_file_means_nothing_is_reviewed(self):
        self.file.write_text("not json")
        self.assertEqual(br.reviewed_builds(self.file), {})
        self.assertFalse(br.reviewed("100", self.file))


class LiveReviewTests(unittest.TestCase):
    def fake_call(self, fail_at=None):
        calls = []

        def call(service, tool, arguments, approvals):
            calls.append((tool, arguments))
            if fail_at is not None and len(calls) == fail_at:
                return {"error": {"code": "WRITE_UNVERIFIED"}}, True
            return {"outcome": "verified", "id": "Project-a" if tool == "things_create_project" else "Task-a"}, False
        return call, calls

    def test_every_write_once_then_cleanup(self):
        call, calls = self.fake_call()
        steps = br.live_review(None, call, None)
        self.assertTrue(all(step["ok"] for step in steps))
        tools = [tool for tool, _ in calls]
        self.assertEqual(tools[-1], "things_delete_project")
        self.assertTrue(all(arguments["execution"] == "execute" for _, arguments in calls))
        labels = [step["step"] for step in steps]
        self.assertLess(labels.index("put task back"), labels.index("schedule task"))
        self.assertIn("complete project and its open task", labels)
        covered = {tool for tool, _ in calls}
        self.assertTrue({"things_update_project", "things_restore_project", "things_restore_task",
                         "things_complete_task", "things_update_task"} <= covered)

    def test_failure_stops_and_skips_cleanup(self):
        call, calls = self.fake_call(fail_at=4)
        steps = br.live_review(None, call, None)
        self.assertEqual(len(calls), 4)
        self.assertEqual((steps[3]["ok"], steps[3]["error"]), (False, "WRITE_UNVERIFIED"))
        self.assertIn("cleanup skipped", steps[-1]["step"])

    def test_candidate_build_is_trusted_only_inside_the_review(self):
        before = native_observer.REVIEWED_BUILDS
        with br.candidate("99999999"):
            self.assertIn("99999999", native_observer.REVIEWED_BUILDS)
        self.assertEqual(native_observer.REVIEWED_BUILDS, before)
        self.assertNotIn("99999999", before)

    def fake_change(self, fail_at=None):
        asked = []

        def change(steps):
            asked.append(steps)
            if len(asked) == fail_at:
                return {"outcome": "stopped", "results": [{"outcome": "failed", "error": {"code": "WRITE_UNVERIFIED"}}]}
            return {"outcome": "completed", "results": [{"outcome": "verified", "id": step.get("id") if step["action"] in ("update", "delete")
                                                         else f"New-{len(asked)}-{n}"} for n, step in enumerate(steps)]}
        return change, asked

    def test_token_edits_each_once_then_cleanup(self):
        change, asked = self.fake_change()
        steps = br.link_review(change, lambda id: [{"type": "task", "id": "x"}, {"type": "heading", "id": "Heading-a"}])
        self.assertTrue(all(step["ok"] for step in steps))
        flat = [step for steps in asked for step in steps]
        fields = {name for step in flat if step["action"] == "update" for name in step.get("fields", ())}
        self.assertEqual(fields, {"when", "checklist", "edit_checklist", "add_checklist"})
        self.assertEqual([step["in"] for step in flat if step["action"] == "update" and "in" in step], ["Heading-a"])
        self.assertEqual([step["id"] for step in flat if step["action"] == "copy"], ["New-1-1", "New-1-0"])
        self.assertEqual([step["id"] for step in asked[-1]], ["New-1-0", f"New-{len(asked) - 1}-0"], "both projects")

    def test_a_failed_token_edit_stops_and_says_what_is_left(self):
        change, asked = self.fake_change(fail_at=4)
        steps = br.link_review(change, lambda id: [{"type": "heading", "id": "Heading-a"}])
        self.assertEqual(len(asked), 4)
        self.assertEqual((steps[3]["ok"], steps[3]["error"]), (False, "WRITE_UNVERIFIED"))
        self.assertIn("cleanup skipped", steps[-1]["step"])
        change, asked = self.fake_change(fail_at=1)
        self.assertEqual(len(br.link_review(change, lambda id: [])), 1, "nothing was made, so nothing is left")

    def test_the_command_tests_token_edits_only_with_a_token(self):
        from unittest.mock import patch
        from things3_everywhere import cli, link_token, local_approval
        report = {"version": "3", "build": "99999999", "already_reviewed": False, "compared_with": "1", "result": "identical",
                  "differences": {}}
        ok = [{"step": "x", "ok": True}]
        for token in (True, False):
            with (self.subTest(token=token), patch.object(br, "static_review", return_value=report), patch.object(link_token, "saved", lambda: token),
                  patch.object(local_approval, "Approvals") as approvals, patch.object(cli, "live_service"),
                  patch.object(br, "live_review", return_value=list(ok)), patch.object(br, "link_review", return_value=list(ok)) as links):
                result, failed = cli.review_build(True, False)
                self.assertFalse(failed)
                self.assertEqual((links.called, "not_tested" in result, len(result["live_checks"])), (token, not token, 1 + token))
                self.assertEqual("move_tasks" in approvals().start_session.call_args.args[0], token)

    def test_live_capabilities_are_real(self):
        from things3_everywhere.permissions import CAPABILITIES
        self.assertTrue({*br.LIVE_CAPABILITIES, *br.LINK_CAPABILITIES} <= set(CAPABILITIES))


class ShippedFileTests(unittest.TestCase):
    def test_reviewed_file_holds_the_first_build_with_fingerprints(self):
        builds = br.reviewed_builds()
        self.assertIn("32401504", builds)
        entry = builds["32401504"]
        self.assertEqual(set(entry["schema"]), set(br.TABLES))
        self.assertEqual(entry["dictionary"]["classes"]["project"]["inherits"], "to do")
        self.assertEqual(native_observer.REVIEWED_BUILDS, frozenset(builds))

    def test_accept_needs_live(self):
        from things3_everywhere.cli import review_build
        with self.assertRaises(BridgeError) as caught:
            review_build(False, True)
        self.assertEqual(caught.exception.code, "INVALID_INPUT")


if __name__ == "__main__":
    unittest.main()
