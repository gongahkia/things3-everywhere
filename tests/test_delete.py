"""Deleting tasks and projects: moved to Things' Trash, checked against a synthetic native store.

No Things access: a temporary SQLite file with the reviewed schema stands in for the
local store, and an injected runner stands in for osascript.
"""

from contextlib import closing
import json
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from things3_everywhere import assistant
from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import CHECKLIST_TYPES, ORDINARY_MARKERS, TASK_TYPES, NativeObserver
from things3_everywhere.permissions import CAPABILITIES, mutation_capability
from things3_everywhere.transport import SCRIPT, AppleScriptTransport

from test_assistant_approval import SoftwareApprover
from things3_everywhere.local_approval import Approvals
from temp_support import temp_folder


def make_store(path):
    columns = ", ".join(f'"{name}" {kind}' for name, kind in TASK_TYPES.items() if name != "uuid")
    checklist = ", ".join(f'"{name}" {kind}' for name, kind in CHECKLIST_TYPES.items())
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(f"CREATE TABLE TMTask (uuid TEXT PRIMARY KEY, {columns})")
        db.execute(f"CREATE TABLE TMChecklistItem ({checklist})")
        db.commit()


def write(path, uuid, **fields):
    base = dict(ORDINARY_MARKERS, type=0, status=0, trashed=0, start=0)
    del base["has_rule"]
    record = dict(base, uuid=uuid, **fields)
    with closing(sqlite3.connect(path)) as db:
        db.execute("INSERT INTO TMTask (" + ", ".join('"%s"' % key for key in record) + ") VALUES ("
                   + ", ".join("?" for _ in record) + ")",
                   tuple(record.values()))
        db.commit()


def trash(path, uuid):
    with closing(sqlite3.connect(path)) as db:
        db.execute("UPDATE TMTask SET trashed=1 WHERE uuid=?", (uuid,))
        db.commit()


class FakePolicy:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.dispatched = []

    def require(self, execution):
        if execution != "execute" or not self.allowed:
            raise BridgeError("READ_ONLY", "no")

    def dispatch(self, capability):
        if not self.allowed:
            raise BridgeError("READ_ONLY", "no")
        self.dispatched.append(capability)
        return True


class DeleteTransportTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_folder(self)
        self.store = self.folder / "main.sqlite"
        make_store(self.store)
        write(self.store, "Task-a")
        write(self.store, "Project-a", type=1)
        write(self.store, "Heading-a", type=2, project="Project-a")
        write(self.store, "In-project", project="Project-a")
        write(self.store, "Under-heading", heading="Heading-a")
        write(self.store, "Done-in-project", project="Project-a", status=3)
        write(self.store, "Old-trashed", project="Project-a", trashed=1)
        write(self.store, "Repeating", rt1_recurrenceRule=b"rule")
        self.scripts = []
        self.trash_on_run = True
        self.reply = None
        self.policy = FakePolicy()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_script(self, args, *, input, env, **_):
        request = json.loads(input)
        self.scripts.append((request, env["THINGS_ALLOW_WRITES"]))
        if self.trash_on_run:
            trash(self.store, request["id"])
        reply = self.reply or {"ok": True, "id": request["id"]}
        return subprocess.CompletedProcess(args, 0, json.dumps(reply).encode(), b"")

    def transport(self):
        return AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {})

    def delete(self, id, kind="task", status="open", parent=None):
        if parent is None:
            parent = {"project_id": None, "area_id": None} if kind == "task" else {"area_id": None}
        return self.transport().call("delete_existing", {
            "id": id, "kind": kind, "status": status, "parent_context": parent, "execution": "execute"})

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_deletes_exact_task_once_and_confirms_it_is_in_trash(self):
        self.assertEqual(self.delete("Task-a"), {"ok": True, "id": "Task-a"})
        self.assertEqual(len(self.scripts), 1)
        self.assertEqual(self.scripts[0][0]["operation"], "delete_existing")
        self.assertEqual(self.scripts[0][1], "true")
        self.assertEqual(self.policy.dispatched, ["delete_tasks"])

    def test_task_in_project_and_under_heading_need_their_exact_project(self):
        self.delete("In-project", parent={"project_id": "Project-a", "area_id": None})
        self.delete("Under-heading", parent={"project_id": "Project-a", "area_id": None})
        self.error("TASK_STATE_CHANGED", lambda: self.delete("Done-in-project", status="completed"))

    def test_project_delete_uses_its_own_capability(self):
        self.delete("Project-a", kind="project")
        self.assertEqual(self.policy.dispatched, ["delete_projects"])

    def test_nothing_is_sent_when_preconditions_fail(self):
        self.trash_on_run = False
        cases = [
            ("IN_TRASH", lambda: self.delete("Old-trashed", parent={"project_id": "Project-a", "area_id": None})),
            ("NOT_FOUND", lambda: self.delete("Missing")),
            ("RECURRENCE_UNSAFE", lambda: self.delete("Repeating")),
            ("TASK_STATE_CHANGED", lambda: self.delete("Task-a", status="completed")),
            ("TASK_STATE_CHANGED", lambda: self.delete("Task-a", parent={"project_id": "Project-a", "area_id": None})),
            ("TASK_STATE_CHANGED", lambda: self.delete("Project-a", kind="project", parent={"area_id": "Area-x"})),
        ]
        for code, action in cases:
            with self.subTest(code=code):
                self.error(code, action)
        self.assertEqual(self.scripts, [])
        self.assertEqual(self.policy.dispatched, [])

    def test_project_containing_a_repeating_task_is_refused(self):
        write(self.store, "Repeating-child", project="Project-a", rt1_repeatingTemplate="Repeating", leavesTombstone=1)
        self.error("RECURRENCE_UNSAFE", lambda: self.delete("Project-a", kind="project"))
        self.assertEqual(self.scripts, [])

    def test_a_copy_can_be_deleted_if_its_schedule_survives(self):
        for tombstone in (0, 1):
            write(self.store, f"Copy-{tombstone}", rt1_repeatingTemplate="Repeating", leavesTombstone=tombstone)
            self.delete(f"Copy-{tombstone}")
        write(self.store, "Copy-c", rt1_repeatingTemplate="Repeating", leavesTombstone=1)
        run = self.run_script

        def also_stops_the_schedule(*args, **kwargs):
            with closing(sqlite3.connect(self.store)) as db:
                db.execute("UPDATE TMTask SET rt1_recurrenceRule=NULL WHERE uuid='Repeating'")
                db.commit()
            return run(*args, **kwargs)
        self.run_script = also_stops_the_schedule
        self.error("WRITE_UNVERIFIED", lambda: self.delete("Copy-c"))

    def test_unauthorized_delete_never_runs_the_script(self):
        self.policy.allowed = False
        self.error("READ_ONLY", lambda: self.delete("Task-a"))
        self.assertEqual(self.scripts, [])

    def test_acknowledged_but_not_in_trash_is_unverified_never_retried(self):
        self.trash_on_run = False
        error = self.error("WRITE_UNVERIFIED", lambda: self.delete("Task-a"))
        self.assertEqual(error.outcome, "accepted_unverified")
        self.assertEqual(len(self.scripts), 1)

    def test_mismatched_acknowledgment_is_unverified(self):
        self.reply = {"ok": True, "id": "Task-b"}
        self.error("WRITE_UNVERIFIED", lambda: self.delete("Task-a"))
        self.assertEqual(len(self.scripts), 1)

    def test_failure_after_dispatch_started_is_uncertain(self):
        self.trash_on_run = False
        self.reply = {"ok": False, "error_number": 7121, "write_started": True}
        error = self.error("TASK_STATE_CHANGED", lambda: self.delete("Task-a"))
        self.assertEqual(error.outcome, "unknown")  # never "not_attempted" once the write started
        self.assertEqual(len(self.scripts), 1)

    def test_completed_items_can_be_deleted(self):
        write(self.store, "Done-task", status=3)
        write(self.store, "Done-project", type=1, status=3)
        self.delete("Done-task", status="completed")
        self.delete("Done-project", kind="project", status="completed")
        self.assertEqual([request["status"] for request, _ in self.scripts], ["completed", "completed"])

    def test_things_refusing_the_delete_is_not_reported_as_a_missing_task(self):
        self.trash_on_run = False
        self.reply = {"ok": False, "error_number": -1728, "write_started": True}
        error = self.error("SCRIPT_FAILED", lambda: self.delete("Task-a"))
        self.assertEqual(error.outcome, "unknown")
        self.assertIn("Trash", error.message)
        self.assertEqual(len(self.scripts), 1)

    def test_invalid_arguments_rejected_before_any_read(self):
        transport = self.transport()
        for payload in (
            {"id": "Task-a", "kind": "area", "status": "open", "parent_context": {"area_id": None}, "execution": "execute"},
            {"id": "Task-a", "kind": "task", "status": "open", "parent_context": {"area_id": None}, "execution": "execute"},
            {"id": "Task-a", "kind": "task", "status": "open", "parent_context": {"project_id": None, "area_id": None},
             "execution": "execute", "empty_trash": True},
        ):
            with self.subTest(payload=payload), self.assertRaises(BridgeError):
                transport.call("delete_existing", payload)
        self.assertEqual(self.scripts, [])

    def test_project_contents_counts_untrashed_children_and_headed_tasks(self):
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual(db.project_contents("Project-a"),
                             {"total": 4, "tasks": 3, "open_tasks": 2, "headings": 1, "repeating": 0})


