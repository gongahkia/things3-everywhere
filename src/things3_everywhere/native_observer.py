"""Build-scoped, exact-ID inspection of the local Things store.

Observations are experimental. They never authorize an Apple Event or claim
that a record with empty recurrence fields is non-repeating.
"""

from contextlib import closing, contextmanager
from pathlib import Path
import plistlib
import sqlite3
from time import monotonic

from . import sqlite_budget
from .errors import BridgeError
from .transport import find_app
from .validation import task_id


BUILD = "32401504"
GROUP = "JLMPQHK86H.com.culturedcode.ThingsMac"
TASK_COLUMNS = (
    "uuid", "type", "leavesTombstone", "status", "trashed", "area", "project", "heading",
    "start", "startDate", "reminderTime", "deadline", "checklistItemsCount", "openChecklistItemsCount",
    "rt1_repeatingTemplate", "rt1_instanceCreationStartDate", "rt1_instanceCreationPaused",
    "rt1_instanceCreationCount", "rt1_afterCompletionReferenceDate", "rt1_nextInstanceStartDate",
)
TASK_TEXT = {"uuid", "area", "project", "heading", "rt1_repeatingTemplate"}
TASK_TYPES = {name: "TEXT" if name in TASK_TEXT else "INTEGER" for name in TASK_COLUMNS}
TASK_TYPES.update(rt1_recurrenceRule="BLOB", repeater="BLOB", repeaterMigrationDate="REAL")
CHECKLIST_TYPES = {"uuid": "TEXT", "task": "TEXT", "title": "TEXT", "status": "INTEGER", "index": "INTEGER"}


def _unavailable():
    return BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "The local Things store or its reviewed schema is unavailable.")


def _checked_schema(db):
    task = {row["name"]: row for row in db.execute("PRAGMA main.table_info('TMTask')")}
    checklist = {row["name"]: row for row in db.execute("PRAGMA main.table_info('TMChecklistItem')")}
    if ({name: task[name]["type"] for name in TASK_TYPES if name in task} != TASK_TYPES
            or {name: checklist[name]["type"] for name in CHECKLIST_TYPES if name in checklist} != CHECKLIST_TYPES
            or task["uuid"]["pk"] != 1
            or sum(bool(column["pk"]) for column in task.values()) != 1):
        raise _unavailable()
    for name in ("TMTask", "TMChecklistItem"):
        if not db.execute("SELECT 1 FROM main.sqlite_schema WHERE name=? AND type='table'", (name,)).fetchone():
            raise _unavailable()


class NativeObserver:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @classmethod
    def local(cls, app_path=None):
        try:
            with (find_app(app_path) / "Contents/Info.plist").open("rb") as stream:
                build = plistlib.load(stream).get("CFBundleVersion")
            group = Path.home() / "Library/Group Containers" / GROUP
            files = list(group.glob("ThingsData-*/Things Database.thingsdatabase/main.sqlite"))
            if build != BUILD or len(files) != 1 or not files[0].is_file():
                raise _unavailable()
            return cls(files[0])
        except (OSError, ValueError):
            raise _unavailable() from None

    @contextmanager
    def snapshot(self):
        try:
            with sqlite_budget.sqlite_deadline(monotonic() + 2):
                # Use SQLite's live WAL snapshot. Immutable mode would ignore committed WAL data.
                with closing(sqlite_budget.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    db.execute("PRAGMA query_only=ON")
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("BEGIN")
                    _checked_schema(db)
                    yield NativeSnapshot(db)
        except (OSError, sqlite3.Error):
            raise _unavailable() from None


class NativeSnapshot:
    def __init__(self, db):
        self.db = db

    def task(self, target):
        target = task_id(target)
        columns = ", ".join(TASK_COLUMNS)
        row = self.db.execute(
            f"""SELECT {columns}, rt1_recurrenceRule IS NOT NULL AS has_rule,
                       repeater IS NOT NULL AS has_repeater, repeaterMigrationDate IS NOT NULL AS has_migration
                FROM main.TMTask WHERE uuid COLLATE BINARY = ? LIMIT 2""", (target,)
        ).fetchall()
        if not row:
            return None
        if len(row) != 1 or row[0]["uuid"] != target:
            raise _unavailable()
        return dict(row[0])

    def project_children(self, project, *, include_trashed=False):
        """Return IDs only, including logged children and headings; overflow is unavailable."""
        project = task_id(project)
        rows = self.db.execute(
            """SELECT uuid FROM main.TMTask
               WHERE project COLLATE BINARY = ? AND (? OR trashed IS NOT 1)
                 AND leavesTombstone IS NOT 1 LIMIT 26""",
            (project, include_trashed),
        ).fetchall()
        if len(rows) > 25:
            raise _unavailable()
        return {task_id(row["uuid"]) for row in rows}

    def checklist(self, target):
        target = task_id(target)
        rows = self.db.execute(
            """SELECT uuid, title, status FROM main.TMChecklistItem WHERE task COLLATE BINARY = ?
               ORDER BY "index", uuid LIMIT 101""", (target,),
        ).fetchall()
        if len(rows) > 100 or any(not isinstance(row["title"], str) or len(row["title"]) > 500 for row in rows):
            raise _unavailable()
        return [dict(row) for row in rows]
