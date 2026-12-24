"""Build-scoped, read-only inspection of exact identities in the local Things store."""

from contextlib import closing, contextmanager
import os
from pathlib import Path
import plistlib
import sqlite3
from threading import Thread
from time import monotonic

from .errors import BridgeError
from .observation import NativeRef
from .recurrence_evidence import RecurrenceAssessment
from .transport import find_app
from .validation import task_id


def _reviewed():
    from .build_review import reviewed_builds
    return frozenset(reviewed_builds())


# Builds whose database and scripting dictionary passed a review (reviewed_builds.json).
REVIEWED_BUILDS = _reviewed()
BUILD = "32401504"  # the first reviewed build; kept for diagnostics and older references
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
TASK_KIND = {"task": 0, "project": 1, "heading": 2}
ORDINARY_MARKERS = {
    "leavesTombstone": 0, "has_rule": 0, "rt1_repeatingTemplate": None,
    "rt1_instanceCreationStartDate": None, "rt1_instanceCreationPaused": 0,
    "rt1_instanceCreationCount": 0, "rt1_afterCompletionReferenceDate": None,
    "rt1_nextInstanceStartDate": None,
}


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


# A read normally takes milliseconds; the allowance is for a busy Mac.
SNAPSHOT_SECONDS = 10
FOLDER_SECONDS = 8


def _answered(look, seconds=None):
    """look(), or a clear error if macOS holds it up, as it does while a privacy question is on screen."""
    found = []

    def run():
        try:
            found.append((look(), None))
        except Exception as error:
            found.append((None, error))
    waiting = Thread(target=run, daemon=True)  # a held-up read cannot be stopped, only left behind
    waiting.start()
    waiting.join(FOLDER_SECONDS if seconds is None else seconds)
    if not found:
        raise BridgeError('DATA_ACCESS_WAITING', 'macOS is not letting this app read Things yet. The person should look for a question '
                          'on their Mac about accessing data from other apps, and answer it. Then try again.')
    result, error = found[0]
    if error is not None:
        raise error
    return result


ACCESS_SECONDS = 120  # long enough to notice and answer macOS's question


def wait_for_access(waiting=lambda: None, group=None):
    """Returns once macOS lets this process read Things. macOS remembers the answer only until the process ends."""
    group = group or Path.home() / "Library/Group Containers" / GROUP

    def look():
        try:
            os.listdir(group)
        except PermissionError:
            return False
        except OSError:
            pass  # not a privacy matter: the read itself says what is wrong
        return True
    answers = []
    asking = Thread(target=lambda: answers.append(look()), daemon=True)
    asking.start()
    asking.join(min(3, ACCESS_SECONDS))
    if not answers:
        waiting()
        asking.join(ACCESS_SECONDS)
    if not answers:
        raise BridgeError('DATA_ACCESS_WAITING', 'macOS asked whether Python may access data from other apps, and nobody answered in time. '
                          'Ask the person to click Allow on their Mac, then send the request again.')
    if not answers[0]:
        raise BridgeError('DATA_ACCESS_DENIED', 'macOS was told not to let the bridge read Things. '
                          'If that was a mistake, send the request again and ask the person to click Allow.')


class NativeObserver:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @classmethod
    def local(cls, app_path=None):
        try:
            with (find_app(app_path) / "Contents/Info.plist").open("rb") as stream:
                build = plistlib.load(stream).get("CFBundleVersion")
            group = Path.home() / "Library/Group Containers" / GROUP
            files = _answered(lambda: list(group.glob("ThingsData-*/Things Database.thingsdatabase/main.sqlite")))
            if build not in REVIEWED_BUILDS or len(files) != 1 or not files[0].is_file():
                raise _unavailable()
            return cls(files[0])
        except (OSError, ValueError):
            raise _unavailable() from None

    @contextmanager
    def snapshot(self):
        try:
            deadline = monotonic() + SNAPSHOT_SECONDS
            # Use SQLite's live WAL snapshot. Immutable mode would ignore committed WAL data.
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
                db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN")
                _checked_schema(db)
                yield NativeSnapshot(db)
        except (OSError, sqlite3.Error):
            raise _unavailable() from None


