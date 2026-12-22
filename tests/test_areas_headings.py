"""Area edits, moving tasks and projects between areas, and headings, against a synthetic store.

No Things access: a temporary SQLite file stands in for the local store and an injected
runner stands in for osascript, changing the store the way Things was observed to.
"""

from contextlib import closing
import json
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from things3_everywhere import assistant
from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver
from things3_everywhere.permissions import CAPABILITIES, SessionPolicy, mutation_capability
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch, validate_call
from things3_everywhere.transport import SCRIPT, AppleScriptTransport
from things3_everywhere.url_creation import CallbackAddress, prepare_add

from test_delete import FakePolicy, make_store, write
from temp_support import temp_folder


def run_sql(path, sql, *args):
    with closing(sqlite3.connect(path)) as db:
        db.execute(sql, args)
        db.commit()


class Store(unittest.TestCase):
    def setUp(self):
        self.store = temp_folder(self) / "main.sqlite"
        make_store(self.store)
        with closing(sqlite3.connect(self.store)) as db:
            db.execute('ALTER TABLE TMTask ADD COLUMN title TEXT')
            db.execute('ALTER TABLE TMTask ADD COLUMN "index" INTEGER')
            db.execute("CREATE TABLE TMArea (uuid TEXT PRIMARY KEY, title TEXT)")
            db.executemany("INSERT INTO TMArea VALUES (?, ?)", [("Area-a", "Home"), ("Area-b", "Work")])
            db.commit()
        write(self.store, "Project-a", type=1, start=1, title="Launch")
        write(self.store, "Filed-project", type=1, start=1, area="Area-a")
        write(self.store, "Inbox-task", start=0)
        write(self.store, "Filed-task", start=1, area="Area-a")
        write(self.store, "Project-task", start=1, project="Project-a")
        write(self.store, "Heading-b", type=2, project="Project-a", title="Later", index=2)
        write(self.store, "Heading-a", type=2, project="Project-a", title="First", index=1)
        write(self.store, "Under-a", start=1, heading="Heading-a")
        write(self.store, "Under-a-done", start=1, heading="Heading-a", status=3)
        write(self.store, "Closed-project", type=1, start=1, status=3)
        write(self.store, "Heading-closed", type=2, project="Closed-project", title="Old")
        write(self.store, "Repeating-project", type=1, start=1)
        write(self.store, "Repeater", start=1, project="Repeating-project", rt1_recurrenceRule=b"rule")
        write(self.store, "Heading-repeating", type=2, project="Repeating-project", title="R")
        self.scripts = []
        self.effect = self.things_effect
        self.policy = FakePolicy()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def things_effect(self, request):
        fields = request.get("fields", {})
        if request["operation"] == "mutate_area" and "title" in fields:
            run_sql(self.store, "UPDATE TMArea SET title=? WHERE uuid=?", fields["title"], request["id"])
        elif "project_id" in fields:
            run_sql(self.store, "UPDATE TMTask SET project=?, area=NULL, start=MAX(start, 1) WHERE uuid=?",
                    fields["project_id"], request["id"])
        elif "area_id" in fields:
            run_sql(self.store, "UPDATE TMTask SET area=?, start=1 WHERE uuid=?", fields["area_id"], request["id"])

    def run_script(self, args, *, input, env, **_):
        request = json.loads(input)
        self.scripts.append((request, env["THINGS_ALLOW_WRITES"]))
        if self.effect:
            self.effect(request)
        return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "id": request["id"]}).encode(), b"")

    def transport(self):
        return AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {})

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class AreaEditTests(Store):
    def rename(self, id, title):
        return self.transport().call("mutate_area", {"id": id, "fields": {"title": title}, "execution": "execute"})

    def test_rename_sends_once_and_is_confirmed(self):
        self.assertEqual(self.rename("Area-a", "House"), {"ok": True, "id": "Area-a"})
        self.assertEqual(self.policy.dispatched, ["edit_areas"])
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual(db.area("Area-a")["title"], "House")

    def test_names_must_stay_unique_and_area_must_exist(self):
        self.error("AREA_NAME_EXISTS", lambda: self.rename("Area-a", "work"))
        self.error("NOT_FOUND", lambda: self.rename("Area-z", "Elsewhere"))
        self.assertEqual(self.scripts, [])

    def test_unconfirmed_rename_is_unverified(self):
        self.effect = None
        error = self.error("WRITE_UNVERIFIED", lambda: self.rename("Area-a", "House"))
        self.assertEqual(error.public()["outcome"], "accepted_unverified")

    def test_one_field_and_known_fields_only(self):
        transport = self.transport()
        for fields in ({"title": "a", "tags": []}, {"notes": "n"}, {}):
            with self.assertRaises(BridgeError):
                transport.call("mutate_area", {"id": "Area-a", "fields": fields, "execution": "execute"})
        self.assertEqual(self.scripts, [])


