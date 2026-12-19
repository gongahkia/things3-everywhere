"""Editing projects and reading checklists, against a synthetic store.

No Things access: a temporary SQLite file stands in for the local store and an injected
runner stands in for osascript, changing the store the way Things was observed to.
"""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from things3_everywhere import assistant
from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver, things_date
from things3_everywhere.permissions import CAPABILITIES, SessionPolicy, mutation_capability
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch, validate_call
from things3_everywhere.transport import SCRIPT, AppleScriptTransport

from test_delete import FakePolicy, make_store, write


JAN_4_2027 = (2027 << 16) | (1 << 12) | (4 << 7)
JAN_15_2027 = (2027 << 16) | (1 << 12) | (15 << 7)


def update(path, uuid, **fields):
    with closing(sqlite3.connect(path)) as db:
        for key, value in fields.items():
            db.execute(f'UPDATE TMTask SET "{key}"=? WHERE uuid=?', (value, uuid))
        db.commit()


class ProjectTransportTests(unittest.TestCase):
    def setUp(self):
        self.store = Path(tempfile.mkdtemp()) / "main.sqlite"
        make_store(self.store)
        write(self.store, "Project-a", type=1, start=1)
        write(self.store, "Open-1", start=1, project="Project-a")
        write(self.store, "Open-2", start=1, project="Project-a")
        write(self.store, "Done-1", start=1, project="Project-a", status=3)
        write(self.store, "Filed-project", type=1, start=1, area="Area-a")
        write(self.store, "Closed-project", type=1, start=1, status=3)
        write(self.store, "Repeating-inside", type=1, start=1)
        write(self.store, "Repeater", start=1, project="Repeating-inside", rt1_recurrenceRule=b"rule")
        write(self.store, "Trashed-project", type=1, start=1, trashed=1)
        write(self.store, "Reminder-project", type=1, start=1, reminderTime=36000)
        write(self.store, "Task-a")
        self.scripts = []
        self.effect = self.things_effect
        self.reply = None
        self.policy = FakePolicy()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def things_effect(self, request):
        """What Things did in the live probe: closing a project closes its open tasks."""
        target, fields = request["id"], request["fields"]
        status = {"open": 0, "canceled": 2, "completed": 3}
        if "status" in fields:
            update(self.store, target, status=status[fields["status"]])
            if fields["status"] != "open":
                with closing(sqlite3.connect(self.store)) as db:
                    db.execute("UPDATE TMTask SET status=? WHERE project=? AND status=0", (status[fields["status"]], target))
                    db.commit()
        elif "when" in fields:
            update(self.store, target, startDate=JAN_4_2027, start=2)
        elif "deadline" in fields:
            update(self.store, target, deadline=JAN_15_2027 if fields["deadline"] else None)

    def run_script(self, args, *, input, env, **_):
        request = json.loads(input)
        self.scripts.append((request, env["THINGS_ALLOW_WRITES"]))
        if self.effect:
            self.effect(request)
        reply = self.reply or {"ok": True, "id": request["id"]}
        return subprocess.CompletedProcess(args, 0, json.dumps(reply).encode(), b"")

    def call(self, id, fields, status="open", area=None):
        transport = AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {})
        return transport.call("mutate_project", {"id": id, "fields": fields, "status": status,
                                                 "parent_context": {"area_id": area}, "execution": "execute"})

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_field_edits_send_once_with_the_edit_capability(self):
        for fields in ({"title": "Renamed"}, {"notes": "n"}, {"tags": []}, {"deadline": "2027-01-15"}, {"when": "2027-01-04"}):
            with self.subTest(fields=fields):
                self.assertEqual(self.call("Project-a", fields), {"ok": True, "id": "Project-a"})
                self.assertEqual(self.policy.dispatched[-1], "edit_projects")
                self.assertEqual(self.scripts[-1][0]["operation"], "mutate_project")
                self.assertEqual(self.scripts[-1][1], "true")

    def test_completing_closes_open_tasks_and_is_confirmed(self):
        self.call("Project-a", {"status": "completed"})
        self.assertEqual(self.policy.dispatched, ["complete_projects"])
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual(db.project_contents("Project-a")["open_tasks"], 0)
        self.call("Project-a", {"status": "open"}, status="completed")
        self.assertEqual(self.policy.dispatched[-1], "reopen_projects")

    def test_cancel_uses_its_own_capability(self):
        self.call("Project-a", {"status": "canceled"})
        self.assertEqual(self.policy.dispatched, ["cancel_projects"])

    def test_nothing_is_sent_when_preconditions_fail(self):
        cases = [
            ("NOT_FOUND", "Missing", {"title": "x"}, "open", None),
            ("ITEM_KIND_UNSUPPORTED", "Task-a", {"title": "x"}, "open", None),
            ("IN_TRASH", "Trashed-project", {"title": "x"}, "open", None),
            ("RECURRENCE_UNSAFE", "Repeating-inside", {"status": "completed"}, "open", None),
            ("TASK_STATE_CHANGED", "Filed-project", {"title": "x"}, "open", None),
            ("TASK_STATE_CHANGED", "Project-a", {"status": "open"}, "completed", None),
            ("REMINDER_PRESERVATION_UNVERIFIED", "Reminder-project", {"when": "2027-01-04"}, "open", None),
        ]
        for code, id, fields, status, area in cases:
            with self.subTest(id=id, code=code):
                self.error(code, lambda: self.call(id, fields, status, area))
        self.assertEqual((self.scripts, self.policy.dispatched), ([], []))

    def test_invalid_requests_are_rejected_before_any_read(self):
        for fields, status in (({"title": "a", "notes": "b"}, "open"), ({"project_id": "Project-a"}, "open"),
                               ({"title": "x"}, "completed"), ({"status": "completed"}, "completed"),
                               ({"status": "open"}, "open")):
            with self.subTest(fields=fields):
                with self.assertRaises(BridgeError):
                    self.call("Project-a", fields, status)
        self.assertEqual(self.scripts, [])

    def test_unconfirmed_changes_are_unverified_and_never_retried(self):
        self.effect = None
        for fields in ({"status": "completed"}, {"when": "2027-01-04"}, {"deadline": "2027-01-15"}):
            with self.subTest(fields=fields):
                error = self.error("WRITE_UNVERIFIED", lambda: self.call("Project-a", fields))
                self.assertEqual(error.public()["outcome"], "accepted_unverified")
        self.assertEqual(len(self.scripts), 3)

    def test_unexpected_side_effects_are_caught(self):
        def also_moves(request):
            update(self.store, request["id"], area="Area-b")
        self.effect = also_moves
        self.error("WRITE_UNVERIFIED", lambda: self.call("Project-a", {"title": "Renamed"}))
        update(self.store, "Project-a", area=None)

        def closes_tasks(request):
            update(self.store, "Open-1", status=3)
        self.effect = closes_tasks
        self.error("WRITE_UNVERIFIED", lambda: self.call("Project-a", {"notes": "n"}))

    def test_unauthorized_never_runs_the_script(self):
        self.policy.allowed = False
        self.error("READ_ONLY", lambda: self.call("Project-a", {"title": "x"}))
        self.assertEqual(self.scripts, [])

    def test_native_dates_decode(self):
        self.assertEqual(things_date(JAN_4_2027), "2027-01-04")
        self.assertEqual(things_date(132847488), "2027-01-15")  # observed live
        self.assertIsNone(things_date(None))


