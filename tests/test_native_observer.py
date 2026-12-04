from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from things3_everywhere.errors import BridgeError
from things3_everywhere.native_observer import NativeObserver, CHECKLIST_TYPES, TASK_TYPES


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