class AreaMoveTests(Store):
    def move_project(self, id, area, current=None):
        return self.transport().call("mutate_project", {"id": id, "fields": {"area_id": area}, "status": "open",
                                                        "parent_context": {"area_id": current}, "execution": "execute"})

    def move_task(self, id, area, parent=None):
        return self.transport().call("mutate_existing", {
            "id": id, "fields": {"area_id": area}, "status": "open",
            "parent_context": parent or {"project_id": None, "area_id": None}, "execution": "execute"})

    def test_project_into_and_out_of_an_area(self):
        self.move_project("Project-a", "Area-b")
        self.assertEqual(self.policy.dispatched, ["move_projects"])
        self.move_project("Filed-project", None, current="Area-a")
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual((db.task("Project-a")["area"], db.task("Filed-project")["area"]), ("Area-b", None))

    def test_task_into_and_out_of_an_area(self):
        self.move_task("Inbox-task", "Area-a")
        self.assertEqual(self.policy.dispatched, ["move_tasks"])
        self.move_task("Filed-task", None, {"project_id": None, "area_id": "Area-a"})
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual((db.task("Inbox-task")["area"], db.task("Filed-task")["area"]), ("Area-a", None))

    def test_refusals_send_nothing(self):
        self.error("DESTINATION_INELIGIBLE", lambda: self.move_project("Filed-project", "Area-a", current="Area-a"))
        self.error("DESTINATION_INELIGIBLE", lambda: self.move_project("Project-a", None))
        self.error("NOT_FOUND", lambda: self.move_project("Project-a", "Area-z"))
        self.error("DESTINATION_INELIGIBLE", lambda: self.move_task("Project-task", "Area-a", {"project_id": "Project-a", "area_id": None}))
        self.error("DESTINATION_INELIGIBLE", lambda: self.move_task("Inbox-task", None))
        self.assertEqual(self.scripts, [])

    def test_wrong_area_after_the_move_is_unverified(self):
        self.effect = lambda request: run_sql(self.store, "UPDATE TMTask SET area='Area-a' WHERE uuid=?", request["id"])
        self.error("WRITE_UNVERIFIED", lambda: self.move_project("Project-a", "Area-b"))
        self.error("WRITE_UNVERIFIED", lambda: self.move_task("Inbox-task", "Area-b"))