class DeleteScriptTests(unittest.TestCase):
    def test_script_only_moves_to_trash_and_never_empties_it(self):
        source = SCRIPT.read_text()
        self.assertIn('if operation is "delete_existing" then', source)
        self.assertNotIn("empty trash", source.lower())
        handler = source.split('if operation is "delete_existing" then', 1)[1].split("end if\n    if operation is", 1)[0]
        self.assertIn('THINGS_ALLOW_WRITES', handler)
        self.assertIn('delete targetItem', handler)

    def test_logged_items_use_exact_references_and_are_rechecked(self):
        handler = SCRIPT.read_text().split('if operation is "delete_existing" then', 1)[1].split("delete targetItem", 1)[0]
        for reference in ("set targetItem to to do id targetID", "set found to {project id targetID}"):
            self.assertIn(reference, handler)
            after = handler.split(reference, 1)[1]
            self.assertIn("isEqualToDictionary:expectedParent", after)
            self.assertIn("(id of targetItem) is not targetID or (status of targetItem as text) is not expectedStatus", after)
        self.assertEqual(handler.count('expectedStatus is not "open"'), 2)

    def test_closed_items_move_to_the_trash_list_by_id(self):
        handler = SCRIPT.read_text().split('if operation is "delete_existing" then', 1)[1].split('operation is "inspect_trash"', 1)[0]
        opened, closed = handler.split('if expectedStatus is "open" then', 1)[1].split("else", 1)
        self.assertIn("delete targetItem", opened)
        self.assertIn('set trashList to list id "TMTrashListSource"', closed)
        self.assertIn("move targetItem to trashList", closed)
        self.assertNotIn("delete targetItem", closed)

    def test_delete_capabilities_are_separate_from_everything_else(self):
        self.assertIn("delete_tasks", CAPABILITIES)
        self.assertIn("delete_projects", CAPABILITIES)
        self.assertEqual(mutation_capability("things_delete_task", {"id": "a"}), "delete_tasks")
        self.assertEqual(mutation_capability("things_delete_project", {"id": "a"}), "delete_projects")