class ProjectServiceTests(unittest.TestCase):
    def make(self, allowed=True, readback=None):
        from things3_everywhere.service import ThingsService
        sent = []
        state = {"kind": "project", "id": "Project-a", "name": "Launch", "tags": [], "status": "open",
                 "area_id": None, "deadline": None, "notes": ""}

        class Transport:
            def _validate_project_target(self, payload):
                return None, None, {"total": 3, "tasks": 3, "open_tasks": 2, "headings": 0, "repeating": 0}

        class Adapter:
            transport = Transport()

            def get_collection(self, kind, id, include_notes=False):
                return dict(state)

            def update_project(self, id, fields, status, parent, execution):
                sent.append((id, fields, status, parent))
                for key, value in fields.items():
                    if key != "when":
                        state["name" if key == "title" else key] = value
                if readback:
                    state.update(readback)
                return id

        class Policy:
            def preview_blocker(self, capability):
                self.capability = capability
                return None if allowed else "READ_ONLY"

            def require(self, execution):
                if not allowed:
                    raise BridgeError("READ_ONLY", "no")

        return ThingsService(Adapter(), Policy()), sent

    def test_preview_reports_open_tasks_and_sends_nothing(self):
        service, sent = self.make()
        result = service.update_project("Project-a", {"status": "completed"})
        self.assertEqual((result["outcome"], result["execution_blockers"], sent), ("preview", [], []))
        self.assertEqual(result["contents"]["open_tasks"], 2)
        self.assertIn("also marks every open task", result["semantics"])
        self.assertEqual(service.policy.capability, "complete_projects")
        blocked = service.update_project("Project-a", {"title": "a", "notes": "b"})
        self.assertIn("SINGLE_FIELD_REQUIRED", blocked["execution_blockers"])

    def test_execute_sends_once_and_reads_back(self):
        service, sent = self.make()
        result = service.update_project("Project-a", {"title": "Launch v2"}, "execute")
        self.assertEqual((result["outcome"], result["project"]["name"]), ("verified", "Launch v2"))
        self.assertEqual(sent, [("Project-a", {"title": "Launch v2"}, "open", {"area_id": None})])

    def test_readback_mismatch_is_unverified(self):
        service, sent = self.make(readback={"name": "Something else"})
        with self.assertRaises(BridgeError) as caught:
            service.update_project("Project-a", {"title": "Launch v2"}, "execute")
        self.assertEqual(caught.exception.code, "WRITE_UNVERIFIED")
        self.assertEqual(len(sent), 1)

    def test_closed_projects_only_reopen(self):
        service, sent = self.make()
        service.update_project("Project-a", {"status": "completed"}, "execute")
        with self.assertRaises(BridgeError) as caught:
            service.update_project("Project-a", {"title": "x"}, "execute")
        self.assertEqual(caught.exception.code, "PROJECT_STATE_INELIGIBLE")
        self.assertEqual(service.update_project("Project-a", {"status": "open"}, "execute")["outcome"], "verified")

    def test_unauthorized_sends_nothing(self):
        service, sent = self.make(allowed=False)
        with self.assertRaises(BridgeError):
            service.update_project("Project-a", {"title": "x"}, "execute")
        self.assertEqual(sent, [])


