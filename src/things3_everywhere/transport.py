"""Fixed AppleScript executable, JSON over stdin, no shell or content in argv."""

from pathlib import Path
from threading import Lock
import json
import os
import plistlib
import subprocess
import sys
import xml.etree.ElementTree as ET

from .errors import BridgeError
from .safety import WritePolicy
from . import validation as v

BUNDLE_ID = "com.culturedcode.ThingsMac"
SCRIPT = Path(__file__).with_name("things.applescript")


def find_app(configured: str | None = None) -> Path:
    if sys.platform != "darwin":
        raise BridgeError("MACOS_REQUIRED", "This adapter requires macOS with Things 3 installed.")
    if configured and (not Path(configured).is_absolute() or not configured.endswith(".app")):
        raise BridgeError("INVALID_CONFIG", "THINGS_APP_PATH must be an absolute .app path.")
    candidates = [Path(configured)] if configured else [
        base / name for base in (Path("/Applications"), Path.home() / "Applications")
        for name in ("Things3.app", "Things.app")]
    for app in candidates:
        try:
            with (app / "Contents/Info.plist").open("rb") as stream:
                metadata = plistlib.load(stream)
            if metadata.get("CFBundleIdentifier") == BUNDLE_ID:
                return app
        except (OSError, plistlib.InvalidFileException):
            continue
    raise BridgeError("APP_NOT_FOUND", "Things 3 was not found. Install/open Things, or set "
                      "THINGS_APP_PATH to its app bundle. No database fallback is available.")


def dictionary_summary(app: Path, *, run=subprocess.run) -> dict:
    try:
        result = run(["/usr/bin/sdef", str(app)], capture_output=True, timeout=10, check=False)
    except subprocess.TimeoutExpired:
        raise BridgeError("TIMEOUT", "Reading the Things scripting dictionary timed out.") from None
    except OSError:
        raise BridgeError("DICTIONARY_UNAVAILABLE", "The macOS sdef tool is unavailable.") from None
    if result.returncode:
        raise BridgeError("DICTIONARY_UNAVAILABLE", "The Things scripting dictionary could not be read.")
    try:
        root = ET.fromstring(result.stdout)
    except ET.ParseError:
        raise BridgeError("DICTIONARY_UNAVAILABLE", "Things returned an invalid scripting dictionary.") from None
    properties = {p.get("name") for p in root.iter("property")}
    classes = {p.get("name") for p in root.iter("class")}
    native_classes = {c.get('name'): c for c in root.iter('class')}
    area = native_classes.get('area')
    lists = native_classes.get('list')
    application = native_classes.get('application')
    project = native_classes.get('project')
    todo = native_classes.get('to do')
    area_interface = (area is not None and area.get('code') == 'tsaa' and area.get('inherits') == 'list'
        and lists is not None and lists.get('code') == 'tsls'
        and any(p.get('name') == 'id' and p.get('type') == 'text' and p.get('access') == 'r' for p in lists.findall('property'))
        and any(p.get('name') == 'name' and p.get('type') == 'text' and p.get('access') == 'rw' for p in lists.findall('property'))
        and any(e.get('type') == 'tag' for e in area.findall('element'))
        and any(e.get('type') == 'to do' for e in area.findall('element'))
        and application is not None
        and {'area', 'project'} <= {e.get('type') for e in application.findall('element')}
        and project is not None and project.get('code') == 'tspt' and project.get('inherits') == 'to do'
        and todo is not None and todo.get('code') == 'tstk'
        and any(p.get('name') == 'area' and p.get('type') == 'area' for p in todo.findall('property'))
        and any(p.get('name') == 'project' and p.get('type') == 'project' for p in todo.findall('property'))
        and any(c.get('name') == 'make' and c.get('code') == 'corecrel'
                and any(r.get('type') == 'specifier' for r in c.findall('result')) for c in root.iter('command')))
    required = {"id", "name", "notes", "tag names", "due date", "status"}
    compatible = required <= properties and {"to do", "list", "tag"} <= classes
    return {"required_terms_present": compatible,
            'area_creation_present': bool(area_interface),
            'tag_creation_present': bool(native_classes.get('tag') is not None
                and native_classes['tag'].get('code') == 'tstg'
                and {('id', 'text'), ('name', 'text'), ('parent tag', 'tag')} <= {
                    (p.get('name'), p.get('type')) for p in native_classes['tag'].findall('property')}
                and any(p.get('name') == 'id' and p.get('access') == 'r'
                        for p in native_classes['tag'].findall('property'))
                and application is not None and any(e.get('type') == 'tag' for e in application.findall('element'))
                and any(c.get('name') == 'make' and any(r.get('type') == 'specifier' for r in c.findall('result'))
                        for c in root.iter('command'))),
            "lifecycle_dates_present": {"completion date", "cancellation date"} <= properties,
            "selection_present": any(e.get('type') == 'selected to do' and e.get('access') == 'r'
                                     for e in root.iter('element')) and
                                 any(e.get('name') == 'selected to do' and e.get('code') == 'tslt'
                                     and e.get('inherits') == 'to do' for e in root.iter('class')),
            "show_present": any(e.get('name') == 'show' and e.get('code') == 'THGSshow'
                                for e in root.iter('command')),
            "activation_date_present": any(c.get('name') == 'to do' and c.get('code') == 'tstk'
                                           and any(p.get('name') == 'activation date' and p.get('code') == 'actd'
                                                   and p.get('type') == 'date' and p.get('access') == 'r'
                                                   and p.get('hidden') != 'yes' for p in c.findall('property'))
                                           for c in root.iter('class')),
            "start_date_supported": False, "recurrence_detection_supported": False}


RESTORE_LISTS = ("Inbox", "Anytime", "Someday", "Today")


def restore_start(row):
    """The one list, or future date, that puts a trashed item back with its original start.

    Things keeps an item's project, area and heading while it is in the Trash. A start date that
    has arrived meanwhile belongs in Today, where Things would show the item."""
    from datetime import date
    from .native_observer import things_date
    start = things_date(row["startDate"])
    if start is not None:
        return start if start > date.today().isoformat() else "Today"
    return RESTORE_LISTS[row["start"]]