def trash_error(target, app_path=None):
    """A clear IN_TRASH error when the exact item is in Things' Trash; None otherwise or when unknown."""
    try:
        with NativeObserver.local(app_path).snapshot() as db:
            state, row = db.trash_state(target)
            if state == "trashed":
                kind = "project" if row["type"] == 1 else "task"
                return BridgeError("IN_TRASH", f"This {kind} is in Things' Trash. Put it back with "
                                   f"things_restore_{kind} before reading or changing it.", affected_id=target)
            if state == "project_trashed":
                parent = row["project"] or db.task(row["heading"])["project"]
                return BridgeError("IN_TRASH", "This task is hidden because its project is in Things' Trash. "
                                   f"Put the project back with things_restore_project (id {parent}).", affected_id=target)
    except Exception:
        return None
    return None


def start_matches(row, when, today=None):
    """Whether a native row shows the requested start: a date, or the Today, Anytime or Someday list."""
    from datetime import date
    if when == "someday":
        return row["start"] == 2 and row["startDate"] is None
    if when == "anytime":
        return row["start"] == 1 and row["startDate"] is None
    if when == "today":
        when = (today or date.today()).isoformat()
        return row["start"] == 1 and things_date(row["startDate"]) == when
    return things_date(row["startDate"]) == when


def things_date(value):
    """Decode Things' packed native date (year << 16 | month << 12 | day << 7) to ISO, or None."""
    if value is None:
        return None
    value = int(value)
    return f"{value >> 16:04d}-{(value >> 12) & 0xF:02d}-{(value >> 7) & 0x1F:02d}"


