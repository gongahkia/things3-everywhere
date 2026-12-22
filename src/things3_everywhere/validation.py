"""One validation contract shared by CLI, MCP, service and adapter."""

from datetime import date
import re

from .errors import BridgeError

MAX_RESULTS = 100
DEFAULT_LIMIT = 50
WRITABLE_FIELDS = frozenset({"title", "notes", "tags", "deadline"})


def invalid(message: str):
    raise BridgeError("INVALID_INPUT", message)


def text(value, field: str, maximum: int, *, nonempty=False) -> str:
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        invalid(f"{field} must be text within its documented size limit, without NUL.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        invalid(f"{field} must contain valid Unicode.")
    if nonempty and not value.strip():
        invalid(f"{field} must not be blank.")
    return value


def task_id(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value):
        invalid("id must be one stable Things ID (1–128 ASCII letters, digits, '.', '_' or '-').")
    return value


def limit(value=DEFAULT_LIMIT) -> int:
    if type(value) is not int or not 1 <= value <= MAX_RESULTS:
        invalid(f"limit must be an integer from 1 to {MAX_RESULTS}.")
    return value


def boolean(value, field: str) -> bool:
    if type(value) is not bool:
        invalid(f"{field} must be a boolean.")
    return value


def execution(value="preview") -> str:
    if value not in ("preview", "execute"):
        invalid("execution must be 'preview' or 'execute'.")
    return value


def iso_date(value, field='deadline') -> str:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
        invalid(f"{field} must be a calendar date in YYYY-MM-DD format.")
    try:
        date.fromisoformat(value)
    except ValueError:
        invalid(f"{field} must be a valid calendar date.")
    return value


def fields(value, *, create=False) -> dict:
    if type(value) is not dict:
        invalid("fields must be an object.")
    if set(value) - WRITABLE_FIELDS:
        raise BridgeError("UNSUPPORTED_FIELD", "Supported fields: title, notes, tags, deadline. "
                          "start_date, recurrence and other fields are not supported.")
    if not value or (create and "title" not in value):
        invalid("Creation requires title; an update requires at least one supplied field.")
    result = {}
    for key, val in value.items():
        if key == "title":
            result[key] = text(val, "title", 500, nonempty=True)
        elif key == "notes":
            result[key] = text(val, "notes", 20_000)
        elif key == "tags":
            if type(val) is not list or len(val) > 25:
                invalid("tags must be an array with at most 25 distinct existing tag names.")
            tags = [text(t, "tag", 80, nonempty=True) for t in val]
            if any(t != t.strip() or "," in t or "\n" in t or "\r" in t for t in tags):
                invalid("Tag names cannot contain commas, newlines or surrounding whitespace.")
            if len(set(tags)) != len(tags):
                invalid("tags must not contain duplicates.")
            result[key] = tags
        else:
            if val is None:
                raise BridgeError("UNSUPPORTED_FIELD", "Deadline clearing is not verified for "
                                  "this AppleScript adapter. Omit deadline to preserve it.")
            result[key] = iso_date(val)
    return result


def update_fields(value) -> dict:
    if type(value) is not dict:
        return fields(value)
    special = {"deadline", "status", "when", "project_id", "destination", "area_id"}
    if set(value) - (WRITABLE_FIELDS | special):
        raise BridgeError("UNSUPPORTED_FIELD", "Update accepts title, notes, tags, deadline, when, status, project_id, area_id and destination.")
    normal = {key: val for key, val in value.items() if key not in special}
    if not value:
        return fields(value)
    result = fields(normal) if normal else {}
    if "deadline" in value:
        result["deadline"] = None if value["deadline"] is None else iso_date(value["deadline"])
    if "status" in value:
        if value["status"] not in ("open", "completed", "canceled"):
            invalid("status must be open, completed or canceled.")
        result["status"] = value["status"]
    if "when" in value:
        result["when"] = existing_when(value["when"])
    if "project_id" in value:
        result["project_id"] = task_id(value["project_id"])
    if "destination" in value:
        if type(value["destination"]) is not dict or value["destination"] != {"kind": "builtin", "id": "Inbox"}:
            invalid("The update destination is exactly kind=builtin, id=Inbox. Use project_id for a project.")
        result["destination"] = {"kind": "builtin", "id": "Inbox"}
    if "area_id" in value:
        result["area_id"] = None if value["area_id"] is None else task_id(value["area_id"])
    return result


def area_update_fields(value) -> dict:
    if type(value) is not dict or not value or set(value) - {"title", "tags"}:
        raise BridgeError("UNSUPPORTED_FIELD", "Area update accepts title or tags.")
    return fields(value)


def tag_update_fields(value) -> dict:
    if type(value) is not dict or not value or set(value) - {"title", "parent_id"}:
        raise BridgeError("UNSUPPORTED_FIELD", "Tag update accepts title or parent_id.")
    result = {}
    if "title" in value:
        from .tag_creation import request_value
        result["title"] = request_value({"title": value["title"]})["fields"]["title"]
    if "parent_id" in value:
        if value["parent_id"] is None:
            raise BridgeError("UNSUPPORTED_FIELD", "Things' scripting cannot take a tag out of its parent. Do it in Things.")
        result["parent_id"] = task_id(value["parent_id"])
    return result


def project_update_fields(value) -> dict:
    if type(value) is dict and set(value) & {"project_id", "destination"}:
        raise BridgeError("UNSUPPORTED_FIELD", "Project update accepts title, notes, tags, deadline, when, area_id and status.")
    return update_fields(value)


def require_project_transition(fields, status):
    if status not in ("open", "completed", "canceled"):
        invalid("Invalid native project status.")
    if fields.get("status") == status:
        raise BridgeError("PROJECT_STATE_INELIGIBLE", f"The project is already {status}.")
    if fields != {"status": status} and (status == "open") == (fields == {"status": "open"}):
        raise BridgeError("PROJECT_STATE_INELIGIBLE", "Only open projects can be edited, completed or canceled. Reopen completed or canceled projects first.")


def require_native_update(fields):
    if len(fields) != 1:
        raise BridgeError("SINGLE_FIELD_REQUIRED", "Supply one field per executed update. Preview may include several fields.")


def require_task_transition(fields, status):
    if status not in ("open", "completed", "canceled"):
        invalid("Invalid native task status.")
    if fields != {"status": status} and (status == "open") == (fields == {"status": "open"}):
        raise BridgeError("TASK_STATE_INELIGIBLE", "Only open tasks can be edited, completed or canceled. Reopen completed or canceled tasks first.")


def destination(value=None):
    if value is None:
        return {"kind": "builtin", "id": "Inbox"}
    if type(value) is not dict or set(value) != {"kind", "id"}:
        invalid("destination requires exactly kind and id.")
    kind = value["kind"]
    if kind not in ("builtin", "project", "area"):
        invalid("destination kind must be builtin, project or area.")
    if kind == "builtin" and value["id"] != "Inbox":
        invalid('Inbox is the only supported built-in creation destination: omit destination or use kind=builtin,id=Inbox. Native collection IDs are not creation destinations.')
    return {"kind": kind, "id": task_id(value["id"])}


START_LISTS = ("today", "anytime", "someday")


def existing_when(value):
    """A local date, or one of today / anytime / someday, for an item that already exists."""
    if value == "evening":
        raise BridgeError("UNSUPPORTED_FIELD", "This Evening can only be set when creating a task (when=evening). "
                          "Things' scripting cannot move an existing item to This Evening; use today, or Things itself.")
    if type(value) is str and '@' in value:
        raise BridgeError("UNSUPPORTED_FIELD", "A reminder time can only be set when creating a task. Set it in Things for an existing item.")
    if type(value) is str and value in START_LISTS:
        return value
    return iso_date(value, "when")


REMINDER = re.compile(r'(today|evening|\d{4}-\d{2}-\d{2})@((?:[01]\d|2[0-3]):[0-5]\d)', re.ASCII)


def creation_when(value):
    """A start for a new task: a list, a date, or either with a reminder time ("2030-05-01@14:00")."""
    timed = REMINDER.fullmatch(value) if type(value) is str else None
    if timed:
        if timed[1][0].isdigit():
            iso_date(timed[1], 'when')
        return value
    if type(value) is str and value in ('today', 'evening', 'anytime', 'someday'):
        return value
    return iso_date(value, 'when')


def checklist(value):
    """Titles for a new task's checklist, in order. Things reads back at most 100 items."""
    if type(value) is not list or not 1 <= len(value) <= 100:
        invalid("checklist is a list of 1 to 100 item titles.")
    items = [text(item, "checklist item", 500, nonempty=True).strip() for item in value]
    if any(len(item.splitlines()) != 1 for item in items):
        invalid("Each checklist item is a single line.")
    return items


def creation_notes_limit(destination, fields=None):
    return 10000 if (destination["kind"] in ("project", "area")
                     or (fields is not None and ('when' in fields or 'checklist' in fields))) else 20000


def creation_fields(value, destination, *, allow_checklist=False):
    """Creation limits depend on the selected backend; update fields keep their defaults."""
    if allow_checklist and type(value) is dict and 'checklist' in value:
        rest = creation_fields({k: val for k, val in value.items() if k != 'checklist'},
                               {**destination, "kind": "project"} if destination["kind"] == "builtin" else destination)
        return {**rest, 'checklist': checklist(value['checklist'])}
    maximum = creation_notes_limit(destination, value if type(value) is dict else None)
    if type(value) is dict and isinstance(value.get("notes"), str) and len(value["notes"]) > maximum:
        backend = {"project": "Project URL", "builtin": "Inbox", "area": "Area URL"}[destination["kind"]]
        raise BridgeError("URL_NOTES_LIMIT" if maximum == 10000 else "INVALID_INPUT",
                          f"{backend} notes support at most {maximum} unencoded Unicode characters.")
    if type(value) is dict and 'when' in value:
        when = creation_when(value['when'])
        return {**fields({k: val for k, val in value.items() if k != 'when'}, create=True), 'when': when}
    return fields(value, create=True)


def creation_support(fields, destination):
    """Execution availability, separate from syntactic field validation."""
    blockers = ['SCHEDULING_UNVERIFIED'] if 'when' in fields else []
    if destination["kind"] == "area" and set(fields) != {"title"}:
        blockers.append('AREA_FIELDS_UNVERIFIED')
    if blockers:
        return 'things_url', blockers
    return ("things_url" if destination["kind"] in ("project", "area") else "applescript"), []


def require_creation_support(fields, destination):
    backend, blockers = creation_support(fields, destination)
    if blockers:
        raise BridgeError("UNSUPPORTED_CREATION_COMBINATION",
                          "Scheduled creation has no validated Start verifier." if 'when' in fields else
                          "Area execution supports supplied title only; additional area fields are not live verified.")
    return backend