class DeleteServiceTests(unittest.TestCase):
    """Service and plan behaviour with a stub adapter; the transport is covered above."""

    def make(self, allowed=True):
        from things3_everywhere.service import ThingsService
        from things3_everywhere.model import Task
        sent = []

        class Transport:
            def _validate_delete_target(self, payload):
                return None, None, ({"total": 2, "tasks": 1, "open_tasks": 1, "headings": 1, "repeating": 0}
                                    if payload["kind"] == "project" else None)

        class Adapter:
            transport = Transport()

            def get_task_with_parent(self, id, include_notes=True):
                return (Task(id=id, title="Old idea", notes=None, tags=[], deadline=None, status="open"),
                        {"project_id": None, "area_id": None})

            def get_collection(self, kind, id, include_notes=False):
                return {"kind": "project", "id": id, "name": "Old project", "tags": [], "status": "open",
                        "area_id": None, "deadline": None}

            def delete_item(self, *args):
                sent.append(args)
                return args[0]

        class Policy:
            def preview_blocker(self, capability):
                return None if allowed else "READ_ONLY"

            def require(self, execution):
                if not allowed:
                    raise BridgeError("READ_ONLY", "no")

        return ThingsService(Adapter(), Policy()), sent

    def test_preview_names_the_item_and_sends_nothing(self):
        service, sent = self.make()
        task = service.delete_task("Task-a")
        self.assertEqual((task["outcome"], task["mutated"], task["execution_blockers"]), ("preview", False, []))
        self.assertIn("Put Back", task["semantics"])
        project = service.delete_project("Project-a")
        self.assertEqual(project["contents"]["tasks"], 1)
        self.assertEqual(sent, [])
        self.assertEqual(assistant.describe(service, "things_delete_project", {"id": "Project-a"}, project),
                         "Delete project \"Old project\", with 1 task and 1 heading inside (moves to Things' Trash)")
        self.assertEqual(assistant.describe(service, "things_delete_task", {"id": "Task-a"}, task),
                         "Delete task \"Old idea\" (moves to Things' Trash)")

    def test_logged_project_is_read_through_the_fallback(self):
        service, sent = self.make()
        service.adapter.get_project_any = lambda id: {
            "kind": "project", "id": id, "name": "Done", "tags": [], "status": "completed", "area_id": None, "deadline": None}
        self.assertEqual(service.delete_project("Project-a", "execute")["outcome"], "verified")
        self.assertEqual(sent, [("Project-a", "project", "completed", {"area_id": None}, "execute")])

    def test_execute_sends_once_and_reports_trash(self):
        service, sent = self.make()
        result = service.delete_task("Task-a", "execute")
        self.assertEqual((result["outcome"], result["location"]), ("verified", "trash"))
        self.assertEqual(len(sent), 1)

    def test_execute_without_authorization_sends_nothing(self):
        service, sent = self.make(allowed=False)
        with self.assertRaises(BridgeError):
            service.delete_task("Task-a", "execute")
        self.assertEqual(sent, [])
        self.assertEqual(service.delete_task("Task-a")["execution_blockers"], ["READ_ONLY"])


class DeleteApprovalTests(unittest.TestCase):
    def test_sessions_cover_delete_only_when_named(self):
        approvals = Approvals(SoftwareApprover(), folder=temp_folder(self), clock=lambda: 1_000_000.0)
        approvals.start_session(["create_tasks"], 5)
        self.assertFalse(approvals.session_covers(["delete_tasks"]))
        approvals.start_session(["create_tasks", "delete_tasks"], 5)
        self.assertTrue(approvals.session_covers(["delete_tasks"]))
        self.assertFalse(approvals.session_covers(["delete_projects"]))

    def test_legacy_write_flag_does_not_include_delete(self):
        from things3_everywhere.permissions import SessionPolicy
        legacy = SessionPolicy({'THINGS_ALLOW_WRITES': 'true'})
        self.assertNotIn('delete_tasks', legacy.capabilities)
        self.assertIn('complete_tasks', legacy.capabilities)
        named = SessionPolicy({'THINGS_PERMISSION_PROFILE': 'trusted-session',
                               'THINGS_WRITE_CAPABILITIES': 'delete_tasks'})
        self.assertEqual(named.capabilities, {'delete_tasks'})
        self.assertIn('delete_projects', SessionPolicy({}).ceiling)  # interactive: per-request approval

    def test_delete_tools_are_plannable_writes(self):
        self.assertIn("things_delete_task", assistant.WRITE_TOOLS)
        self.assertIn("things_delete_project", assistant.WRITE_TOOLS)


if __name__ == "__main__":
    unittest.main()
