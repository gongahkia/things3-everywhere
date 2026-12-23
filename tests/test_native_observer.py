from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver, CHECKLIST_TYPES, ORDINARY_MARKERS, TASK_TYPES


class HeldUpTests(unittest.TestCase):
    def test_a_read_macos_holds_up_ends_with_what_to_do(self):
        from threading import Event
        from things3_everywhere.native_observer import _answered
        held = Event()
        self.addCleanup(held.set)
        with self.assertRaises(BridgeError) as caught:
            _answered(held.wait, 0.05)
        self.assertEqual((caught.exception.code, caught.exception.outcome), ('DATA_ACCESS_WAITING', 'not_attempted'))
        self.assertEqual(_answered(lambda: 7, 5), 7)
        with self.assertRaises(OSError):
            _answered(lambda: (_ for _ in ()).throw(OSError()), 5)


class NativeObserverTests(unittest.TestCase):
    def test_exact_id_and_scope_queries_use_a_consistent_read_only_wal_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.sqlite"
            columns = ", ".join(f'"{name}" {kind}' for name, kind in TASK_TYPES.items() if name != "uuid")
            checklist = ", ".join(f'"{name}" {kind}' for name, kind in CHECKLIST_TYPES.items())
            with closing(sqlite3.connect(path)) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute(f"CREATE TABLE TMTask (uuid TEXT PRIMARY KEY, {columns})")
                writer.execute(f"CREATE TABLE TMChecklistItem ({checklist})")
                writer.execute("INSERT INTO TMTask (uuid, project, trashed, leavesTombstone) VALUES ('Task-a','P',0,0)")
                writer.commit()
                observer = NativeObserver(path)
                with observer.snapshot() as snapshot:
                    self.assertIsNone(snapshot.task("task-a"))
                    writer.execute("UPDATE TMTask SET trashed=1 WHERE uuid='Task-a'")
                    writer.commit()
                    self.assertEqual(snapshot.task("Task-a")["trashed"], 0)
                    self.assertEqual(snapshot.project_children("P"), {"Task-a"})
                    self.assertEqual(snapshot.checklist("Task-a"), [])
                    with self.assertRaises(sqlite3.OperationalError):
                        snapshot.db.execute("DELETE FROM TMTask")
                with observer.snapshot() as snapshot:
                    self.assertEqual(snapshot.task("Task-a")["trashed"], 1)
                    self.assertEqual(snapshot.project_children("P"), set())

    def test_missing_file_and_unrecognized_schema_fail_without_creating_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.sqlite"
            observer = NativeObserver(path)
            with self.assertRaises(BridgeError):
                with observer.snapshot():
                    self.fail("opened a missing store")
            self.assertFalse(path.exists())
            with closing(sqlite3.connect(path)) as writer:
                writer.execute("CREATE TABLE TMTask (uuid TEXT PRIMARY KEY)")
            with self.assertRaises(BridgeError):
                with observer.snapshot():
                    self.fail("opened an unrecognized store")

    def test_recurrence_checks_exact_ancestry_and_includes_live_generated_children(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.sqlite"
            columns = ", ".join(f'"{name}" {kind}' for name, kind in TASK_TYPES.items() if name != "uuid")
            checklist = ", ".join(f'"{name}" {kind}' for name, kind in CHECKLIST_TYPES.items())
            base = dict(ORDINARY_MARKERS, type=0, status=0, trashed=0)
            del base["has_rule"]

            def write(conn, uuid, **fields):
                record = dict(base, uuid=uuid, **fields)
                placeholders = ", ".join("?" for _ in record)
                conn.execute(f"INSERT INTO TMTask ({', '.join(record)}) VALUES ({placeholders})", tuple(record.values()))

            with closing(sqlite3.connect(path)) as db:
                db.execute(f"CREATE TABLE TMTask (uuid TEXT PRIMARY KEY, {columns})")
                db.execute(f"CREATE TABLE TMChecklistItem ({checklist})")
                write(db, "ordinary")
                write(db, "template", rt1_recurrenceRule=b"rule")
                write(db, "paused", rt1_recurrenceRule=b"rule", rt1_instanceCreationPaused=1)
                write(db, "project-template", type=1, rt1_recurrenceRule=b"rule")
                write(db, "project-copy", type=1, rt1_repeatingTemplate="project-template")
                write(db, "project-child", project="project-template")
                write(db, "project-copy-child", project="project-copy")
                write(db, "template-within-project", project="project-template", rt1_recurrenceRule=b"rule")
                write(db, "generated", project="project-template", rt1_repeatingTemplate="template-within-project", leavesTombstone=1)
                write(db, "stopped-survivor", leavesTombstone=1)
                write(db, "copy", rt1_repeatingTemplate="template", leavesTombstone=1)
                write(db, "first-copy", rt1_repeatingTemplate="template")
                write(db, "contradiction", rt1_repeatingTemplate="template", rt1_recurrenceRule=b"rule", leavesTombstone=1)
                write(db, "missing-parent", project="nonexistent")
                write(db, "missing-template", rt1_repeatingTemplate="nonexistent", leavesTombstone=1)
                write(db, "heading-child", heading="heading", project="project-template")
                write(db, "ordinary-project", type=1)
                write(db, "ordinary-heading", type=2, project="ordinary-project")
                write(db, "ordinary-headed-task", heading="ordinary-heading")
                write(db, "repeating-heading", type=2, project="project-copy")
                write(db, "repeating-headed-task", heading="repeating-heading")
                write(db, "conflicting-heading-project", heading="repeating-heading", project="ordinary-project")
                db.commit()
            with NativeObserver(path).snapshot() as snapshot:
                expected = {
                    "ordinary": ("non_repeating", "no_project"),
                    "template": ("repeating_template", "no_project"),
                    "paused": ("repeating_template", "no_project"),
                    "project-child": ("non_repeating", "repeating_template"),
                    "project-copy-child": ("non_repeating", "recurring_occurrence"),
                    "generated": ("recurring_occurrence", "repeating_template"),
                    "stopped-survivor": ("unknown", "no_project"),
                    "copy": ("recurring_occurrence", "no_project"),
                    "first-copy": ("recurring_occurrence", "no_project"),
                    "contradiction": ("unknown", "no_project"),
                    "missing-template": ("unknown", "no_project"),
                    "missing-parent": ("non_repeating", "unknown"),
                    "heading-child": ("non_repeating", "unknown"),
                    "ordinary-headed-task": ("non_repeating", "non_repeating"),
                    "repeating-headed-task": ("non_repeating", "recurring_occurrence"),
                    "conflicting-heading-project": ("non_repeating", "unknown"),
                }
                for ref, result in expected.items():
                    with self.subTest(ref=ref):
                        actual = snapshot.recurrence(ref)
                        self.assertEqual((actual.own_role, actual.project_role), result)
                for ref, allowed in {"ordinary": True, "copy": True, "first-copy": True, "template": False, "paused": False, "stopped-survivor": False,
                                     "contradiction": False, "missing-template": False, "project-copy": False, "project-template": False}.items():
                    self.assertEqual(snapshot.changeable(snapshot.task(ref)), allowed, ref)
                self.assertEqual(snapshot.schedule(snapshot.task("copy")), ("template", 0, 0, 0, b"rule".hex().upper()))
                self.assertIsNone(snapshot.schedule(snapshot.task("ordinary")))
                self.assertIn("generated", snapshot.project_children("project-template"))
                self.assertIn("repeating-headed-task", snapshot.project_children("project-copy"))
                self.assertEqual(snapshot.project_children("ordinary-project"), {
                    "ordinary-heading", "ordinary-headed-task", "conflicting-heading-project",
                })
