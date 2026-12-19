"""Putting items back from Things' Trash, and clear IN_TRASH errors, against a synthetic store.

No Things access: a temporary SQLite file stands in for the local store and an injected
runner stands in for osascript (it clears the Trash marker the way Things' move does).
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
from things3_everywhere.native_observer import NativeObserver, trash_error
from things3_everywhere.permissions import CAPABILITIES, SessionPolicy, mutation_capability
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import SCRIPT, AppleScriptTransport

from test_delete import FakePolicy, make_store, write


def set_trashed(path, uuid, value, **fields):
    with closing(sqlite3.connect(path)) as db:
        db.execute("UPDATE TMTask SET trashed=? WHERE uuid=?", (value, uuid))
        for key, field in fields.items():
            db.execute(f"UPDATE TMTask SET {key}=? WHERE uuid=?", (field, uuid))
        db.commit()


class RestoreTransportTests(unittest.TestCase):
    def setUp(self):
        self.store = Path(tempfile.mkdtemp()) / "main.sqlite"
        make_store(self.store)
        write(self.store, "Inbox-task", trashed=1, start=0)
        write(self.store, "Anytime-task", trashed=1, start=1)
        write(self.store, "Project-a", type=1, start=1)
        write(self.store, "In-project", trashed=1, start=1, project="Project-a")
        write(self.store, "Trashed-project", type=1, start=1, trashed=1)
        write(self.store, "Hidden-child", start=1, project="Trashed-project")
        write(self.store, "Live-task", start=0)
        write(self.store, "Someday-task", trashed=1, start=2)
        write(self.store, "Scheduled", trashed=1, start=1, startDate=132000000)
        write(self.store, "Reminder", trashed=1, start=1, reminderTime=36000)
        write(self.store, "In-area", trashed=1, start=1, area="Area-a")
        write(self.store, "Completed", trashed=1, start=1, status=3)
        write(self.store, "Repeating", trashed=1, start=1, rt1_recurrenceRule=b"rule")
        write(self.store, "Closed-project", type=1, start=1, status=3)
        write(self.store, "In-closed", trashed=1, start=1, project="Closed-project")
        self.scripts = []
        self.untrash = True
        self.move_out_of_project = False
        self.reply = None
        self.policy = FakePolicy()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_script(self, args, *, input, env, **_):
        request = json.loads(input)
        self.scripts.append((request, env["THINGS_ALLOW_WRITES"]))
        if request["operation"] == "inspect_trash":
            reply = {"ok": True, "id": request["id"], "name": "Synthetic " + request["kind"]}
        else:
            if self.untrash:
                set_trashed(self.store, request["id"], 0,
                            **({"project": None} if self.move_out_of_project else {}))
            reply = self.reply or {"ok": True, "id": request["id"]}
        return subprocess.CompletedProcess(args, 0, json.dumps(reply).encode(), b"")

    def transport(self):
        return AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {})

    def restore(self, id, kind="task", destination=None):
        transport = self.transport()
        if destination is None:
            destination = transport._validate_restore_target(id, kind)[3]
        return transport.call("restore_existing", {"id": id, "kind": kind, "list": destination, "execution": "execute"})

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_original_place_decides_the_list(self):
        transport = self.transport()
        for id, kind, expected in (("Inbox-task", "task", "Inbox"), ("Anytime-task", "task", "Anytime"),
                                   ("In-project", "task", "Anytime"), ("Trashed-project", "project", "Anytime")):
            with self.subTest(id=id):
                self.assertEqual(transport._validate_restore_target(id, kind)[3], expected)

    def test_restores_exactly_once_and_confirms_original_place(self):
        for id, kind, capability in (("Inbox-task", "task", "restore_tasks"), ("In-project", "task", "restore_tasks"),
                                     ("Trashed-project", "project", "restore_projects")):
            with self.subTest(id=id):
                self.assertEqual(self.restore(id, kind), {"ok": True, "id": id})
                self.assertEqual(self.policy.dispatched[-1], capability)
                self.assertEqual(self.scripts[-1][1], "true")
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual(db.task("In-project")["project"], "Project-a")
            self.assertEqual(db.trash_state("Hidden-child")[0], "not_trashed")

    def test_unsupported_items_are_refused_before_anything_is_sent(self):
        cases = [
            ("NOT_IN_TRASH", "Live-task", "task"), ("NOT_FOUND", "Missing", "task"),
            ("IN_TRASH", "Hidden-child", "task"), ("ITEM_KIND_UNSUPPORTED", "Inbox-task", "project"),
            ("RESTORE_UNSUPPORTED", "Someday-task", "task"), ("RESTORE_UNSUPPORTED", "Scheduled", "task"),
            ("RESTORE_UNSUPPORTED", "Reminder", "task"), ("RESTORE_UNSUPPORTED", "In-area", "task"),
            ("RESTORE_UNSUPPORTED", "Completed", "task"), ("RESTORE_UNSUPPORTED", "In-closed", "task"),
            ("RECURRENCE_UNSAFE", "Repeating", "task"),
        ]
        for code, id, kind in cases:
            with self.subTest(id=id):
                self.error(code, lambda: self.restore(id, kind, destination="Anytime"))
        self.assertEqual(self.scripts, [])
        self.assertEqual(self.policy.dispatched, [])

    def test_wrong_destination_and_unauthorized_never_run(self):
        self.error("TASK_STATE_CHANGED", lambda: self.restore("Inbox-task", destination="Anytime"))
        self.error("INVALID_INPUT", lambda: self.restore("Inbox-task", destination="Someday"))
        self.policy.allowed = False
        self.error("READ_ONLY", lambda: self.restore("Inbox-task"))
        self.assertEqual(self.scripts, [])

    def test_unconfirmed_or_displaced_restore_is_unverified(self):
        self.untrash = False
        self.assertEqual(self.error("WRITE_UNVERIFIED", lambda: self.restore("Inbox-task")).outcome, "accepted_unverified")
        self.untrash, self.move_out_of_project = True, True
        self.error("WRITE_UNVERIFIED", lambda: self.restore("In-project"))
        self.assertEqual(len(self.scripts), 2)

    def test_inspect_trash_is_a_read_with_a_strict_reply(self):
        transport = self.transport()
        self.assertEqual(transport.call("inspect_trash", {"id": "Inbox-task", "kind": "task"})["name"], "Synthetic task")
        self.assertEqual(self.scripts[-1][1], "false")
        self.reply = None
        broken = AppleScriptTransport(self.policy, preflight=lambda: {}, run=lambda args, **_: subprocess.CompletedProcess(
            args, 0, json.dumps({"ok": True, "id": "Other", "name": "x"}).encode(), b""))
        self.error("INVALID_RESPONSE", lambda: broken.call("inspect_trash", {"id": "Inbox-task", "kind": "task"}))

    def test_in_trash_errors_name_the_way_back(self):
        direct = trash_error("Inbox-task")
        self.assertEqual(direct.code, "IN_TRASH")
        self.assertIn("things_restore_task", direct.message)
        self.assertIn("things_restore_project", trash_error("Trashed-project").message)
        hidden = trash_error("Hidden-child")
        self.assertIn("Trashed-project", hidden.message)
        self.assertIsNone(trash_error("Live-task"))
        self.assertIsNone(trash_error("Missing"))

    def test_dispatch_replaces_generic_refusals_for_trashed_items(self):
        class Service:
            adapter = None

            def get_task(self, id, **_):
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "Target is not a verified ordinary task.")

        body, failed = dispatch(Service(), "things_get_task", {"id": "Hidden-child"})
        self.assertTrue(failed)
        self.assertEqual(body["error"]["code"], "IN_TRASH")
        body, _ = dispatch(Service(), "things_get_task", {"id": "Live-task"})
        self.assertEqual(body["error"]["code"], "ITEM_KIND_UNSUPPORTED")


class RestoreContractTests(unittest.TestCase):
    def test_script_moves_only_to_fixed_lists_from_trash(self):
        source = SCRIPT.read_text()
        handler = source.split('else if operation is "inspect_trash" or operation is "restore_existing" then', 1)[1]
        handler = handler.split('else if operation is "inspect_move" then', 1)[0]
        self.assertIn('to dos of list "Trash" whose id is targetID', handler)
        self.assertIn('THINGS_ALLOW_WRITES', handler)
        self.assertIn('move targetItem to list destination', handler)
        self.assertNotIn("empty trash", source.lower())

    def test_restore_capabilities_tools_and_legacy_scope(self):
        self.assertIn("restore_tasks", CAPABILITIES)
        self.assertEqual(mutation_capability("things_restore_project", {"id": "a"}), "restore_projects")
        names = {d["name"] for d in TOOL_DEFINITIONS}
        self.assertTrue({"things_restore_task", "things_restore_project"} <= names)
        self.assertNotIn("restore_tasks", SessionPolicy({"THINGS_ALLOW_WRITES": "true"}).capabilities)
        self.assertIn("things_restore_task", assistant.WRITE_TOOLS)

    def test_plan_summary_names_item_and_destination(self):
        preview = {"task": {"id": "a", "title": "Buy milk"}, "restored_to": "Inbox"}
        self.assertEqual(assistant.describe(None, "things_restore_task", {"id": "a"}, preview),
                         'Put back task "Buy milk" from Trash to Inbox')
        preview = {"project": {"id": "p", "name": "Trip"}, "restored_to": "Anytime"}
        self.assertEqual(assistant.describe(None, "things_restore_project", {"id": "p"}, preview),
                         'Put back project "Trip" from Trash to Anytime')


if __name__ == "__main__":
    unittest.main()
