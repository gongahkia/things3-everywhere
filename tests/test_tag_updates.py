"""Renaming and nesting tags, and tags on projects created with headings, against a synthetic store.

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

from things3_everywhere import assistant, json_creation as jc
from things3_everywhere import validation as v
from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver
from things3_everywhere.permissions import SessionPolicy, mutation_capability
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import validate_call
from things3_everywhere.transport import SCRIPT, AppleScriptTransport

from test_delete import FakePolicy, make_store, write


class TagStore(unittest.TestCase):
    def setUp(self):
        self.store = Path(tempfile.mkdtemp()) / "main.sqlite"
        make_store(self.store)
        for column in ("title TEXT", "notes TEXT", '"index" INTEGER', "startBucket INTEGER DEFAULT 0"):
            self.sql("ALTER TABLE TMTask ADD COLUMN " + column)
        self.sql("CREATE TABLE TMTag (uuid TEXT PRIMARY KEY, title TEXT, parent TEXT)")
        self.sql("CREATE TABLE TMTaskTag (tasks TEXT, tags TEXT)")
        for tag in (("Tag-a", "Errand", None), ("Tag-b", "Home", None), ("Tag-c", "Garden", "Tag-b")):
            self.sql("INSERT INTO TMTag VALUES (?, ?, ?)", *tag)
        write(self.store, "Task-a", title="One", start=1)
        write(self.store, "Task-gone", title="Two", start=1, trashed=1)
        write(self.store, "Project-a", type=1, title="Trip", start=1)
        for item in ("Task-a", "Task-gone", "Project-a"):
            self.sql("INSERT INTO TMTaskTag VALUES (?, 'Tag-a')", item)
        self.scripts = []
        self.works = True
        self.policy = FakePolicy()
        patcher = patch.object(NativeObserver, "local", classmethod(lambda cls, app=None: NativeObserver(self.store)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def sql(self, statement, *args):
        with closing(sqlite3.connect(self.store)) as db:
            db.execute(statement, args)
            db.commit()

    def run_script(self, args, *, input, env, **_):
        request = json.loads(input)
        self.scripts.append((request, env["THINGS_ALLOW_WRITES"]))
        if self.works:
            for key, value in request["fields"].items():
                self.sql(f"UPDATE TMTag SET {'title' if key == 'title' else 'parent'}=? WHERE uuid=?", value, request["id"])
        return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "id": request["id"]}).encode(), b"")

    def change(self, id, **fields):
        transport = AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {})
        return transport.call("mutate_tag", {"id": id, "fields": fields, "execution": "execute"})

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class TagUpdateTests(TagStore):
    def test_rename_and_nest_send_once_and_are_confirmed(self):
        self.change("Tag-a", title="Errands")
        self.change("Tag-a", parent_id="Tag-c")
        self.change("Tag-a", title="errands")
        self.assertEqual(self.policy.dispatched, ["edit_tags"] * 3)
        self.assertEqual([allowed for _, allowed in self.scripts], ["true"] * 3)
        with NativeObserver(self.store).snapshot() as db:
            self.assertEqual(db.tags()["Tag-a"], ("errands", "Tag-c"))

    def test_refused_before_anything_is_sent(self):
        self.error("TAG_NAME_EXISTS", lambda: self.change("Tag-a", title="home"))
        self.error("NOT_FOUND", lambda: self.change("Tag-z", title="New"))
        self.error("NOT_FOUND", lambda: self.change("Tag-a", parent_id="Tag-z"))
        self.error("TAG_HIERARCHY_INVALID", lambda: self.change("Tag-b", parent_id="Tag-b"))
        self.error("TAG_HIERARCHY_INVALID", lambda: self.change("Tag-b", parent_id="Tag-c"))
        self.error("SINGLE_FIELD_REQUIRED", lambda: self.change("Tag-a", title="New", parent_id="Tag-b"))
        self.error("UNSUPPORTED_FIELD", lambda: self.change("Tag-c", parent_id=None))
        self.error("UNSUPPORTED_FIELD", lambda: self.change("Tag-c", shortcut="x"))
        for title in ("a,b", " a", "", "a\nb", "x" * 81):
            with self.subTest(title=title), self.assertRaises(BridgeError):
                self.change("Tag-a", title=title)
        self.policy.allowed = False
        self.error("READ_ONLY", lambda: self.change("Tag-a", title="New"))
        self.assertEqual(self.scripts, [])

    def test_unconfirmed_change_is_unverified(self):
        self.works = False
        error = self.error("WRITE_UNVERIFIED", lambda: self.change("Tag-a", title="Errands"))
        self.assertEqual((error.outcome, error.affected_id), ("accepted_unverified", "Tag-a"))

    def test_preview_counts_use_and_warns_that_nesting_is_one_way(self):
        adapter = ThingsAppleScriptAdapter(transport=AppleScriptTransport(self.policy, run=self.run_script, preflight=lambda: {}))
        service = ThingsService(adapter, WritePolicy(False))
        rename = service.update_tag("Tag-a", {"title": "Errands"})
        self.assertEqual((rename["used_by"], rename["execution_blockers"]), ({"tasks": 1, "projects": 1}, ["READ_ONLY"]))
        self.assertEqual(assistant.describe(None, "things_update_tag", {"id": "Tag-a", "fields": {"title": "Errands"}}, rename),
                         'Rename tag "Errand" to "Errands" (on 1 task and 1 project)')
        nest = service.update_tag("Tag-a", {"parent_id": "Tag-b"})
        self.assertEqual(assistant.describe(None, "things_update_tag", {"id": "Tag-a", "fields": {"parent_id": "Tag-b"}}, nest),
                         'Put tag "Errand" under tag "Home" (only Things itself can undo this)')
        self.assertEqual(self.scripts, [])
        done = ThingsService(adapter, WritePolicy(True)).update_tag("Tag-a", {"parent_id": "Tag-b"}, "execute")
        self.assertEqual((done["outcome"], done["tag"]["parent"]), ("verified", {"id": "Tag-b", "name": "Home"}))

    def test_contract_and_script(self):
        self.assertEqual(mutation_capability("things_update_tag", {"id": "a", "fields": {"title": "x"}}), "edit_tags")
        self.assertNotIn("edit_tags", SessionPolicy({"THINGS_ALLOW_WRITES": "true"}).capabilities)
        self.assertIn("things_update_tag", assistant.WRITE_TOOLS)
        validate_call("things_update_tag", {"id": "Tag-a", "fields": {"parent_id": "Tag-b"}})
        with self.assertRaises(BridgeError):
            validate_call("things_update_tag", {"id": "Tag-a", "fields": {"parent_id": None}})
        handler = SCRIPT.read_text().split('else if operation is "mutate_tag" then', 1)[1].split('else if operation is "mutate_project"', 1)[0]
        self.assertIn("THINGS_ALLOW_WRITES", handler)
        self.assertNotIn("delete ", handler.split("tell application", 1)[1])


class OutlineTagTests(TagStore):
    ITEMS = [{"type": "task", "title": "Pack", "tags": ["Errand", "Home"]}, {"type": "task", "title": "Plain"}]

    def test_link_carries_tags(self):
        request = jc.outline_request({"title": "Move", "tags": ["Home"]}, self.ITEMS)
        attributes = jc.outline_data(request)[0]["attributes"]
        self.assertEqual(attributes["tags"], ["Home"])
        self.assertEqual(attributes["items"][0]["attributes"]["tags"], ["Errand", "Home"])
        self.assertNotIn("tags", attributes["items"][1]["attributes"])
        with self.assertRaises(BridgeError):
            jc.outline_request({"title": "Move", "tags": ["a,b"]}, self.ITEMS)

    def test_unknown_or_duplicated_tag_is_refused_before_dispatch(self):
        with NativeObserver(self.store).snapshot() as db:
            jc.check_outline_targets(db, jc.outline_request({"title": "Move"}, self.ITEMS))
            for name in ("Nope", "home"):
                self.error("TAG_UNAVAILABLE", lambda: jc.check_outline_targets(
                    db, jc.outline_request({"title": "Move", "tags": [name]}, self.ITEMS)))
        self.sql("INSERT INTO TMTag VALUES ('Tag-d', 'Home', NULL)")
        with NativeObserver(self.store).snapshot() as db:
            self.error("TAG_UNAVAILABLE", lambda: jc.check_outline_targets(db, jc.outline_request({"title": "Move"}, self.ITEMS)))

    def test_exact_tags_are_verified(self):
        request = jc.outline_request({"title": "Move", "tags": ["Home"]}, self.ITEMS)
        write(self.store, "P", type=1, title="Move", start=1)
        write(self.store, "T", title="Pack", start=1, project="P", index=1)
        write(self.store, "U", title="Plain", start=1, project="P", index=2)
        self.sql("INSERT INTO TMTaskTag VALUES ('P', 'Tag-b')")
        self.sql("INSERT INTO TMTaskTag VALUES ('T', 'Tag-a')")
        with NativeObserver(self.store).snapshot() as db:
            self.assertFalse(jc.verify_outline(db, "P", request))
        self.sql("INSERT INTO TMTaskTag VALUES ('T', 'Tag-b')")
        with NativeObserver(self.store).snapshot() as db:
            self.assertTrue(jc.verify_outline(db, "P", request))
        self.sql("INSERT INTO TMTaskTag VALUES ('P', 'Tag-c')")
        with NativeObserver(self.store).snapshot() as db:
            self.assertFalse(jc.verify_outline(db, "P", request))


if __name__ == "__main__":
    unittest.main()