class AppleScriptTransport:
    def __init__(self, policy=WritePolicy(), *, app_path=None, run=subprocess.run,
                 preflight=None, timeout=20, existing_scope=None):
        self.policy = policy
        self.app_path = app_path
        self.run = run
        self.preflight = preflight or self._preflight
        self.timeout = timeout
        self.existing_scope = existing_scope
        self.automation = 'not_checked'
        self._dictionary_lock = Lock()
        self._dictionary_cache = None

    def _preflight(self):
        app = find_app(self.app_path)
        with self._dictionary_lock:
            signature = self._dictionary_signature(app)
            if signature is not None and self._dictionary_cache and self._dictionary_cache[0] == signature:
                return self._dictionary_cache[1]
            self._dictionary_cache = None
            summary = dictionary_summary(app, run=self.run)
            if not summary["required_terms_present"]:
                raise BridgeError("UNSUPPORTED_INTERFACE", "The installed Things dictionary lacks required terms.")
            if signature is not None and signature == self._dictionary_signature(app):
                self._dictionary_cache = (signature, summary)
            return summary

    @staticmethod
    def _dictionary_signature(app):
        contents = app / "Contents"
        info = contents / "Info.plist"
        try:
            with info.open("rb") as stream:
                if plistlib.load(stream).get("OSAScriptingDefinition") != "Things.sdef":
                    return None
            files = (info, contents / "Resources" / "Things.sdef")
            return (app.resolve(), *((stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
                                     for stat in (path.stat() for path in files)))
        except (OSError, plistlib.InvalidFileException):
            return None

    def _validate_existing_target(self, payload):
        from .native_observer import NativeObserver

        expected_status = {"open": 0, "canceled": 2, "completed": 3}[payload["status"]]
        observer = NativeObserver.local(self.app_path)
        with observer.snapshot() as db:
            target = payload["id"]
            assessment = db.recurrence(target)
            if assessment.own_role not in {"non_repeating", "recurring_occurrence"} or assessment.project_role not in {"non_repeating", "no_project"}:
                raise BridgeError("RECURRENCE_UNSAFE", "Could not establish an ordinary task and ordinary project ancestry on this build.")
            row = db.task(target)
            row["schedule"] = db.schedule(row)
            project_id = assessment.project.native_id if assessment.project is not None else None
            if (row["status"] != expected_status
                    or {"project_id": project_id, "area_id": row["area"]} != payload["parent_context"]):
                raise BridgeError("TASK_STATE_CHANGED", "Native status or placement differs from the current Things read. Read the exact target again.")
            if "when" in payload["fields"] and row["reminderTime"] is not None:
                raise BridgeError("REMINDER_PRESERVATION_UNVERIFIED", "Use Things to reschedule this task with its reminder.")
            fields = payload["fields"]
            if "area_id" in fields:
                if project_id is not None or row["project"] is not None or row["heading"] is not None:
                    raise BridgeError("DESTINATION_INELIGIBLE", "Only tasks outside projects can be moved into or out of an area.")
                self._check_area_destination(db, row, fields["area_id"])
            if "project_id" in fields or "destination" in fields:
                if row["heading"] is not None or row["reminderTime"] is not None:
                    raise BridgeError("DESTINATION_INELIGIBLE", "Use Things to move tasks filed under headings or with a reminder.")
                source = db.task(project_id) if project_id is not None else None
                if source is not None and source["status"] != 0:
                    raise BridgeError("DESTINATION_INELIGIBLE", "Movement requires an open source project.")
                if source is None and "destination" in fields and row["start"] != 0:
                    raise BridgeError("DESTINATION_INELIGIBLE", "Only a task in a project can be moved to Inbox.")
                if "project_id" in fields:
                    destination = fields["project_id"]
                    dest = db.task(destination)
                    role = db.recurrence(destination, "project")
                    if (role.own_role, role.project_role) != ("non_repeating", "no_project") or dest["status"] != 0:
                        raise BridgeError("DESTINATION_INELIGIBLE", "Movement requires an exact open ordinary destination project.")
                elif row["startDate"] is not None:
                    raise BridgeError("DESTINATION_INELIGIBLE", "Use Things to move a scheduled task to Inbox.")
            return observer, row

    def _validate_delete_target(self, payload):
        """Native preconditions for moving one task or project to Trash, from one snapshot."""
        from .native_observer import NativeObserver

        kind = payload["kind"]
        observer = NativeObserver.local(self.app_path)
        with observer.snapshot() as db:
            target = payload["id"]
            row = db.task(target)
            if row is None:
                raise BridgeError("NOT_FOUND", "No task or project exists with that stable ID.")
            if row["trashed"] != 0:
                raise BridgeError("IN_TRASH", "This item is already in Things' Trash.")
            assessment = db.recurrence(target, kind)
            row["schedule"] = db.schedule(row)
            if (assessment.own_role != "non_repeating" and row["schedule"] is None) or assessment.project_role not in {"non_repeating", "no_project"}:
                raise BridgeError("RECURRENCE_UNSAFE", "Could not establish an ordinary, non-repeating item on this build.")
            expected_status = {"open": 0, "canceled": 2, "completed": 3}[payload["status"]]
            if kind == "task":
                project_id = assessment.project.native_id if assessment.project is not None else None
                parent = {"project_id": project_id, "area_id": row["area"]}
                contents = None
            else:
                parent = {"area_id": row["area"]}
                contents = db.project_contents(target)
                if contents["repeating"]:
                    raise BridgeError("RECURRENCE_UNSAFE", "This project contains repeating tasks. Delete it in Things instead.")
            if row["status"] != expected_status or parent != payload["parent_context"]:
                raise BridgeError("TASK_STATE_CHANGED", "Native status or placement differs from the current Things read. Read the exact target again.")
            return observer, row, contents

    @staticmethod
    def _check_area_destination(db, row, destination):
        if destination is None and row["area"] is None:
            raise BridgeError("DESTINATION_INELIGIBLE", "This item is not in an area.")
        if destination is not None:
            if db.area(destination) is None:
                raise BridgeError("NOT_FOUND", "No area exists with that stable ID.")
            if row["area"] == destination:
                raise BridgeError("DESTINATION_INELIGIBLE", "This item is already in that area.")

    def _validate_heading_destination(self, heading_id):
        """An open heading in an open, ordinary, untrashed project; returns (observer, heading row, project id)."""
        from .native_observer import NativeObserver

        observer = NativeObserver.local(self.app_path)
        with observer.snapshot() as db:
            heading = db.task(heading_id)
            if heading is None:
                raise BridgeError("NOT_FOUND", "No heading exists with that stable ID.")
            if heading["type"] != 2 or heading["project"] is None:
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "Target is not a heading in a project.")
            project = db.task(heading["project"])
            if heading["trashed"] != 0 or project is None or project["trashed"] != 0:
                raise BridgeError("IN_TRASH", "This heading or its project is in Things' Trash.")
            if heading["status"] != 0 or project["status"] != 0 or project["type"] != 1:
                raise BridgeError("DESTINATION_INELIGIBLE", "The heading and its project must both be open.")
            assessment = db.recurrence(heading["project"], "project")
            if assessment.own_role != "non_repeating" or db.project_contents(heading["project"])["repeating"]:
                raise BridgeError("RECURRENCE_UNSAFE", "This project repeats or contains repeating tasks. Add the task in Things.")
            title = db.db.execute("SELECT title FROM main.TMTask WHERE uuid = ?", (heading_id,)).fetchone()["title"]
            return observer, {"id": heading_id, "title": title}, heading["project"]

    def _validate_area_target(self, payload):
        from .native_observer import NativeObserver

        observer = NativeObserver.local(self.app_path)
        with observer.snapshot() as db:
            row = db.area(payload["id"])
            if row is None:
                raise BridgeError("NOT_FOUND", "No area exists with that stable ID.")
            title = payload["fields"].get("title")
            if title is not None and any(uuid != payload["id"] and isinstance(other, str) and other.casefold() == title.casefold()
                                         for uuid, other in db.area_titles().items()):
                raise BridgeError("AREA_NAME_EXISTS", "Another area already has that name.")
            return observer, row

    @staticmethod
    def _verify_area(payload, observer):
        target = payload["id"]
        try:
            with observer.snapshot() as db:
                after = db.area(target)
            if after is None or ("title" in payload["fields"] and after["title"] != payload["fields"]["title"]):
                raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the area change, but it could not be confirmed. Inspect the area before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_area", verification_code="POSTCONDITION_MISMATCH") from None

    def _validate_tag_target(self, payload):
        """Native preconditions for renaming or nesting one exact tag; returns (observer, all tags, usage)."""
        from .native_observer import NativeObserver
        from .tag_creation import folded, validate_hierarchy

        observer, target, fields = NativeObserver.local(self.app_path), payload["id"], payload["fields"]
        with observer.snapshot() as db:
            tags = db.tags()
            if target not in tags:
                raise BridgeError("NOT_FOUND", "No tag exists with that stable ID.")
            validate_hierarchy([{"id": id, "parent_tag_id": parent} for id, (_, parent) in tags.items()])
            if "title" in fields and any(id != target and folded(title or "") == folded(fields["title"])
                                         for id, (title, _) in tags.items()):
                raise BridgeError("TAG_NAME_EXISTS", "Another tag already has that name.")
            if "parent_id" in fields:
                parent = fields["parent_id"]
                if parent not in tags:
                    raise BridgeError("NOT_FOUND", "No parent tag exists with that stable ID.")
                while parent is not None:
                    if parent == target:
                        raise BridgeError("TAG_HIERARCHY_INVALID", "A tag cannot go under itself or one of its own nested tags.")
                    parent = tags[parent][1]
            return observer, tags, db.tag_usage(target)

    @staticmethod
    def _verify_tag(payload, observer, before):
        target, fields = payload["id"], payload["fields"]
        try:
            with observer.snapshot() as db:
                after = db.tags().get(target)
            if after != (fields.get("title", before[target][0]), fields.get("parent_id", before[target][1])):
                raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the tag change, but it could not be confirmed. Inspect the tag before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_tag", verification_code="POSTCONDITION_MISMATCH") from None

    def _validate_project_target(self, payload):
        """Native preconditions for editing one exact ordinary project, from one snapshot."""
        from .native_observer import NativeObserver

        observer = NativeObserver.local(self.app_path)
        with observer.snapshot() as db:
            target = payload["id"]
            row = db.task(target)
            if row is None:
                raise BridgeError("NOT_FOUND", "No project exists with that stable ID.")
            if row["type"] != 1:
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "Target is not a project.")
            if row["trashed"] != 0:
                raise BridgeError("IN_TRASH", "This project is in Things' Trash. Put it back with things_restore_project before changing it.")
            assessment = db.recurrence(target, "project")
            if assessment.own_role != "non_repeating" or assessment.project_role not in {"non_repeating", "no_project"}:
                raise BridgeError("RECURRENCE_UNSAFE", "Could not establish an ordinary, non-repeating project on this build.")
            contents = db.project_contents(target)
            if contents["repeating"]:
                raise BridgeError("RECURRENCE_UNSAFE", "This project contains repeating tasks. Change it in Things instead.")
            expected_status = {"open": 0, "canceled": 2, "completed": 3}[payload["status"]]
            if row["status"] != expected_status or {"area_id": row["area"]} != payload["parent_context"]:
                raise BridgeError("TASK_STATE_CHANGED", "Native status or area differs from the current Things read. Read the project again.")
            if "when" in payload["fields"] and row["reminderTime"] is not None:
                raise BridgeError("REMINDER_PRESERVATION_UNVERIFIED", "Use Things to reschedule this project with its reminder.")
            if "area_id" in payload["fields"]:
                self._check_area_destination(db, row, payload["fields"]["area_id"])
            return observer, row, contents

    @staticmethod
    def _verify_project(payload, observer, before, contents):
        """Native postconditions: same project and place, requested change present, nothing else moved."""
        from .native_observer import start_matches, things_date

        target = payload["id"]
        fields = payload["fields"]
        status_code = {"open": 0, "canceled": 2, "completed": 3}
        try:
            with observer.snapshot() as db:
                after = db.task(target)
                expected_area = fields["area_id"] if "area_id" in fields else before["area"]
                if after is None or after["type"] != 1 or after["trashed"] != 0 or after["area"] != expected_area or any(
                        after[key] != before[key] for key in ("project", "heading")):
                    raise ValueError()
                now = db.project_contents(target)
            if now["total"] != contents["total"] or now["repeating"]:
                raise ValueError()
            if "status" in fields:
                if after["status"] != status_code[fields["status"]]:
                    raise ValueError()
                # Things closes every open task with the project; reopening leaves them as they are.
                if fields["status"] != "open" and now["open_tasks"] != 0:
                    raise ValueError()
                if fields["status"] == "open" and now["open_tasks"] != contents["open_tasks"]:
                    raise ValueError()
            else:
                if after["status"] != before["status"] or now["open_tasks"] != contents["open_tasks"]:
                    raise ValueError()
                if "when" in fields and not start_matches(after, fields["when"]):
                    raise ValueError()
                if "deadline" in fields and things_date(after["deadline"]) != fields["deadline"]:
                    raise ValueError()
                if "when" not in fields and after["startDate"] != before["startDate"]:
                    raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the project change, but it could not be confirmed. Inspect the project before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_project", verification_code="POSTCONDITION_MISMATCH") from None

    def _validate_restore_target(self, target, kind):
        """Native preconditions for putting one item back; returns its original list."""
        from .native_observer import NativeObserver

        observer = NativeObserver.local(self.app_path)
        unsupported = "Put this item back in Things instead: "
        with observer.snapshot() as db:
            state, row = db.trash_state(target)
            if state == "missing":
                raise BridgeError("NOT_FOUND", "No task or project exists with that stable ID.")
            if state == "project_trashed":
                raise BridgeError("IN_TRASH", "This task is hidden because its project is in Things' Trash. Restore the project instead.")
            if state == "not_trashed":
                raise BridgeError("NOT_IN_TRASH", "This item is not in Things' Trash.")
            if row["type"] != {"task": 0, "project": 1}[kind]:
                raise BridgeError("ITEM_KIND_UNSUPPORTED", "The item in Trash is not a " + kind + ".")
            row["schedule"] = db.schedule(row)
            if not db.changeable(row):
                raise BridgeError("RECURRENCE_UNSAFE", "Repeating items cannot be restored through the bridge. " + unsupported.split(": ")[0] + ".")
            if row["status"] != 0:
                raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "scripting would reopen a completed or canceled item and lose its date.")
            if row["reminderTime"] is not None:
                raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "items with a reminder are not supported.")
            if row["area"] is not None and db.area(row["area"]) is None:
                raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "its area no longer exists.")
            contents = None
            if kind == "project":
                if row["project"] is not None or row["heading"] is not None or row["start"] not in (1, 2):
                    raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "its original place is not one the bridge can verify.")
                contents = db.project_contents(target)
                if contents["repeating"]:
                    raise BridgeError("RECURRENCE_UNSAFE", "This project contains repeating tasks. Put it back in Things instead.")
            else:
                parent = row["project"]
                if row["heading"] is not None:
                    heading = db.task(row["heading"])
                    if (heading is None or heading["type"] != 2 or heading["trashed"] != 0 or heading["status"] != 0
                            or heading["project"] is None or parent not in (None, heading["project"])):
                        raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "its heading is missing, archived or in Trash.")
                    parent = heading["project"]
                if parent is not None:
                    project = db.task(parent)
                    if project is None or project["type"] != 1 or project["trashed"] != 0 or project["status"] != 0:
                        raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "its project is missing, closed or in Trash.")
                if row["start"] not in (0, 1, 2) or (row["start"] == 0 and (
                        parent is not None or row["area"] is not None or row["startDate"] is not None)):
                    raise BridgeError("RESTORE_UNSUPPORTED", unsupported + "its original place is not one the bridge can verify.")
                row["parent_project"] = parent
            destination = restore_start(row)
            row["was_evening"] = destination == "Today" and db.start_bucket(target) == 1
            return observer, row, contents, destination

    @staticmethod
    def _verify_restored(payload, observer, before):
        from .native_observer import start_matches

        target = payload["id"]
        try:
            with observer.snapshot() as db:
                after = db.task(target)
                schedule = db.schedule(after)
            if after is None or schedule != before.get("schedule") or after["trashed"] != 0 or any(after[key] != before[key] for key in (
                    "type", "status", "reminderTime", "deadline", "area", "project", "heading")):
                raise ValueError()
            if payload["list"] == "Today":
                if not start_matches(after, "today"):
                    raise ValueError()
            elif after["start"] != before["start"] or after["startDate"] != before["startDate"]:
                raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the restore, but the item could not be confirmed back in its original place. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_restore", verification_code="POSTCONDITION_MISMATCH") from None

    @staticmethod
    def _verify_deleted(payload, observer, before):
        target = payload["id"]
        try:
            with observer.snapshot() as db:
                after = db.task(target)
                schedule = db.schedule(after)
            if after is None or schedule != before.get("schedule") or after["trashed"] != 1 or any(
                    after[key] != before[key] for key in ("type", "status", "area", "project", "heading")):
                raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the deletion, but the item could not be confirmed in Trash. Inspect Things before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_trash", verification_code="POSTCONDITION_MISMATCH") from None

    @staticmethod
    def _verify_existing_structure(payload, observer, before):
        from .native_observer import start_matches

        target = payload["id"]
        try:
            with observer.snapshot() as db:
                after = db.task(target)
                schedule = db.schedule(after)
            if after is None or schedule != before.get("schedule") or after["trashed"] != 0 or after["heading"] != before["heading"]:
                raise ValueError()
            if "destination" in payload["fields"] and after["start"] != 0:
                raise ValueError()
            if "project_id" in payload["fields"] and (
                    after["project"] != payload["fields"]["project_id"] or after["area"] is not None
                    or after["start"] != (before["start"] or 1)  # an Inbox task lands in Anytime
                    or any(after[key] != before[key] for key in (
                        "startDate", "deadline", "checklistItemsCount", "openChecklistItemsCount"))):
                raise ValueError()
            if "area_id" in payload["fields"] and (after["area"] != payload["fields"]["area_id"] or after["project"] is not None):
                raise ValueError()
            if "when" in payload["fields"] and not start_matches(after, payload["fields"]["when"]):
                raise ValueError()
            if set(payload["fields"]) & {"title", "notes", "tags", "deadline"} and any(
                    after[key] != before[key] for key in ("reminderTime", "checklistItemsCount", "openChecklistItemsCount")):
                raise ValueError()
        except (BridgeError, ValueError):
            raise BridgeError("WRITE_UNVERIFIED", "Things acknowledged the edit, but the task structure could not be verified. Inspect the exact task before retrying.",
                              outcome="accepted_unverified", affected_id=target,
                              verification_stage="native_structure", verification_code="POSTCONDITION_MISMATCH") from None

    def call(self, operation, payload):
        if operation not in {"today", "inbox", "search", "get", "get_tasks", "selected_tasks", "prepare_show", "show_item", "create", "inspect_task", "show_task", "verify_task", "workspace_collections", "workspace_tasks", "workspace_notes", "prepare_creation", "inspect_creation", "get_collection", "get_task_parent", "prepare_project", "inspect_project", "inspect_move", "prepare_area", "create_area", "inspect_area", "prepare_tag", "create_tag", "inspect_tag", "inspect_tag_usage", "mutate_existing", "mutate_project", "mutate_area", "mutate_tag", "get_closed_project", "delete_existing", "inspect_trash", "restore_existing"}:
            raise BridgeError("UNSUPPORTED_OPERATION", "This transport operation is not available.")
        activation_requested = v.boolean(payload.get('include_activation_date', False), 'include_activation_date')
        if 'include_activation_date' in payload and operation not in {'get', 'get_task_parent', 'get_tasks', 'workspace_tasks'}:
            v.invalid('This internal operation does not support activation-date projection.')
        workspace = operation.startswith("workspace_")
        existing = operation == "mutate_existing"
        deleting = operation == "delete_existing"
        restoring = operation == "restore_existing"
        project_edit = operation == "mutate_project"
        area_edit = operation == "mutate_area"
        tag_edit = operation == "mutate_tag"
        writing = existing or deleting or restoring or project_edit or area_edit or tag_edit or operation in {"create", "create_area", "create_tag"}
        area_operation = operation in {'prepare_area', 'create_area', 'inspect_area'}
        tag_operation = operation in {'prepare_tag', 'create_tag', 'inspect_tag', 'inspect_tag_usage'} or (workspace and payload.get('kind') == 'tag')
        navigating = operation == 'show_item'
        projected = operation in {"today", "inbox", "search", "get", "get_task_parent"}
        if "include_notes" in payload and not projected and operation not in {"get_collection", "get_closed_project", "get_tasks", "selected_tasks"}:
            v.invalid("This internal operation does not support a notes projection.")
        include_notes = v.boolean(payload.get("include_notes", True), "include_notes") if projected else None
        if existing:
            from .details import parent_record
            if type(payload) is not dict or set(payload) != {"id", "fields", "status", "parent_context", "execution"}:
                v.invalid("Unknown native task mutation arguments.")
            self.policy.require(payload["execution"])
            fields = v.update_fields(payload["fields"])
            v.require_native_update(fields)
            status = payload["status"]
            v.require_task_transition(fields, status)
            parent = parent_record(payload["parent_context"])
            payload = {"id": v.task_id(payload["id"]), "fields": fields, "status": status,
                       "parent_context": parent, "execution": "execute"}
        elif area_edit:
            if type(payload) is not dict or set(payload) != {"id", "fields", "execution"}:
                v.invalid("Unknown native area mutation arguments.")
            self.policy.require(payload["execution"])
            fields = v.area_update_fields(payload["fields"])
            v.require_native_update(fields)
            payload = {"id": v.task_id(payload["id"]), "fields": fields, "execution": "execute"}
        elif tag_edit:
            if type(payload) is not dict or set(payload) != {"id", "fields", "execution"}:
                v.invalid("Unknown native tag mutation arguments.")
            self.policy.require(payload["execution"])
            fields = v.tag_update_fields(payload["fields"])
            v.require_native_update(fields)
            payload = {"id": v.task_id(payload["id"]), "fields": fields, "execution": "execute"}
        elif operation == "get_closed_project":
            if type(payload) is not dict or set(payload) != {"id", "include_notes"}:
                v.invalid("Closed project reads need an exact ID and a notes choice.")
            payload = {"id": v.task_id(payload["id"]), "include_notes": v.boolean(payload["include_notes"], "include_notes")}
        elif project_edit:
            if type(payload) is not dict or set(payload) != {"id", "fields", "status", "parent_context", "execution"}:
                v.invalid("Unknown native project mutation arguments.")
            self.policy.require(payload["execution"])
            fields = v.project_update_fields(payload["fields"])
            v.require_native_update(fields)
            v.require_project_transition(fields, payload["status"])
            context = payload["parent_context"]
            if type(context) is not dict or set(context) != {"area_id"} or (
                    context["area_id"] is not None and v.task_id(context["area_id"]) != context["area_id"]):
                v.invalid("Project edits need the project's exact area context.")
            payload = {"id": v.task_id(payload["id"]), "fields": fields, "status": payload["status"],
                       "parent_context": context, "execution": "execute"}
        elif deleting:
            from .details import parent_record
            if type(payload) is not dict or set(payload) != {"id", "kind", "status", "parent_context", "execution"}:
                v.invalid("Unknown native deletion arguments.")
            self.policy.require(payload["execution"])
            kind = payload["kind"]
            if kind not in ("task", "project") or payload["status"] not in ("open", "completed", "canceled"):
                v.invalid("Deletion needs kind task or project and a native status.")
            context = payload["parent_context"]
            if kind == "task":
                context = parent_record(context)
            elif type(context) is not dict or set(context) != {"area_id"} or (
                    context["area_id"] is not None and v.task_id(context["area_id"]) != context["area_id"]):
                v.invalid("Project deletion needs its exact area context.")
            payload = {"id": v.task_id(payload["id"]), "kind": kind, "status": payload["status"],
                       "parent_context": context, "execution": "execute"}
        elif restoring or operation == "inspect_trash":
            keys = {"id", "kind", "list", "execution"} if restoring else {"id", "kind"}
            if type(payload) is not dict or set(payload) != keys or payload["kind"] not in ("task", "project"):
                v.invalid("Unknown Trash arguments.")
            if restoring:
                self.policy.require(payload["execution"])
                if payload["list"] not in RESTORE_LISTS:
                    try:
                        v.iso_date(payload["list"])
                    except BridgeError:
                        v.invalid("Unsupported restore destination.")
            payload = {**payload, "id": v.task_id(payload["id"])}
        elif area_operation:
            from .area_creation import request_value
            if operation == 'inspect_area':
                if type(payload) is not dict or set(payload) != {'id'}:
                    v.invalid('Area inspection requires one exact ID.')
                payload = {'id': v.task_id(payload['id'])}
            else:
                keys = {'fields', 'execution'} if writing else {'fields'}
                if type(payload) is not dict or set(payload) != keys:
                    v.invalid('Unknown native area arguments.')
                if writing:
                    self.policy.require(payload['execution'])
                payload = {**request_value(payload['fields']), **({'execution': 'execute'} if writing else {})}
        elif tag_operation and not workspace:
            from .tag_creation import request_value
            if operation in {'inspect_tag', 'inspect_tag_usage'}:
                if type(payload) is not dict or set(payload) != {'id'}:
                    v.invalid('Tag inspection requires one exact ID.')
                payload = {'id': v.task_id(payload['id'])}
            else:
                keys = {'fields', 'execution'} if writing else {'fields'}
                if type(payload) is not dict or set(payload) != keys:
                    v.invalid('Unknown native tag arguments.')
                if writing:
                    self.policy.require(payload['execution'])
                payload = {**request_value(payload['fields']), **({'execution': 'execute'} if writing else {})}
        elif operation in {'prepare_show', 'show_item'}:
            from .ui import show_request
            if type(payload) is not dict or set(payload) != {'kind', 'id', 'execution'}:
                v.invalid('Unknown internal navigation arguments.')
            payload = show_request(**payload)
            if payload['execution'] != ('show' if navigating else 'preview'):
                v.invalid('Navigation operation and execution must agree.')
        elif operation == 'selected_tasks':
            if type(payload) is not dict or set(payload) != {'include_notes'}:
                v.invalid('Unknown internal selection arguments.')
            payload = {'include_notes': v.boolean(payload['include_notes'], 'include_notes')}
        elif workspace:
            from .workspace import KINDS, scope_value
            if operation == 'workspace_collections':
                if set(payload) - {'kind', 'include_open_counts'}:
                    v.invalid('Unknown collection arguments.')
                if payload.get('kind') not in KINDS:
                    v.invalid('Unsupported collection kind.')
                include_counts = v.boolean(payload.get('include_open_counts', False), 'include_open_counts')
                if include_counts and payload['kind'] != 'project':
                    v.invalid('Project counts require project discovery.')
                payload = {'kind': payload['kind'], **({'include_open_counts': True} if include_counts else {})}
            else:
                checked = {'scope': scope_value(payload.get('scope'))}
                if operation == 'workspace_tasks' and 'history' in payload:
                    from .workspace import native_history_value
                    checked['history'] = native_history_value(checked['scope'], payload['history'])
                if 'logbook_project_id' in payload:
                    if operation != 'workspace_tasks' or checked['scope'] != {'kind': 'builtin', 'id': 'Logbook'}:
                        v.invalid('Native historical project selection requires explicit Logbook scope.')
                    checked['logbook_project_id'] = v.task_id(payload['logbook_project_id'])
                if operation == 'workspace_notes':
                    ids = payload.get('ids')
                    if type(ids) is not list or not 1 <= len(ids) <= 100:
                        v.invalid('Notes require one to 100 stable IDs.')
                    checked['ids'] = [v.task_id(id) for id in ids]
                    if 'byte_limit' in payload:
                        from .workspace import NOTES_SEARCH_BYTES
                        budget = payload['byte_limit']
                        if type(budget) is not int or not 0 <= budget <= NOTES_SEARCH_BYTES:
                            v.invalid('Invalid internal notes-search byte limit.')
                        checked['byte_limit'] = budget
                payload = checked
        elif operation == "get_tasks":
            from .batch import request_value
            if type(payload) is not dict or set(payload) - {'ids', 'include_notes', 'include_parent', 'include_activation_date', 'include_membership'}:
                v.invalid('Unknown internal batch arguments.')
            payload = request_value(payload.get('ids'), payload.get('include_notes', False),
                                    payload.get('include_parent', False), activation_requested,
                                    payload.get('include_membership', False))
        elif operation == 'prepare_project':
            from .project_creation import request_value
            if type(payload) is not dict or set(payload) - {'fields', 'area_id'}:
                v.invalid('Unknown internal project arguments.')
            payload = request_value(payload.get('fields'), payload.get('area_id'))
        elif operation == 'inspect_move':
            from .details import movement_destination
            if type(payload) is not dict or set(payload) != {'id', 'destination'}:
                v.invalid('Movement inspection requires exact task and typed destination IDs.')
            payload = {'id': v.task_id(payload['id']), 'destination': movement_destination(payload['destination'])}
        elif operation == 'inspect_project':
            if type(payload) is not dict or 'id' not in payload or set(payload) - {'id', 'area_id'}:
                v.invalid('Project inspection requires one exact ID and optional exact area_id.')
            payload = {key: v.task_id(value) for key, value in payload.items()}
        elif operation == "get_collection":
            from .details import collection_request
            payload = collection_request(payload.get("kind"), payload.get("id"), payload.get("include_notes", False))
        elif writing or operation == "prepare_creation":
            destination = v.destination(payload.get("destination"))
            fields = v.creation_fields(payload.get("fields"), destination)
            if writing:
                self.policy.require(payload.get("execution", "preview"), creation=(fields, destination))
                v.require_creation_support(fields, destination)
                if destination["kind"] != "builtin":
                    raise BridgeError("UNSUPPORTED_CREATION_COMBINATION", "AppleScript creation is restricted to Inbox.")
            payload = {"fields": fields, "destination": destination,
                       "execution": "execute" if writing else "preview"}
        elif operation in {"get", "inspect_task", "show_task", "verify_task", "inspect_creation", "get_task_parent"}:
            checked = {"id": v.task_id(payload.get("id"))}
            if operation == "inspect_creation" and "destination" in payload:
                checked["destination"] = v.destination(payload["destination"])
            payload = checked
        elif operation == "search":
            payload = {"query": v.text(payload.get("query"), "query", 500, nonempty=True),
                       "limit": v.limit(payload.get("limit", 50))}
        else:
            payload = {"limit": v.limit(payload.get("limit", 50))}
        if projected:
            payload["include_notes"] = include_notes
        if activation_requested:
            payload['include_activation_date'] = True
        interface = self.preflight()
        if area_operation and (not isinstance(interface, dict) or not interface.get('area_creation_present')):
            raise BridgeError('UNSUPPORTED_INTERFACE', 'The installed dictionary lacks the required public typed area interface.')
        if tag_operation and (not isinstance(interface, dict) or not interface.get('tag_creation_present')):
            raise BridgeError('UNSUPPORTED_INTERFACE', 'The installed dictionary lacks the required public typed tag interface.')
        if activation_requested and isinstance(interface, dict) and not interface.get('activation_date_present'):
            raise BridgeError('UNSUPPORTED_INTERFACE', 'The installed Things dictionary lacks the public activation-date property.')
        if isinstance(interface, dict):
            feature = 'selection_present' if operation == 'selected_tasks' else 'show_present'
            if operation in {'selected_tasks', 'prepare_show', 'show_item'} and not interface.get(feature):
                raise BridgeError('UNSUPPORTED_INTERFACE', 'The installed Things dictionary lacks the requested public UI interface.')
        if workspace and payload.get('history') and isinstance(interface, dict) and not interface.get('lifecycle_dates_present'):
            raise BridgeError('UNSUPPORTED_INTERFACE', 'The installed Things dictionary lacks lifecycle date properties.')
        request = json.dumps({**payload, "operation": operation}, ensure_ascii=True).encode("utf-8")
        if (area_operation or tag_operation) and len(request) > 8192:
            v.invalid('Native area request exceeds the input byte budget.')
        if operation == 'get_tasks':
            from .batch import REQUEST_BYTES
            if len(request) > REQUEST_BYTES:
                v.invalid('Batch request exceeds the input byte budget.')
        env = dict(os.environ)
        permission = False
        env['THINGS_ALLOW_WRITES'] = 'false'
        try:
            script = SCRIPT.with_name("workspace.applescript") if workspace else SCRIPT
            if area_operation:
                script = SCRIPT.with_name('area_creation.applescript')
            if tag_operation:
                script = SCRIPT.with_name('tag_creation.applescript')
            if not script.is_file():
                raise BridgeError('SCRIPT_UNAVAILABLE', 'A bundled native script is missing. Reinstall the complete package before retrying.')
            if existing:
                observer, before = self._validate_existing_target(payload)
                if self.existing_scope is not None:
                    self.existing_scope(payload)
                from .permissions import existing_capability
                permission = self.policy.dispatch(existing_capability(payload['fields']))
            elif restoring:
                observer, before, _, destination = self._validate_restore_target(payload["id"], payload["kind"])
                if destination != payload["list"]:
                    raise BridgeError("TASK_STATE_CHANGED", "The item's original place changed since it was read. Read it again.")
                permission = self.policy.dispatch('restore_tasks' if payload['kind'] == 'task' else 'restore_projects')
            elif area_edit:
                observer, before = self._validate_area_target(payload)
                permission = self.policy.dispatch('edit_areas')
            elif tag_edit:
                observer, before, _ = self._validate_tag_target(payload)
                permission = self.policy.dispatch('edit_tags')
            elif project_edit:
                observer, before, contents = self._validate_project_target(payload)
                from .permissions import project_capability
                permission = self.policy.dispatch(project_capability(payload['fields']))
            elif deleting:
                observer, before, _ = self._validate_delete_target(payload)
                permission = self.policy.dispatch('delete_tasks' if payload['kind'] == 'task' else 'delete_projects')
            elif operation == 'create':
                permission = self.policy.creation_dispatch(payload['fields'], payload['destination'])
            elif writing:
                permission = self.policy.dispatch({'create_area': 'create_areas', 'create_tag': 'create_tags'}[operation])
            env['THINGS_ALLOW_WRITES'] = 'true' if writing and permission else 'false'
            result = self.run(["/usr/bin/osascript", str(script)], input=request,
                              capture_output=True, timeout=self.timeout, check=False, env=env)
        except subprocess.TimeoutExpired:
            raise BridgeError("TIMEOUT", "Things did not respond within the subprocess timeout. "
                              "Inspect Things before retrying a write.",
                              outcome="unknown" if writing or navigating else "not_attempted") from None
        except OSError:
            raise BridgeError("SCRIPT_UNAVAILABLE", "The macOS scripting process could not be started.") from None
        if result.returncode:
            # Compilation and process errors may contain private content; never echo stderr.
            code = "PERMISSION_DENIED" if b"(-1743)" in result.stderr else "SCRIPT_FAILED"
            if code == 'PERMISSION_DENIED':
                self.automation = 'denied'
            raise BridgeError(code, "AppleScript failed. Check Things installation and Automation permission "
                              "for the launching app; inspect Things before retrying a write.",
                              outcome="unknown" if writing or navigating else "not_attempted")
        try:
            if (area_operation or (tag_operation and not workspace and operation != 'inspect_tag_usage')) and len(result.stdout) > 200000:
                raise ValueError()
            if operation == 'get_tasks':
                from .batch import MAX_BYTES, limit_error
                if len(result.stdout) > MAX_BYTES:
                    raise limit_error()
            if operation == 'selected_tasks' and len(result.stdout) > 2_000_000:
                from .ui import selection_limit
                raise selection_limit()
            if operation in {'prepare_project', 'inspect_project'} and len(result.stdout) > 200000:
                raise BridgeError('PROPERTY_LIMIT', 'Project observation exceeds the response bound.')
            if len(result.stdout) > 4_000_000:
                if operation == 'workspace_notes' and 'byte_limit' in payload:
                    raise BridgeError('NOTES_SEARCH_LIMIT', 'Notes response exceeds the transport budget. Narrow the scope or summary filters.')
                raise ValueError()
            response = json.loads(result.stdout)
            if type(response) is not dict or type(response.get("ok")) is not bool:
                raise ValueError()
        except (ValueError, UnicodeDecodeError):
            raise BridgeError("INVALID_RESPONSE", "AppleScript returned an invalid or oversized response.",
                              outcome="unknown" if writing or navigating else "not_attempted") from None
        if response["ok"]:
            self.automation = 'observed'
        else:
            if response.get('error_number') == -1743:
                self.automation = 'denied'
            errors = {
                -1743: ("PERMISSION_DENIED", "Allow the launching app to control Things in System Settings → "
                        "Privacy & Security → Automation. Full Disk Access is not needed."),
                -1712: ("TIMEOUT", "The Things Apple Event timed out. Inspect Things before retrying a write."),
                -1728: ("NOT_FOUND", "No task exists with that stable ID."),
                -600: ("APP_UNAVAILABLE", "Things is unavailable. Open Things and retry the read."),
                7104: ("ITEM_KIND_UNSUPPORTED", "Target is not a verified to-do item."),
                7105: ("INVALID_RESPONSE", "Things returned a different task ID."),
                7106: ("TASK_LOOKUP_AMBIGUOUS", "The stable ID has ambiguous to-do matches."),
                7110: ("SCOPE_UNAVAILABLE", "English built-in lists could not be resolved uniquely. Use an English Things app language; other locales are not implemented."),
                7111: ("SNAPSHOT_LIMIT", "Scope exceeds the 500-candidate or response-size limit; select a smaller scope."),
                7112: ("IDENTITY_CONFLICT", "The container ID returned conflicting matches."),
                7118: ("NOT_FOUND", "No task exists with that stable ID."),
                7116: ("DESTINATION_INELIGIBLE", "The project is not open; creation was rejected."),
                7115: ("NOT_FOUND", "No container exists in the selected supported collection with that stable ID."),
                7114: ("COLLECTION_CHANGED", "Scope changed during sequential reads; discard prior pages and begin again."),
                7113: ("PROPERTY_LIMIT", "Requested notes exceed the 20000-character per-task bound; use a detail read."),
                7117: ("NOTES_SEARCH_LIMIT", "Task notes exceed the search text budget. Narrow the project, status, title or deadline filters."),
                7119: ("UNSUPPORTED_INTERFACE", "The local calendar boundary could not be represented."),
                7120: ('INVALID_RESPONSE', 'Things returned an invalid activation-date observation.'),
                7121: ('TASK_STATE_CHANGED', 'Task identity, status or placement changed before dispatch. Read the exact target again.'),
                7101: ("READ_ONLY", "The script's write gate rejected execution."),
                7202: ("UNSUPPORTED_CREATION_COMBINATION", "AppleScript creation is restricted to Inbox."),
                7102: ("UNKNOWN_TAG", "Every supplied tag must already exist with a unique matching name."),
                7203: ('AREA_NAME_EXISTS', 'An exact name already exists in the typed application areas collection.'),
                7103: ('INVALID_INPUT', 'The fixed native operation rejected invalid arguments.'),
            }
            if operation == "get_collection":
                errors[7113] = ("PROPERTY_LIMIT", "Collection details exceed a property or response-size bound.")
            if operation == 'get_tasks':
                errors[7113] = ('BATCH_LIMIT', 'Batch exceeds a property, notes or response budget. Request fewer IDs or omit notes; no partial results returned.')
                errors[-1728] = ('PROPERTY_UNAVAILABLE', 'A task disappeared or a requested property could not be read; no partial results returned.')
                errors[-1708] = ('UNSUPPORTED_INTERFACE', 'A requested public task property is unsupported; no partial results returned.')
            if operation == 'selected_tasks':
                errors[7113] = ('SELECTION_LIMIT', 'Selection exceeds a task, property, notes or response bound; no partial results returned.')
                errors[-1728] = ('SELECTION_UNAVAILABLE', 'Selected context is stale or inaccessible; no partial results returned.')
                errors[-1708] = ('UNSUPPORTED_INTERFACE', 'A requested public selected-task property is unsupported.')
            if operation == "get_closed_project":
                errors[-1728] = ('NOT_FOUND', 'No project exists with that stable ID.')
                errors[7104] = ('ITEM_KIND_UNSUPPORTED', 'Target is not a project.')
                errors[7121] = ('ITEM_KIND_UNSUPPORTED', 'The project is open; read it with things_get_collection.')
            if deleting:
                errors[-1728] = ('SCRIPT_FAILED', 'Things could not complete the deletion of this item. Check whether it is in the Trash before trying again.')
            if area_edit:
                errors[7118] = ('NOT_FOUND', 'No area exists with that stable ID.')
                errors[7104] = ('ITEM_KIND_UNSUPPORTED', 'Target is not an area.')
                errors[7121] = ('TASK_STATE_CHANGED', 'Area identity changed before dispatch. Read the area again.')
            if tag_edit:
                errors[7118] = ('NOT_FOUND', 'No tag exists with that stable ID.')
                errors[7104] = ('ITEM_KIND_UNSUPPORTED', 'Target is not a tag.')
                errors[7121] = ('TASK_STATE_CHANGED', 'Tag identity changed before dispatch. Read the tag again.')
            if project_edit:
                errors[7118] = ('NOT_FOUND', 'No project exists with that stable ID.')
                errors[7104] = ('ITEM_KIND_UNSUPPORTED', 'Target is not a project.')
                errors[7121] = ('TASK_STATE_CHANGED', 'Project identity, status or area changed before dispatch. Read the project again.')
            if operation in {'prepare_project', 'inspect_project'}:
                errors[7113] = ('PROPERTY_LIMIT', 'Project observation exceeds a property or response bound.')
                errors[-1708] = ('UNSUPPORTED_INTERFACE', 'A required public project property is unavailable.')
                errors[-1728] = ('PROPERTY_UNAVAILABLE', 'A required public project property could not be read.')
            if operation in {"get_collection", "get_task_parent"}:
                errors[-1728] = ("PROPERTY_UNAVAILABLE", "A requested public detail property could not be read; no partial result returned.")
            if activation_requested:
                errors[-1728] = ('PROPERTY_UNAVAILABLE', 'A requested public property could not be read; no partial results returned.')
                errors[-1708] = ('UNSUPPORTED_INTERFACE', 'A requested public property is unsupported; no partial results returned.')
            if workspace:
                errors[-1728] = ('PROPERTY_UNAVAILABLE', 'A supported workspace property could not be read; no partial result returned.')
                errors[-1708] = ('UNSUPPORTED_INTERFACE', 'A requested public workspace property is unsupported.')
            code, message = errors.get(response.get("error_number"),
                                       ("SCRIPT_FAILED", "Things rejected the operation; no automatic retry was made."))
            if area_operation:
                code, message = {-1728: ('PROPERTY_UNAVAILABLE', 'A required public area property is unavailable.'),
                                 -1708: ('UNSUPPORTED_INTERFACE', 'A required public area read is unsupported.'),
                                 7113: ('PROPERTY_LIMIT', 'Area observations exceed the bounded scan or response budget.')}.get(response.get('error_number'), (code, message))
                if writing and response.get('creation_acknowledged') is True:
                    from .area_creation import RECOVERY
                    try:
                        id = v.task_id(response.get('id'))
                    except BridgeError:
                        id = None
                    raise BridgeError('WRITE_UNVERIFIED', 'Area creation was acknowledged but its receipt is incomplete. ' + RECOVERY,
                                      outcome='accepted_unverified', affected_id=id, creation_acknowledged=True,
                                      verification_stage='native_area_receipt', verification_code=code)
            if tag_operation:
                code, message = {
                    -1728: ('PROPERTY_UNAVAILABLE', 'A required public tag property is unavailable.'),
                    -1708: ('UNSUPPORTED_INTERFACE', 'A required public tag read is unsupported.'),
                    7104: ('ITEM_KIND_UNSUPPORTED', 'Target is not a genuine native tag.'),
                    7105: ('INVALID_RESPONSE', 'Tag identity is malformed or conflicting.'),
                    7106: ('IDENTITY_CONFLICT', 'Exact tag membership is ambiguous.'),
                    7113: ('PROPERTY_LIMIT', 'Tag observation exceeds a bounded property or response budget.'),
                    7204: ('TAG_NAME_EXISTS', 'An exact tag name already exists.'),
                    7205: ('TAG_NAME_AMBIGUOUS', 'A case or Unicode-equivalent tag name exists.'),
                    7206: ('TAG_HIERARCHY_INVALID', 'Tag hierarchy has a cycle or missing ancestor.')
                }.get(response.get('error_number'), (code, message))
                if writing and response.get('creation_acknowledged') is True:
                    from .tag_creation import RECOVERY
                    try:
                        id = v.task_id(response.get('id'))
                    except BridgeError:
                        id = None
                    raise BridgeError('WRITE_UNVERIFIED', 'Tag creation acknowledged but its receipt is incomplete. ' + RECOVERY,
                                      outcome='accepted_unverified', affected_id=id, creation_acknowledged=True,
                                      verification_stage='native_tag_receipt', verification_code=code)
            # A lost response or event timeout cannot prove that the app did not mutate.
            uncertain = writing and (response.get("write_started") is not False or response.get("error_number") == -1712)
            uncertain = uncertain or (navigating and (response.get('ui_started') is not False or response.get('error_number') == -1712))
            raise BridgeError(code, message, outcome="unknown" if uncertain else "not_attempted")
        if existing and response == {"ok": True, "id": payload["id"]}:
            self._verify_existing_structure(payload, observer, before)
        if area_edit and response == {"ok": True, "id": payload["id"]}:
            self._verify_area(payload, observer)
        if tag_edit and response == {"ok": True, "id": payload["id"]}:
            self._verify_tag(payload, observer, before)
        if project_edit and response == {"ok": True, "id": payload["id"]}:
            self._verify_project(payload, observer, before, contents)
        if operation == "inspect_trash":
            if (type(response.get("name")) is not str or response.get("id") != payload["id"]
                    or set(response) != {"ok", "id", "name"}):
                raise BridgeError("INVALID_RESPONSE", "Things returned an invalid Trash observation.")
        if restoring:
            if response != {"ok": True, "id": payload["id"]}:
                raise BridgeError("WRITE_UNVERIFIED", "The restore acknowledgment did not match the exact item. Inspect Things before retrying.",
                                  outcome="accepted_unverified", affected_id=payload["id"])
            self._verify_restored(payload, observer, before)
        if deleting:
            if response != {"ok": True, "id": payload["id"]}:
                raise BridgeError("WRITE_UNVERIFIED", "The deletion acknowledgment did not match the exact item. Inspect Things before retrying.",
                                  outcome="accepted_unverified", affected_id=payload["id"])
            self._verify_deleted(payload, observer, before)
        return response