class ClosedProjectReadTests(unittest.TestCase):
    """Things leaves logged projects out of its projects list; reads fall back to the exact reference."""

    def adapter(self, open_read):
        from things3_everywhere.adapter import ThingsAppleScriptAdapter
        calls = []
        row = {"kind": "project", "id": "Project-a", "name": "Launch", "tags": [], "status": "completed",
               "area_id": None, "deadline": None, "notes": ""}

        class Transport:
            def call(self, operation, payload):
                calls.append((operation, payload))
                if operation == "get_collection":
                    if open_read is not None:
                        raise BridgeError(open_read, "no")
                    return {"ok": True, "collection": dict(row, status="open")}
                return {"ok": True, "collection": row}

        adapter = ThingsAppleScriptAdapter.__new__(ThingsAppleScriptAdapter)
        adapter.transport = Transport()
        return adapter, calls

    def test_logged_project_is_read_by_exact_reference(self):
        adapter, calls = self.adapter("ITEM_KIND_UNSUPPORTED")
        self.assertEqual(adapter.get_project_any("Project-a", include_notes=True)["status"], "completed")
        self.assertEqual([c[0] for c in calls], ["get_collection", "get_closed_project"])
        self.assertEqual(calls[1][1], {"id": "Project-a", "include_notes": True})

    def test_open_project_and_other_errors_do_not_fall_back(self):
        adapter, calls = self.adapter(None)
        self.assertEqual(adapter.get_project_any("Project-a", include_notes=True)["status"], "open")
        adapter, calls = self.adapter("PERMISSION_DENIED")
        with self.assertRaises(BridgeError):
            adapter.get_project_any("Project-a", include_notes=True)
        self.assertEqual([c[0] for c in calls], ["get_collection"])

    def test_transport_validates_the_closed_read(self):
        transport = AppleScriptTransport(FakePolicy(), run=lambda *a, **k: None, preflight=lambda: {})
        for payload in ({"id": "Project-a"}, {"id": "bad id", "include_notes": False}, {"id": "P", "include_notes": "yes"}):
            with self.subTest(payload=payload):
                with self.assertRaises(BridgeError):
                    transport.call("get_closed_project", payload)

    def test_script_reference_is_exact_and_closed_only(self):
        script = SCRIPT.read_text()
        handler = script.split("on closedProjectDetails(request)")[1].split("end closedProjectDetails")[0]
        self.assertIn("project id targetID", handler)
        self.assertIn("if status of targetCollection is open then error number 7121", handler)
        edit = script.split('operation is "mutate_project"')[1].split('operation is "delete_existing"')[0]
        self.assertIn('if (count of found) is 0 and expectedStatus is not "open" then', edit)