CHECKLIST_STATUS = {0: "open", 2: "canceled", 3: "completed"}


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

    @staticmethod
    def _reviewed_row(row, kind):
        return (row is not None and row["type"] == TASK_KIND[kind]
                and row["trashed"] == 0 and row["status"] in (0, 2, 3)
                and row["has_repeater"] == 0 and row["has_migration"] == 0)

    @staticmethod
    def _template(row):
        return (row["has_rule"] == 1 and row["rt1_repeatingTemplate"] is None
                and row["leavesTombstone"] == 0 and row["status"] == 0
                and row["rt1_instanceCreationPaused"] in (0, 1))

    def _role(self, row, kind):
        if not self._reviewed_row(row, kind):
            return "unknown"
        if self._template(row):
            return "repeating_template"
        link = row["rt1_repeatingTemplate"]
        if link is not None:
            # A task turned into a repeating one stays as its first copy, without the tombstone mark.
            if (row["has_rule"] or row["leavesTombstone"] not in ((0, 1) if kind == "task" else (0,)) or link == row["uuid"]
                    or any(row[col] != value for col, value in ORDINARY_MARKERS.items()
                           if col not in {"leavesTombstone", "rt1_repeatingTemplate"})):
                return "unknown"
            try:
                template = self.task(link)
            except BridgeError:
                return "unknown"
            if self._reviewed_row(template, kind) and self._template(template):
                return "recurring_occurrence"
            return "unknown"
        # Stop can leave an unlinked live copy with leavesTombstone=1. Null links
        # alone cannot establish that this ID has the ordinary native shape.
        if all(row[col] == value for col, value in ORDINARY_MARKERS.items()):
            return "non_repeating"
        return "unknown"

    def recurrence(self, target, kind="task"):
        """Assess the reviewed native shape and its direct ancestry in one snapshot."""
        row = self.task(target)
        role = self._role(row, kind)
        if not self._reviewed_row(row, kind):
            return RecurrenceAssessment("unknown", "unknown")
        project_id = row["project"]
        heading = None
        if row["heading"] is not None:
            try:
                heading = NativeRef("heading", row["heading"])
                heading_row = self.task(heading.native_id)
            except (BridgeError, ValueError):
                return RecurrenceAssessment(role, "unknown", parent_issue="heading_link_invalid")
            if (kind != "task" or self._role(heading_row, "heading") != "non_repeating"
                    or heading_row["heading"] is not None or heading_row["area"] is not None
                    or heading_row["project"] is None or project_id not in (None, heading_row["project"])):
                return RecurrenceAssessment(role, "unknown", heading=heading, parent_issue="heading_project_unresolved")
            project_id = heading_row["project"]
        if project_id is None:
            return RecurrenceAssessment(role, "no_project")
        if kind != "task" or project_id == target:
            return RecurrenceAssessment(role, "unknown", parent_issue="project_link_conflict")
        try:
            project = NativeRef("project", project_id)
            project_row = self.task(project_id)
        except (BridgeError, ValueError):
            return RecurrenceAssessment(role, "unknown", parent_issue="project_link_invalid")
        if (not self._reviewed_row(project_row, "project") or project_row["project"] is not None
                or project_row["heading"] is not None or row["area"] is not None):
            return RecurrenceAssessment(role, "unknown", project, heading, "project_ancestry_unverified")
        return RecurrenceAssessment(role, self._role(project_row, "project"), project, heading)

    def project_children(self, project, *, include_trashed=False):
        """Return IDs only, including logged children and headings; overflow is unavailable."""
        project = task_id(project)
        rows = self.db.execute(
            """SELECT uuid FROM main.TMTask
               WHERE (project COLLATE BINARY = ? OR heading COLLATE BINARY IN (
                   SELECT uuid FROM main.TMTask WHERE project COLLATE BINARY = ? AND type = 2
               )) AND (? OR trashed IS NOT 1)
               LIMIT 26""",
            (project, project, include_trashed),
        ).fetchall()
        if len(rows) > 25:
            raise _unavailable()
        return {task_id(row["uuid"]) for row in rows}

    @staticmethod
    def ordinary_markers(row):
        """Non-repeating markers, read directly; recurrence() only assesses untrashed rows."""
        return (row["has_rule"] == 0 and row["has_repeater"] == 0 and row["has_migration"] == 0
                and all(row[col] == value for col, value in ORDINARY_MARKERS.items() if col != "has_rule"))

    def schedule(self, row):
        """What must survive a change to one copy of a repeating task: its schedule's identity and rule.

        None if the row is not such a copy. The next date is left out, because Things moves it when a
        copy of an after-completion task is completed or reopened.
        """
        if row is None or row["type"] != 0 or row["rt1_repeatingTemplate"] is None:
            return None
        if self._role({**row, "trashed": 0}, "task") != "recurring_occurrence":
            return None
        found = self.db.execute("""SELECT uuid, status, trashed, rt1_instanceCreationPaused, hex(rt1_recurrenceRule)
                                   FROM main.TMTask WHERE uuid COLLATE BINARY = ?""", (row["rt1_repeatingTemplate"],)).fetchone()
        return tuple(found)

    def changeable(self, row):
        """An ordinary item, or one copy of a repeating task. Never a schedule or a leftover of a stopped one."""
        return self.ordinary_markers(row) or self.schedule(row) is not None

    def trash_state(self, target):
        """'missing', 'not_trashed', 'trashed', or 'project_trashed' (hidden because its project is)."""
        row = self.task(target)
        if row is None:
            return "missing", None
        if row["trashed"] == 1:
            return "trashed", row
        parent = row["project"]
        if parent is None and row["heading"] is not None:
            heading = self.task(row["heading"])
            parent = heading["project"] if heading is not None else None
        project = self.task(parent) if parent is not None else None
        if project is not None and project["trashed"] == 1:
            return "project_trashed", row
        return "not_trashed", row

    def project_contents(self, project):
        """Counts of untrashed children, including headings and logged items, and repeating markers."""
        project = task_id(project)
        row = self.db.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(type = 0), 0) AS tasks,
                      COALESCE(SUM(type = 0 AND status = 0), 0) AS open_tasks,
                      COALESCE(SUM(type = 2), 0) AS headings,
                      COALESCE(SUM(rt1_recurrenceRule IS NOT NULL OR rt1_repeatingTemplate IS NOT NULL
                                   OR repeater IS NOT NULL OR leavesTombstone != 0), 0) AS repeating
               FROM main.TMTask
               WHERE (project COLLATE BINARY = ? OR heading COLLATE BINARY IN (
                   SELECT uuid FROM main.TMTask WHERE project COLLATE BINARY = ? AND type = 2
               )) AND trashed IS NOT 1""",
            (project, project),
        ).fetchone()
        return {key: int(row[key]) for key in ("total", "tasks", "open_tasks", "headings", "repeating")}

    def _area_table(self):
        columns = {row["name"]: row["type"] for row in self.db.execute("PRAGMA main.table_info('TMArea')")}
        if columns.get("uuid") != "TEXT" or columns.get("title") != "TEXT":
            raise _unavailable()

    def area(self, target):
        """One area row (uuid, title), or None."""
        self._area_table()
        return self.db.execute("SELECT uuid, title FROM main.TMArea WHERE uuid COLLATE BINARY = ?",
                               (task_id(target),)).fetchone()

    def area_titles(self):
        self._area_table()
        rows = self.db.execute("SELECT uuid, title FROM main.TMArea LIMIT 501").fetchall()
        if len(rows) > 500:
            raise _unavailable()
        return {row["uuid"]: row["title"] for row in rows}

    def start_bucket(self, target):
        """1 when a Today item sits in This Evening, else 0."""
        row = self.db.execute("SELECT startBucket FROM main.TMTask WHERE uuid COLLATE BINARY = ?", (task_id(target),)).fetchone()
        return 0 if row is None else row["startBucket"]

    def tags(self):
        """Every tag as {uuid: (title, parent uuid or None)}."""
        columns = {row["name"]: row["type"] for row in self.db.execute("PRAGMA main.table_info('TMTag')")}
        if any(columns.get(name) != "TEXT" for name in ("uuid", "title", "parent")):
            raise _unavailable()
        rows = self.db.execute("SELECT uuid, title, parent FROM main.TMTag LIMIT 501").fetchall()
        if len(rows) > 500:
            raise _unavailable()
        return {row["uuid"]: (row["title"], row["parent"]) for row in rows}

    def _tag_links(self):
        columns = {row["name"]: row["type"] for row in self.db.execute("PRAGMA main.table_info('TMTaskTag')")}
        if columns.get("tasks") != "TEXT" or columns.get("tags") != "TEXT":
            raise _unavailable()

    def tag_usage(self, tag):
        """How many tasks and projects outside the Trash carry this exact tag themselves."""
        self._tag_links()
        row = self.db.execute(
            """SELECT COALESCE(SUM(t.type = 0), 0) AS tasks, COALESCE(SUM(t.type = 1), 0) AS projects
               FROM main.TMTaskTag AS link JOIN main.TMTask AS t ON t.uuid = link.tasks
               WHERE link.tags COLLATE BINARY = ? AND t.trashed IS NOT 1""", (task_id(tag),)).fetchone()
        return {"tasks": int(row["tasks"]), "projects": int(row["projects"])}

    def item_tags(self, target):
        """The uuids of the tags set on one exact item, without inherited ones."""
        self._tag_links()
        return {row["tags"] for row in self.db.execute(
            "SELECT tags FROM main.TMTaskTag WHERE tasks COLLATE BINARY = ?", (task_id(target),))}

    def headings(self, project):
        """Headings of one project, in Things' order, with untrashed task counts."""
        project = task_id(project)
        columns = {row["name"]: row["type"] for row in self.db.execute("PRAGMA main.table_info('TMTask')")}
        if columns.get("title") != "TEXT" or columns.get("index") != "INTEGER":
            raise _unavailable()
        rows = self.db.execute(
            """SELECT h.uuid, h.title, h.status,
                      (SELECT COUNT(*) FROM main.TMTask t WHERE t.heading = h.uuid AND t.type = 0 AND t.trashed IS NOT 1) AS tasks,
                      (SELECT COUNT(*) FROM main.TMTask t WHERE t.heading = h.uuid AND t.type = 0 AND t.trashed IS NOT 1 AND t.status = 0) AS open_tasks
               FROM main.TMTask h
               WHERE h.type = 2 AND h.project COLLATE BINARY = ? AND h.trashed IS NOT 1
               ORDER BY h."index", h.uuid LIMIT 101""", (project,)).fetchall()
        if len(rows) > 100 or any(not isinstance(row["title"], str) or len(row["title"]) > 500 for row in rows):
            raise _unavailable()
        return [dict(row) for row in rows]

    def checklist(self, target):
        target = task_id(target)
        rows = self.db.execute(
            """SELECT uuid, title, status FROM main.TMChecklistItem WHERE task COLLATE BINARY = ?
               ORDER BY "index", uuid LIMIT 101""", (target,),
        ).fetchall()
        if len(rows) > 100 or any(not isinstance(row["title"], str) or len(row["title"]) > 500 for row in rows):
            raise _unavailable()
        return [dict(row) for row in rows]