class ProjectMoveTests(Store):
    """Moving tasks into projects, whether or not the source or destination is in an area."""

    def move(self, id, project, **parent):
        return self.transport().call("mutate_existing", {
            "id": id, "fields": {"project_id": project}, "status": "open",
            "parent_context": {"project_id": None, "area_id": None, **parent}, "execution": "execute"})

    def test_into_and_out_of_a_project_in_an_area(self):
        write(self.store, "Loose-dated", start=2, startDate=132000000, deadline=132000000)
        for id, parent, start in (("Inbox-task", {}, 1), ("Loose-dated", {}, 2), ("Filed-task", {"area_id": "Area-a"}, 1),
                                  ("Project-task", {"project_id": "Project-a"}, 1)):
            with self.subTest(id=id):
                self.assertEqual(self.move(id, "Filed-project", **parent), {"ok": True, "id": id})
                with NativeObserver(self.store).snapshot() as db:
                    row = db.task(id)
                self.assertEqual((row["project"], row["area"], row["start"]), ("Filed-project", None, start))
        self.move("Project-task", "Project-a", project_id="Filed-project")
        self.assertEqual(self.policy.dispatched, ["move_tasks"] * 5)

    def test_refused_before_anything_is_sent(self):
        write(self.store, "Reminder", start=1, reminderTime=36000)
        self.error("DESTINATION_INELIGIBLE", lambda: self.move("Inbox-task", "Closed-project"))
        self.error("DESTINATION_INELIGIBLE", lambda: self.move("Under-a", "Filed-project", project_id="Project-a"))
        self.error("DESTINATION_INELIGIBLE", lambda: self.move("Reminder", "Filed-project"))
        self.error("TASK_STATE_CHANGED", lambda: self.move("Filed-task", "Filed-project"))
        self.error("DESTINATION_INELIGIBLE", lambda: self.transport().call("mutate_existing", {
            "id": "Filed-task", "fields": {"destination": {"kind": "builtin", "id": "Inbox"}}, "status": "open",
            "parent_context": {"project_id": None, "area_id": "Area-a"}, "execution": "execute"}))
        self.assertEqual(self.scripts, [])

    def test_a_move_that_changes_the_start_or_misses_is_unverified(self):
        write(self.store, "Loose-dated", start=2, startDate=132000000)
        moved = self.effect

        def loses_date(request):
            moved(request)
            run_sql(self.store, "UPDATE TMTask SET startDate=NULL WHERE uuid=?", request["id"])
        self.effect = loses_date
        self.error("WRITE_UNVERIFIED", lambda: self.move("Loose-dated", "Filed-project"))
        self.effect = None
        self.error("WRITE_UNVERIFIED", lambda: self.move("Inbox-task", "Filed-project"))

    def test_approval_names_the_project(self):
        with patch.object(assistant, "dispatch", return_value=({"collection": {"name": "Launch"}}, False)), \
                patch.object(assistant, "_task_title", return_value='"Pack"'):
            self.assertEqual(assistant.describe(None, "things_update_task", {"id": "T", "fields": {"project_id": "P"}}, {}),
                             'Update task "Pack": move to project "Launch"')


class HeadingTests(Store):
    def service(self):
        from things3_everywhere.service import ThingsService

        class Adapter:
            transport = self.transport()
        return ThingsService(Adapter(), SessionPolicy({}))

    def test_headings_in_order_with_counts(self):
        result = self.service().get_headings("Project-a")
        self.assertEqual([(h["id"], h["title"], h["tasks"], h["open_tasks"]) for h in result["headings"]],
                         [("Heading-a", "First", 2, 1), ("Heading-b", "Later", 0, 0)])
        for id, code in (("Inbox-task", "ITEM_KIND_UNSUPPORTED"), ("Missing", "NOT_FOUND")):
            self.error(code, lambda: self.service().get_headings(id))

    def test_heading_destination_rules(self):
        transport = self.transport()
        self.assertEqual(transport._validate_heading_destination("Heading-a")[2], "Project-a")
        for id, code in (("Heading-closed", "DESTINATION_INELIGIBLE"), ("Heading-repeating", "RECURRENCE_UNSAFE"),
                         ("Project-a", "ITEM_KIND_UNSUPPORTED"), ("Missing", "NOT_FOUND")):
            with self.subTest(id=id):
                self.error(code, lambda: transport._validate_heading_destination(id))
        run_sql(self.store, "UPDATE TMTask SET trashed=1 WHERE uuid='Heading-b'")
        self.error("IN_TRASH", lambda: transport._validate_heading_destination("Heading-b"))

    def test_link_carries_the_exact_heading(self):
        address = CallbackAddress(34567, "a" * 64)
        url = prepare_add({"title": "Book"}, {"kind": "project", "id": "Project-a"}, address, "Heading-a").url
        self.assertIn("list-id=Project-a", url)
        self.assertIn("heading-id=Heading-a", url)
        with self.assertRaises(BridgeError):
            prepare_add({"title": "Book"}, {"kind": "area", "id": "Area-a"}, address, "Heading-a")

    def test_attempt_accepts_its_own_heading_link(self):
        from things3_everywhere.url_creation import AddAttempt
        address = CallbackAddress(34567, "a" * 64)
        prepared = prepare_add({"title": "Book"}, {"kind": "project", "id": "Project-a"}, address, "Heading-a")
        AddAttempt(prepared, SessionPolicy({"THINGS_ALLOW_WRITES": "true"}), ttl=60)
        tampered = prepare_add({"title": "Book"}, {"kind": "project", "id": "Project-a"}, address, "Heading-b")
        with self.assertRaises(BridgeError):
            AddAttempt(type(prepared)(**{**prepared.__dict__, "heading_id": "Heading-a", "url": tampered.url}),
                       SessionPolicy({"THINGS_ALLOW_WRITES": "true"}), ttl=60)