class ChecklistTests(unittest.TestCase):
    def setUp(self):
        self.store = Path(tempfile.mkdtemp()) / "main.sqlite"
        make_store(self.store)
        write(self.store, "Task-a")
        write(self.store, "Project-a", type=1)
        write(self.store, "Trashed-task", trashed=1)
        with closing(sqlite3.connect(self.store)) as db:
            db.executemany('INSERT INTO TMChecklistItem (uuid, task, title, status, "index") VALUES (?, ?, ?, ?, ?)',
                           [("Item-2", "Task-a", "Pack", 3, 1), ("Item-1", "Task-a", "Buy", 0, 0)])
            db.commit()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)
        from things3_everywhere.service import ThingsService

        class Adapter:
            transport = None
        self.service = ThingsService(Adapter(), SessionPolicy({}))

    def test_items_in_order_with_status(self):
        result = self.service.get_checklist("Task-a")
        self.assertEqual(result["items"], [{"id": "Item-1", "title": "Buy", "status": "open"},
                                           {"id": "Item-2", "title": "Pack", "status": "completed"}])
        self.assertEqual((result["count"], result["writable"]), (2, False))
        self.assertEqual(self.service.get_checklist("Project-a" if False else "Task-a")["source"], "native_store_read_only")

    def test_refusals(self):
        for id, code in (("Missing", "NOT_FOUND"), ("Project-a", "ITEM_KIND_UNSUPPORTED"), ("Trashed-task", "IN_TRASH")):
            with self.subTest(id=id):
                with self.assertRaises(BridgeError) as caught:
                    self.service.get_checklist(id)
                self.assertEqual(caught.exception.code, code)

    def test_dispatch_through_the_tool(self):
        body, failed = dispatch(self.service, "things_get_checklist", {"id": "Task-a"})
        self.assertFalse(failed)
        self.assertEqual(body["count"], 2)


class ProjectContractTests(unittest.TestCase):
    def test_script_has_a_fixed_project_handler(self):
        script = SCRIPT.read_text()
        handler = script.split('operation is "mutate_project"')[1].split('operation is "delete_existing"')[0]
        self.assertIn("projects whose id is targetID", handler)
        self.assertNotIn("empty trash", handler)
        self.assertNotIn("delete targetItem", handler)

    def test_capabilities_are_separate_and_named_only(self):
        for name in ("edit_projects", "complete_projects", "cancel_projects", "reopen_projects"):
            self.assertIn(name, CAPABILITIES)
        self.assertEqual(mutation_capability("things_update_project", {"fields": {"when": "2027-01-04"}}), "edit_projects")
        self.assertEqual(mutation_capability("things_update_project", {"fields": {"status": "canceled"}}), "cancel_projects")
        legacy = SessionPolicy({"THINGS_ALLOW_WRITES": "true"})
        self.assertFalse({"edit_projects", "complete_projects"} & legacy.capabilities)

    def test_tool_schema_rejects_task_only_fields(self):
        names = {d["name"] for d in TOOL_DEFINITIONS}
        self.assertTrue({"things_update_project", "things_get_checklist"} <= names)
        with self.assertRaises(BridgeError):
            validate_call("things_update_project", {"id": "Project-a", "fields": {"project_id": "Other"}})
        validate_call("things_update_project", {"id": "Project-a", "fields": {"deadline": None}})

    def test_plan_summaries_name_the_effect(self):
        preview = {"project": {"name": "Launch"}, "contents": {"open_tasks": 3}}
        describe = lambda fields: assistant.describe(None, "things_update_project", {"id": "P", "fields": fields}, preview)
        self.assertEqual(describe({"status": "completed"}), 'Complete project "Launch" and its 3 open tasks')
        self.assertEqual(describe({"status": "open"}), 'Reopen project "Launch"')
        self.assertEqual(describe({"title": "Launch v2"}), 'Update project "Launch": rename to "Launch v2"')
        self.assertEqual(describe({"deadline": None}), 'Update project "Launch": clear deadline')
        self.assertIn("things_update_project", assistant.WRITE_TOOLS)


if __name__ == "__main__":
    unittest.main()