class HeadingCreationServiceTests(Store):
    def make(self, heading_after="Heading-a", title_after="Book"):
        from things3_everywhere.model import Task
        from things3_everywhere.service import ThingsService
        store, sent = self.store, []

        class Adapter:
            transport = self.transport()

            def create_task_under_heading(self, fields, project_id, heading_id):
                sent.append((fields, project_id, heading_id))
                write(store, "New-task", start=1, heading=heading_after)
                return "New-task"

            def get_task(self, id, include_notes=True):
                return Task(id=id, title=title_after, notes="", tags=[], deadline=None, status="open")

        class Policy:
            def preview_blocker(self, capability):
                return None

            def require(self, execution):
                pass
        return ThingsService(Adapter(), Policy()), sent

    def test_preview_names_the_heading_and_sends_nothing(self):
        service, sent = self.make()
        result = service.create_task_under_heading({"title": "Book"}, "Heading-a")
        self.assertEqual((result["outcome"], result["destination"]["title"], sent), ("preview", "First", []))

    def test_execute_verifies_the_heading_link(self):
        service, sent = self.make()
        result = service.create_task_under_heading({"title": "Book"}, "Heading-a", "execute")
        self.assertEqual((result["outcome"], result["id"]), ("verified", "New-task"))
        self.assertEqual(sent, [({"title": "Book"}, "Project-a", "Heading-a")])

    def test_wrong_heading_or_content_is_unverified(self):
        for kwargs in ({"heading_after": "Heading-b"}, {"title_after": "Other"}):
            with self.subTest(**kwargs):
                run_sql(self.store, "DELETE FROM TMTask WHERE uuid='New-task'")
                service, _ = self.make(**kwargs)
                self.error("WRITE_UNVERIFIED", lambda: service.create_task_under_heading({"title": "Book"}, "Heading-a", "execute"))


class HeadingStartTests(HeadingCreationServiceTests):
    """A checklist or start goes through the json link; anything unconfirmed is reported."""
    FIELDS = {"title": "Book", "when": "someday", "checklist": ["One"]}

    def service(self, **row):
        from things3_everywhere.model import Task
        service, sent = self.make()
        store = self.store
        with closing(sqlite3.connect(store)) as db:
            have = {r[1] for r in db.execute("PRAGMA table_info(TMTask)")}
            for name, kind in (("notes", "TEXT"), ("startBucket", "INTEGER")):
                if name not in have:
                    db.execute(f"ALTER TABLE TMTask ADD COLUMN {name} {kind}")
            db.commit()

        def create_json(data, capability, check):
            check()
            sent.append((data, capability))
            write(store, "New-task", **{**dict(start=2, heading="Heading-a", title="Book"), **row})
            run_sql(store, 'INSERT INTO TMChecklistItem (uuid, title, status, "index", task) VALUES (?, ?, 0, 0, ?)',
                    "C1", "One", "New-task")
            return "New-task"
        service.adapter.create_json = create_json
        service.adapter.prepare_creation = lambda destination, fields: destination
        return service, sent

    def test_created_with_checklist_and_start(self):
        service, sent = self.service()
        result = service.create_task_under_heading(self.FIELDS, "Heading-a", "execute")
        self.assertEqual((result["outcome"], result["creation_backend"]), ("verified", "things_json"))
        (data, capability), = sent
        self.assertEqual((data[0]["attributes"]["heading-id"], capability), ("Heading-a", "create_tasks"))

    def test_preview_sends_nothing_and_past_dates_are_refused(self):
        service, sent = self.service()
        self.assertEqual(service.create_task_under_heading(self.FIELDS, "Heading-a")["execution_blockers"], [])
        self.error("INVALID_INPUT", lambda: service.create_task_under_heading({"title": "x", "when": "2020-01-01"}, "Heading-a"))
        self.assertEqual(sent, [])

    def test_wrong_start_or_heading_is_unverified(self):
        for row in ({"start": 1}, {"heading": "Heading-b"}):
            with self.subTest(row=row):
                run_sql(self.store, "DELETE FROM TMTask WHERE uuid='New-task'")
                run_sql(self.store, "DELETE FROM TMChecklistItem")
                service, _ = self.service(**row)
                self.error("WRITE_UNVERIFIED", lambda: service.create_task_under_heading(self.FIELDS, "Heading-a", "execute"))


class ContractTests(unittest.TestCase):
    def test_scripts_use_exact_references_and_never_delete_areas(self):
        script = SCRIPT.read_text()
        area = script.split('operation is "mutate_area"')[1].split('operation is "mutate_project"')[0]
        self.assertIn("areas whose id is targetID", area)
        self.assertNotRegex(area, r"(?m)^\s*delete ")
        self.assertIn("delete area of targetItem", script)
        self.assertIn("delete area of targetTask", script)

    def test_capabilities(self):
        self.assertTrue({"edit_areas", "move_projects"} <= set(CAPABILITIES))
        self.assertEqual(mutation_capability("things_update_project", {"fields": {"area_id": None}}), "move_projects")
        self.assertEqual(mutation_capability("things_update_task", {"fields": {"area_id": "Area-a"}}), "move_tasks")
        self.assertEqual(mutation_capability("things_update_area", {"fields": {"title": "x"}}), "edit_areas")
        self.assertEqual(mutation_capability("things_create_task_under_heading", {"fields": {"title": "x"}}), "create_tasks")
        legacy = SessionPolicy({"THINGS_ALLOW_WRITES": "true"})
        self.assertFalse({"edit_areas", "move_projects"} & legacy.capabilities)

    def test_tools_and_validation(self):
        names = {d["name"] for d in TOOL_DEFINITIONS}
        self.assertTrue({"things_update_area", "things_get_headings", "things_create_task_under_heading"} <= names)
        validate_call("things_update_task", {"id": "T", "fields": {"area_id": None}})
        validate_call("things_update_project", {"id": "P", "fields": {"area_id": "Area-a"}})
        for name, args in (("things_update_area", {"id": "A", "fields": {"notes": "x"}}),
                           ("things_create_task_under_heading", {"heading_id": "H", "fields": {"notes": "x"}})):
            with self.assertRaises(BridgeError):
                validate_call(name, args)

    def test_plan_summaries(self):
        self.assertEqual(assistant.describe(None, "things_update_area", {"id": "A", "fields": {"title": "House"}},
                                            {"area": {"name": "Home"}}), 'Rename area "Home" to "House"')
        self.assertEqual(assistant.describe(None, "things_create_task_under_heading",
                                            {"heading_id": "H", "fields": {"title": "Book"}},
                                            {"destination": {"title": "First"}}), 'Create task "Book" under heading "First"')
        self.assertEqual(assistant.describe(None, "things_update_project", {"id": "P", "fields": {"area_id": None}},
                                            {"project": {"name": "Launch"}}), 'Update project "Launch": take out of its area')
        for name in ("things_update_area", "things_create_task_under_heading"):
            self.assertIn(name, assistant.WRITE_TOOLS)


if __name__ == "__main__":
    unittest.main()
